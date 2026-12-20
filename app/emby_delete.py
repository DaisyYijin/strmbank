from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EmbyDeletePlan:
    entries: tuple[dict, ...]
    files: tuple[Path, ...]
    remove_dir: Path | None
    prune_empty_parents: bool


def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def _entry_path(
    root: Path, entry: dict
) -> tuple[dict, Path] | None:
    relative = str(entry.get("output_rel") or "").strip()
    if not relative:
        return None
    candidate = (root / relative).resolve(strict=False)
    if candidate == root or not _within(candidate, root):
        return None
    return entry, candidate


def _folder_is_safe(
    folder: Path,
    root: Path,
    allowed: set[Path],
    video_extensions: set[str],
) -> bool:
    if folder == root or not _within(folder, root):
        return False
    if folder.is_symlink():
        return False
    if not folder.exists():
        return True
    for current_root, dirnames, filenames in os.walk(folder, followlinks=False):
        current = Path(current_root)
        for name in dirnames:
            if (current / name).is_symlink():
                return False
        for name in filenames:
            path = (current / name).resolve(strict=False)
            if (current / name).is_symlink():
                return False
            suffix = path.suffix.lower()
            extension = suffix.lstrip(".")
            if (suffix == ".strm" or extension in video_extensions) and path not in allowed:
                return False
    return True


SIDECAR_TAGS = {
    "thumb",
    "poster",
    "fanart",
    "backdrop",
    "banner",
    "landscape",
    "logo",
    "clearlogo",
    "clearart",
    "disc",
    "season",
    "cover",
    "theme",
    "zh",
    "chs",
    "cht",
    "en",
    "eng",
    "jpn",
    "jp",
    "sc",
    "tc",
    "sub",
    "srt",
}


def _is_sidecar_name(path: Path, stem: str) -> bool:
    if path.stem == stem:
        return True
    for separator in (".", "-"):
        prefix = stem + separator
        if path.name.startswith(prefix):
            token = path.name[len(prefix):].split(".", 1)[0].lower()
            return token in SIDECAR_TAGS
    return False


def _season_number_from_name(name: str) -> int | None:
    for pattern in (
        r"(?i)(?:^|[^a-z0-9])s0*(\d{1,2})(?:e\d+)?(?![0-9])",
        r"(?i)(?:^|[^a-z0-9])season\s*0*(\d{1,2})(?![0-9])",
        r"第\s*0*(\d{1,2})\s*季",
    ):
        match = re.search(pattern, str(name or ""))
        if match:
            try:
                return int(match.group(1))
            except (TypeError, ValueError):
                return None
    return None


def _folder_matches_item_name(folder: Path, item_name: str) -> bool:
    expected = str(item_name or "").strip()
    if not expected:
        return False
    actual = re.sub(r"\s*\(\d{4}\)\s*$", "", folder.name).strip()
    return actual.casefold() == expected.casefold()


def _sidecar_files(
    folder: Path,
    stem: str,
    video_extensions: set[str],
) -> list[Path]:
    if not folder.is_dir():
        return []
    files: list[Path] = []
    for path in folder.iterdir():
        if path.is_symlink() or not path.is_file():
            continue
        if not _is_sidecar_name(path, stem):
            continue
        suffix = path.suffix.lower()
        if suffix == ".strm" or suffix.lstrip(".") in video_extensions:
            continue
        files.append(path.resolve(strict=False))
    return files


def plan_emby_delete(
    item_type: str,
    item_path: str,
    output_root: Path,
    entries: list[dict],
    video_extensions: set[str],
    *,
    season_number: int | None = None,
    item_name: str = "",
) -> EmbyDeletePlan | None:
    kind = str(item_type or "").strip().lower()
    if kind not in {"movie", "episode", "season", "series"}:
        return None
    raw = str(item_path or "").strip()
    if not raw:
        return None
    source = Path(raw).expanduser()
    if not source.is_absolute() or source.is_symlink():
        return None
    root = Path(output_root).expanduser().resolve()
    try:
        target = source.resolve(strict=False)
    except OSError:
        return None
    if target == root or not _within(target, root):
        return None

    indexed = [
        item
        for row in entries
        if (item := _entry_path(root, row)) is not None
    ]
    exact = [row for row, path in indexed if path == target]
    if target.is_dir() or kind in {"season", "series", "movie"} and not exact:
        folder = target
    else:
        folder = target.parent

    def under_folder(row_path: Path) -> bool:
        return row_path != folder and folder in row_path.parents

    folder_rows = [row for row, path in indexed if under_folder(path)]
    video_rows = [
        row
        for row, path in indexed
        if under_folder(path) and str(row.get("kind") or "") == "video"
    ]
    allowed = {path for row, path in indexed if under_folder(path)}

    if kind == "episode":
        if not exact:
            return None
        stem = target.stem
        selected = []
        for row, path in indexed:
            if path.parent != target.parent:
                continue
            if str(row.get("kind") or "") == "video":
                if path.stem == stem:
                    selected.append(row)
            elif _is_sidecar_name(path, stem):
                selected.append(row)
        files = {
            path
            for row, path in indexed
            if row in selected
        }
        files.update(_sidecar_files(target.parent, stem, video_extensions))
        return EmbyDeletePlan(
            entries=tuple(selected),
            files=tuple(sorted(files)),
            remove_dir=None,
            prune_empty_parents=True,
        )

    if kind == "movie":
        if not folder_rows:
            return None
        folder_safe = (
            len(video_rows) == 1
            and _folder_is_safe(folder, root, allowed, video_extensions)
        )
        if folder_safe:
            return EmbyDeletePlan(
                entries=tuple(folder_rows),
                files=(),
                remove_dir=folder,
                prune_empty_parents=True,
            )
        if not exact:
            return None
        stem = target.stem
        selected = []
        for row, path in indexed:
            if path.parent != target.parent:
                continue
            if str(row.get("kind") or "") == "video":
                if path.stem == stem:
                    selected.append(row)
            elif _is_sidecar_name(path, stem):
                selected.append(row)
        files = {path for row, path in indexed if row in selected}
        files.update(_sidecar_files(target.parent, stem, video_extensions))
        return EmbyDeletePlan(
            entries=tuple(selected),
            files=tuple(sorted(files)),
            remove_dir=None,
            prune_empty_parents=False,
        )

    if not folder_rows:
        return None
    if kind == "season":
        direct_video = [
            row
            for row, path in indexed
            if path.parent == folder and str(row.get("kind") or "") == "video"
        ]
        direct_video_paths = {
            path
            for row, path in indexed
            if path.parent == folder
            and str(row.get("kind") or "") == "video"
        }
        if not direct_video or season_number is None:
            return None
        detected = {
            number
            for path in direct_video_paths
            if (number := _season_number_from_name(path.name)) is not None
        }
        folder_season = _season_number_from_name(folder.name) == season_number
        if detected and detected != {season_number}:
            return None
        if not folder_season and detected != {season_number}:
            return None
    if kind == "series" and not _folder_matches_item_name(folder, item_name):
        return None
    if _folder_is_safe(folder, root, allowed, video_extensions):
        return EmbyDeletePlan(
            entries=tuple(folder_rows),
            files=(),
            remove_dir=folder,
            prune_empty_parents=True,
        )
    return EmbyDeletePlan(
        entries=tuple(folder_rows),
        files=tuple(
            sorted(path for row, path in indexed if under_folder(path))
        ),
        remove_dir=None,
        prune_empty_parents=False,
    )
