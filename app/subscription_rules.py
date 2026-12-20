"""Resource rules for automatic subscription checks (phase 1)."""

from __future__ import annotations

import re

from . import organizer

SIZE_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(TB|GB|MB|KB)", re.I)
CHINESE_SUBS_RE = re.compile(
    r"中字|中文字幕|简体|繁体|繁简|简繁|内封|双语|中英|chs|cht", re.I
)
QUALITY_ORDER = ("2160p", "4k", "1080p", "720p", "480p")
SIZE_FACTORS = {"TB": 1024.0, "GB": 1.0, "MB": 1 / 1024.0, "KB": 1 / (1024.0 * 1024.0)}
KIND_RANK = {"115": 2, "aliyun": 2, "magnet": 1, "ed2k": 1}


def parse_size_gb(text: object) -> float | None:
    match = SIZE_RE.search(str(text or "").replace(",", ""))
    if not match:
        return None
    return float(match.group(1)) * SIZE_FACTORS[match.group(2).upper()]


def _keywords(text: object) -> list[str]:
    raw = str(text or "").replace("，", ",")
    return [word.strip() for word in raw.split(",") if word.strip()]


def _quality_rank(title: str) -> int:
    low = title.lower()
    for index, token in enumerate(QUALITY_ORDER):
        if token in low:
            return len(QUALITY_ORDER) - index
    return 0


def _custom_rank(title: str, keywords: list[str]) -> int:
    low = title.lower()
    for index, keyword in enumerate(keywords):
        if keyword.lower() in low:
            return len(keywords) - index
    return 0


def _number(value: object, default: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def select_wash_strategy(
    strategies: list[dict], media_type: str
) -> dict | None:
    normalized_type = str(media_type or "").strip().lower()
    for strategy in strategies or []:
        if not isinstance(strategy, dict):
            continue
        if strategy.get("categories"):
            continue
        strategy_type = str(strategy.get("media_type") or "").strip().lower()
        if strategy_type and strategy_type != normalized_type:
            continue
        return strategy
    return None


def filter_and_rank(
    items: list[dict],
    filters: dict,
    *,
    wash_strategy: dict | None = None,
    subscription: dict | None = None,
) -> list[dict]:
    exclude = [word.lower() for word in _keywords(filters.get("exclude_words"))]
    custom = _keywords(filters.get("custom_priority"))
    min_size = _number(filters.get("min_size_gb"), 0.0)
    max_size = _number(filters.get("max_size_gb"), 0.0)
    chinese = bool(filters.get("chinese_subs"))
    use_wash = bool(filters.get("use_wash")) or str(
        filters.get("priority") or ""
    ) == "wash"
    kept: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        low = title.lower()
        if any(word in low for word in exclude):
            continue
        if chinese and not CHINESE_SUBS_RE.search(title):
            continue
        size = parse_size_gb(item.get("size"))
        if size is not None:
            if min_size > 0 and size < min_size:
                continue
            if max_size > 0 and size > max_size:
                continue
        kept.append(item)

    wash_mode = use_wash and isinstance(wash_strategy, dict)
    ordered = list(enumerate(kept))

    def sort_key(pair: tuple[int, dict]) -> tuple[int, ...]:
        index, item = pair
        title = str(item.get("title") or "")
        custom_rank = _custom_rank(title, custom)
        if wash_mode:
            metadata = organizer.parse_media_filename(title)
            if subscription:
                metadata["title"] = (
                    subscription.get("title") or metadata.get("title") or ""
                )
                metadata["year"] = (
                    subscription.get("year") or metadata.get("year") or ""
                )
                metadata["tmdb_id"] = (
                    subscription.get("tmdb_id")
                    or metadata.get("tmdb_id")
                    or ""
                )
                metadata["en_title"] = (
                    subscription.get("original_title")
                    or metadata.get("en_title")
                    or ""
                )
                metadata["media_type"] = (
                    subscription.get("media_type")
                    or metadata.get("media_type")
                    or ""
                )
            wash_rank = organizer._wash_priority_rank(
                wash_strategy, metadata
            )
            wash_score, _ = organizer._quality_score(title, wash_strategy)
            return (
                -custom_rank,
                -wash_rank,
                -wash_score,
                -KIND_RANK.get(str(item.get("type") or ""), 0),
                index,
            )
        return (
            -custom_rank,
            -_quality_rank(title),
            -KIND_RANK.get(str(item.get("type") or ""), 0),
            index,
        )

    ordered.sort(key=sort_key)
    ranked = [item for _, item in ordered]
    top_n = int(_number(filters.get("top_n"), 0.0))
    return ranked[:top_n] if top_n > 0 else ranked
