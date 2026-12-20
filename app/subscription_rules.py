"""Resource rules for automatic subscription checks (phase 1)."""

from __future__ import annotations

import re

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


def filter_and_rank(items: list[dict], filters: dict) -> list[dict]:
    exclude = [word.lower() for word in _keywords(filters.get("exclude_words"))]
    custom = _keywords(filters.get("custom_priority"))
    min_size = _number(filters.get("min_size_gb"), 0.0)
    max_size = _number(filters.get("max_size_gb"), 0.0)
    chinese = bool(filters.get("chinese_subs"))
    priority = str(filters.get("priority") or "basic")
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

    custom_mode = priority == "custom"
    ordered = list(enumerate(kept))

    def sort_key(pair: tuple[int, dict]) -> tuple[int, int, int, int]:
        index, item = pair
        title = str(item.get("title") or "")
        custom_rank = _custom_rank(title, custom) if custom_mode else 0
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
