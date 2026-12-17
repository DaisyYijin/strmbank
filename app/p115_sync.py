from __future__ import annotations

import fnmatch
import logging
import os
import posixpath
import tempfile
import time
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from urllib.request import Request, urlopen

from . import prepare_p115client
from .cloud import SourceError, normalize_source_path
from .db import utc_now
from .generator import (
    GenerationError,
    build_p115_direct_url,
    normalize_http_url,
    normalize_patterns,
)

logger = logging.getLogger("strmbank")

LIFE_APP = os.environ.get("STRMBANK_P115_LIFE_APP", "android").strip() or "android"
LIFE_COOLDOWN_SECONDS = 5.0
DOWNLOAD_USER_AGENT = "Mozilla/5.0"
MAX_ASSET_BYTES = 100 * 1024 * 1024


def _load_life_tools():
    prepare_p115client()
    from p115client import P115Client
    from p115client.tool.attr import get_path
    from p115client.tool.life import iter_life_behavior_once

    return P115Client, iter_life_behavior_once, get_path


class P115LifeSource:
    """Small synchronous wrapper around p115client's life-log helpers."""

    def __init__(
        self,
        cookies: str,
        *,
        app: str = LIFE_APP,
        cooldown: float = LIFE_COOLDOWN_SECONDS,
    ) -> None:
        client_class, iter_events, get_path = _load_life_tools()
        self.client = client_class(cookies)
        self._iter_events = iter_events
        self._get_path = get_path
        self.app = app
        self.cooldown = cooldown
        self._parent_paths: dict[str, str] = {"": "", "0": ""}

    def iter_events(
        self,
        *,
        full: bool,
        checkpoint_time: int,
        checkpoint_id: int = 0,
    ) -> Iterator[dict]:
        base_options = {
            "from_id": int(checkpoint_id or 0),
            "from_time": -1 if full else int(checkpoint_time or 0),
            "ignore_types": None,
            "yield_latest": True,
            "cooldown": self.cooldown,
        }
        primary_app = self.app or "android"
        apps = [primary_app]
        if primary_app not in {"", "web", "desktop", "chrome", "aps"}:
            apps.append("web")
        last_error: Exception | None = None
        for index, app in enumerate(apps):
            options = {**base_options, "app": app}
            iterator = None
            yielded = False
            try:
                iterator = self._iter_events(self.client, **options)
                for event in iterator:
                    yielded = True
                    yield event
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if index + 1 >= len(apps):
                    raise
                logger.warning(
                    "115 生活日志接口 %s 读取失败，切换 %s 重试：%s",
                    app,
                    apps[index + 1],
                    str(exc).strip()[:200],
                )
                continue
            finally:
                if iterator is not None:
                    try:
                        iterator.close()
                    except Exception:  # noqa: BLE001
                        pass
            if yielded or index + 1 >= len(apps):
                return
            logger.info(
                "115 生活日志接口 %s 返回空结果，切换 %s 重试",
                app,
                apps[index + 1],
            )
        if last_error is not None:
            raise last_error

    def parent_path(self, parent_id: object) -> str:
        key = _event_id_text(parent_id)
        if key in self._parent_paths:
            return self._parent_paths[key]
        if not key:
            return ""
        path = self._get_path(
            self.client,
            key,
            escape=None,
            ensure_file=False,
            app=self.app,
        )
        normalized = _canonical_path(path)
        self._parent_paths[key] = normalized
        return normalized

    def file_path(self, file_id: object) -> str:
        path = self._get_path(
            self.client,
            str(file_id),
            escape=None,
            ensure_file=True,
            app=self.app,
        )
        return _canonical_path(path)

    def pickcode(self, file_id: object) -> str:
        return str(self.client.to_pickcode(str(file_id)))

    def download_bytes(self, pickcode: str) -> bytes:
        url_obj = self.client.download_url(
            pickcode,
            strict=True,
            is_video=False,
            user_agent=DOWNLOAD_USER_AGENT,
            app=self.app,
        )
        headers = {"User-Agent": DOWNLOAD_USER_AGENT, "Accept": "*/*"}
        extra_headers = getattr(url_obj, "headers", None)
        if isinstance(extra_headers, Mapping):
            for key, value in extra_headers.items():
                if str(key).lower() in {"content-length", "transfer-encoding"}:
                    continue
                headers[str(key)] = str(value)
        request = Request(str(url_obj), headers=headers)
        with urlopen(request, timeout=30) as response:
            length = response.headers.get("Content-Length")
            if length and int(length) > MAX_ASSET_BYTES:
                raise GenerationError("文件超过 100 MB，未下载")
            chunks: list[bytes] = []
            size = 0
            while True:
                chunk = response.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_ASSET_BYTES:
                    raise GenerationError("文件超过 100 MB，未下载")
                chunks.append(chunk)
        return b"".join(chunks)


def open_source(cookies: str) -> P115LifeSource:
    return P115LifeSource(cookies)


def _as_int(value: object) -> int:
    try:
        return int(str(value).strip()) if value not in (None, "") else 0
    except (TypeError, ValueError):
        return 0


def _event_id_text(value: object) -> str:
    if value in (None, ""):
        return ""
    return str(value).strip()


def _canonical_path(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return "/"
    return normalize_source_path(text)


def _join_path(parent: str, name: str) -> str:
    if not name or name in {".", ".."} or "/" in name or "\\" in name:
        raise SourceError("文件名格式有误")
    parent_path = _canonical_path(parent)
    if parent_path == "/":
        return _canonical_path("/" + name)
    return _canonical_path(parent_path.rstrip("/") + "/" + name)


def _relative_under_root(full_path: str, root: str) -> str | None:
    if root == "/":
        return full_path.lstrip("/")
    if full_path == root or not full_path.startswith(root + "/"):
        return None
    return full_path[len(root) + 1 :]


def _event_time(event: Mapping) -> int:
    return _as_int(event.get("update_time") or event.get("create_time"))


def _event_file_id(event: Mapping) -> str:
    return _event_id_text(event.get("file_id"))


def _event_type(event: Mapping) -> int:
    return _as_int(event.get("type"))


def _event_sha1(event: Mapping) -> str:
    return str(event.get("sha1") or event.get("file_sha1") or "")


def _is_excluded(rel_path: str, patterns: list[str]) -> bool:
    if not patterns:
        return False
    basename = posixpath.basename(rel_path)
    return any(
        fnmatch.fnmatch(rel_path, pattern) or fnmatch.fnmatch(basename, pattern)
        for pattern in patterns
    )


def _has_hidden_part(rel_path: str) -> bool:
    return any(part.startswith(".") for part in PurePosixPath(rel_path).parts)


def _atomic_write(target: Path, data: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="wb",
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
        delete=False,
    )
    temp_path = Path(handle.name)
    try:
        with handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_path, target)
    except Exception:
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _safe_target(output_root: Path, rel_path: str) -> Path:
    pure = PurePosixPath(rel_path)
    if pure.is_absolute() or not pure.parts:
        raise GenerationError("输出路径有误")
    if any(part in {"", ".", ".."} for part in pure.parts):
        raise GenerationError("输出路径包含不安全的片段")
    target = output_root.joinpath(*pure.parts)
    parent_real = target.parent.resolve(strict=False)
    try:
        parent_real.relative_to(output_root)
    except ValueError as exc:
        raise GenerationError("输出路径越过了媒体目录") from exc
    return parent_real / target.name


def _resolve_event_path(
    source, event: Mapping, file_id: str, *, prefer_file_id: bool = False
) -> str:
    name = str(event.get("file_name") or "").strip()
    parent_id = event.get("parent_id")
    if prefer_file_id:
        try:
            return source.file_path(file_id)
        except (FileNotFoundError, NotADirectoryError):
            raise
        except Exception:
            logger.debug("按文件 ID 解析生活日志路径失败，改用父目录", exc_info=True)
    if name and parent_id is not None:
        try:
            return _join_path(source.parent_path(parent_id), name)
        except Exception:
            logger.debug("按父目录解析生活日志路径失败，改用文件 ID", exc_info=True)
    return source.file_path(file_id)


def _issue(issues: list[str], text: str) -> None:
    if len(issues) < 60:
        issues.append(text[:240])


def sync_media(
    source,
    config: dict,
    entries: list[dict],
    *,
    full: bool,
    checkpoint_time: int,
    gateway_public_url: str,
    output_root: Path,
    video_extensions: set[str],
    image_extensions: set[str],
    data_extensions: set[str],
    strm_format: str = "legacy",
    strm_keep_ext: bool = True,
    strm_exist: str = "overwrite",
    progress: Callable[[dict], None] | None = None,
    scan_entries: list[dict] | None = None,
    checkpoint_id: int = 0,
) -> dict:
    """Apply 115 life-log events to one media library.

    Videos become `.strm` files pointing at the playback gateway. Image and
    data files are downloaded to the same output tree so media servers can use
    local posters and metadata. The function only touches the filesystem and
    returns database changes for the service worker to commit.
    """

    source_root = normalize_source_path(config.get("source_path") or "/")
    patterns = normalize_patterns(config.get("exclude_patterns") or "")
    gateway = normalize_http_url(gateway_public_url, "播放网关地址")
    if strm_format not in {"legacy", "pick_code", "pick_code_name"}:
        raise GenerationError("STRM 直连格式有误")
    if strm_exist not in {"overwrite", "skip"}:
        raise GenerationError("本地已存在时选项有误")
    overwrite = bool(config.get("overwrite", True))
    try:
        output_root = Path(output_root).resolve()
        output_root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise GenerationError(f"STRM 输出目录不可用：{exc}") from exc

    current: dict[str, dict] = {}
    by_output: dict[str, str] = {}
    for row in entries:
        item = dict(row)
        file_id = str(item.get("file_id") or "")
        if not file_id:
            continue
        item["file_id"] = file_id
        item["output_rel"] = str(item.get("output_rel") or "")
        current[file_id] = item
        if item["output_rel"]:
            by_output[item["output_rel"]] = file_id

    result = {
        "total": 0,
        "events": 0,
        "created": 0,
        "updated": 0,
        "skipped": 0,
        "conflicts": 0,
        "deleted": 0,
        "delete_events": 0,
        "failed": 0,
        "issues": [],
        "entries_upserted": [],
        "entries_removed": [],
        "checkpoint_id": 0,
        "checkpoint_time": 0,
        "scan_mode": bool(scan_entries is not None),
    }
    issues = result["issues"]
    handled_file_ids: set[str] = set()
    last_progress_at = 0.0
    last_progress_events = -1

    def emit_progress(stage: str, *, force: bool = False) -> None:
        nonlocal last_progress_at, last_progress_events
        if progress is None:
            return
        now = time.monotonic()
        if (
            not force
            and result["events"] - last_progress_events < 25
            and now - last_progress_at < 2.0
        ):
            return
        last_progress_at = now
        last_progress_events = result["events"]
        try:
            progress(
                {
                    "stage": stage,
                    "events": result["events"],
                    "created": result["created"],
                    "updated": result["updated"],
                    "skipped": result["skipped"],
                    "deleted": result["deleted"],
                    "failed": result["failed"],
                    "issues": len(issues),
                }
            )
        except Exception:  # noqa: BLE001
            logger.debug("同步进度回调异常", exc_info=True)
    new_entries: dict[str, dict] = {}
    cleanup_dirs: set[Path] = set()

    def record_issue(text: str) -> None:
        _issue(issues, text)

    def remove_output(entry: dict) -> bool:
        output_rel = str(entry.get("output_rel") or "")
        if not output_rel:
            return False
        target = _safe_target(output_root, output_rel)
        cleanup_dirs.add(target.parent)
        if target.is_symlink():
            raise OSError("目标位置是符号链接，已跳过清理")
        if not target.exists():
            return False
        if not target.is_file():
            raise OSError("目标位置被非普通文件占用")
        target.unlink()
        return True

    def remove_entry(entry: dict, *, count_deleted: bool) -> bool:
        file_id = str(entry["file_id"])
        try:
            existed = remove_output(entry)
        except Exception as exc:
            result["failed"] += 1
            record_issue(f"清理 {entry.get('output_rel') or file_id}：{_short_error(exc)}")
            return False
        if count_deleted and existed:
            result["deleted"] += 1
        current.pop(file_id, None)
        new_entries.pop(file_id, None)
        if by_output.get(str(entry.get("output_rel") or "")) == file_id:
            by_output.pop(str(entry.get("output_rel") or ""), None)
        if file_id not in result["entries_removed"]:
            result["entries_removed"].append(file_id)
        return True

    def remove_prefix(rel_dir: str) -> None:
        prefix = rel_dir.rstrip("/") + "/"
        for file_id, entry in list(current.items()):
            rel = str(entry.get("source_rel") or "")
            if rel != rel_dir and not rel.startswith(prefix):
                continue
            remove_entry(entry, count_deleted=True)

    def remove_named_directory(directory_name: str) -> None:
        name = str(directory_name or "").strip()
        if not name:
            return
        for file_id, entry in list(current.items()):
            rel = str(entry.get("source_rel") or "")
            parts = PurePosixPath(rel).parts[:-1]
            if name in parts:
                remove_entry(entry, count_deleted=True)

    def resolve_relpath(event: Mapping, file_id: str) -> str | None:
        hinted = str(event.get("_rel_path") or "").strip()
        if hinted:
            rel_path = hinted.lstrip("/")
            if _has_hidden_part(rel_path) or _is_excluded(rel_path, patterns):
                return ""
            return rel_path
        try:
            full_path = _resolve_event_path(
                source, event, file_id, prefer_file_id=full
            )
        except (FileNotFoundError, NotADirectoryError):
            raise
        except Exception as exc:
            raise OSError(f"解析 115 路径失败：{_short_error(exc)}") from exc
        rel_path = _relative_under_root(full_path, source_root)
        if not rel_path:
            return "" if rel_path == "" and full_path == source_root else None
        if _has_hidden_part(rel_path) or _is_excluded(rel_path, patterns):
            return ""
        return rel_path

    iterator = None
    try:
        emit_progress("started", force=True)
        if full and scan_entries is not None:
            iterator = iter(scan_entries)
        else:
            try:
                iterator = source.iter_events(
                    full=full,
                    checkpoint_time=checkpoint_time,
                    checkpoint_id=checkpoint_id,
                )
            except TypeError:
                iterator = source.iter_events(
                    full=full, checkpoint_time=checkpoint_time
                )
        for event in iterator:
            if not isinstance(event, Mapping):
                continue
            result["events"] += 1
            result["total"] = result["events"]
            emit_progress("progress")
            event_time = _event_time(event)
            event_id = _as_int(event.get("id"))
            if event_time > result["checkpoint_time"]:
                result["checkpoint_time"] = event_time
            if event_id > result["checkpoint_id"]:
                result["checkpoint_id"] = event_id
            if not full and checkpoint_time and event_time and event_time < checkpoint_time:
                continue
            if (
                not full
                and checkpoint_id
                and event_id
                and event_id <= checkpoint_id
            ):
                continue

            file_id = _event_file_id(event)
            if not file_id:
                continue
            existing = current.get(file_id)
            name = str(event.get("file_name") or "").strip()
            event_type = _event_type(event)
            sha1 = _event_sha1(event)

            if event_type == 22 or str(event.get("event_name") or "") == "delete_file":
                result["delete_events"] += 1
                if existing:
                    remove_entry(existing, count_deleted=True)
                else:
                    # A directory deletion is often the only event for its
                    # children. Remove already-tracked descendants by path.
                    parent_id = event.get("parent_id")
                    if name:
                        removed_by_path = False
                        for path_key in ("file_path", "path", "full_path"):
                            event_path = str(event.get(path_key) or "").strip()
                            if not event_path:
                                continue
                            rel_dir = _relative_under_root(event_path, source_root)
                            if rel_dir:
                                remove_prefix(rel_dir)
                                removed_by_path = True
                                break
                        if removed_by_path:
                            continue
                        try:
                            parent_path = source.parent_path(parent_id)
                            if not parent_path:
                                remove_named_directory(name)
                                continue
                            full_dir = _join_path(parent_path, name)
                            rel_dir = _relative_under_root(full_dir, source_root)
                            if rel_dir:
                                remove_prefix(rel_dir)
                            else:
                                remove_named_directory(name)
                        except Exception:
                            remove_named_directory(name)
                continue

            suffix = PurePosixPath(name).suffix.lower() if name else ""
            kind = ""
            if suffix in video_extensions:
                kind = "video"
            elif suffix in image_extensions:
                kind = "image"
            elif suffix in data_extensions:
                kind = "data"

            if name and not kind:
                if existing:
                    # The file may have been renamed to a suffix that is no
                    # longer synchronized. Remove the old generated artifact.
                    remove_entry(existing, count_deleted=True)
                continue

            if not name and not existing:
                continue

            if file_id in handled_file_ids:
                continue
            handled_file_ids.add(file_id)

            try:
                rel_path = resolve_relpath(event, file_id)
            except (FileNotFoundError, NotADirectoryError):
                # Deleted directories may only have one life event. Stale
                # upload events for their children cannot be resolved and
                # should simply drop out of the synced set.
                if existing:
                    remove_entry(existing, count_deleted=True)
                continue
            except Exception as exc:
                result["failed"] += 1
                record_issue(f"{name or file_id}：{_short_error(exc)}")
                continue
            if not rel_path:
                if existing:
                    remove_entry(existing, count_deleted=True)
                continue
            if PurePosixPath(rel_path).suffix.lower() not in (
                video_extensions | image_extensions | data_extensions
            ):
                if existing:
                    remove_entry(existing, count_deleted=True)
                continue
            rel_suffix = PurePosixPath(rel_path).suffix.lower()
            kind = (
                "video"
                if rel_suffix in video_extensions
                else "image"
                if rel_suffix in image_extensions
                else "data"
            )

            output_rel = (
                PurePosixPath(rel_path).with_suffix(".strm").as_posix()
                if kind == "video"
                else rel_path
            )
            owner = by_output.get(output_rel)
            if owner and owner != file_id:
                result["conflicts"] += 1
                record_issue(f"输出重名，已跳过：{rel_path}（{owner} 已占用 {output_rel}）")
                continue

            old_entry = existing
            old_output_rel = str(old_entry.get("output_rel") or "") if old_entry else ""
            try:
                pickcode = str(event.get("_pickcode") or "").strip()
                if not pickcode:
                    pickcode = source.pickcode(file_id)
                if not pickcode:
                    raise GenerationError("未获取到提取码")
                target = _safe_target(output_root, output_rel)
                if target.is_symlink():
                    raise OSError("目标位置是符号链接，已跳过")
                if target.exists() and not target.is_file():
                    raise OSError("目标位置被非普通文件占用")

                action = ""
                if kind == "video":
                    if strm_format in {"pick_code", "pick_code_name"}:
                        url = build_p115_direct_url(
                            gateway,
                            pickcode,
                            rel_path,
                            strm_format,
                            strm_keep_ext,
                        )
                    else:
                        url = f"{gateway}/s/{quote(rel_path, safe='/')}"
                    expected = (url + "\n").encode("utf-8")
                    if target.exists():
                        existing_bytes = target.read_bytes()
                        if existing_bytes == expected:
                            action = "skipped"
                        elif overwrite and strm_exist != "skip":
                            _atomic_write(target, expected)
                            action = "updated"
                        else:
                            action = "skipped"
                    else:
                        _atomic_write(target, expected)
                        action = "created"
                else:
                    unchanged = bool(
                        old_entry
                        and target.exists()
                        and sha1
                        and str(old_entry.get("sha1") or "") == sha1
                    )
                    if unchanged:
                        action = "skipped"
                    else:
                        data = source.download_bytes(pickcode)
                        existed = target.exists()
                        _atomic_write(target, data)
                        action = "updated" if existed else "created"
                if old_entry and old_output_rel and old_output_rel != output_rel:
                    # Remove the old path once the replacement was written.
                    try:
                        old_target = _safe_target(output_root, old_output_rel)
                        cleanup_dirs.add(old_target.parent)
                        if old_target.exists() and not old_target.is_symlink() and old_target.is_file():
                            old_target.unlink()
                    except Exception as exc:
                        result["failed"] += 1
                        record_issue(
                            f"清理旧文件 {old_output_rel}：{_short_error(exc)}"
                        )
                    if by_output.get(old_output_rel) == file_id:
                        by_output.pop(old_output_rel, None)

                result[action] += 1
                now = utc_now()
                entry = {
                    "file_id": file_id,
                    "source_rel": rel_path,
                    "output_rel": output_rel,
                    "kind": kind,
                    "pickcode": pickcode,
                    "sha1": sha1,
                    "updated_at": now,
                }
                new_entries[file_id] = entry
                current[file_id] = entry
                by_output[output_rel] = file_id
            except Exception as exc:
                result["failed"] += 1
                record_issue(f"{name or rel_path}：{_short_error(exc)}")
    finally:
        if iterator is not None:
            try:
                iterator.close()
            except Exception:
                pass

    if full and scan_entries is not None:
        scanned_ids = {
            str(item.get("file_id") or "")
            for item in scan_entries
            if isinstance(item, Mapping) and str(item.get("file_id") or "")
        }
        for file_id, entry in list(current.items()):
            if file_id not in scanned_ids:
                remove_entry(entry, count_deleted=True)

    # Entries that were removed aren't upserted. Relocations keep the same
    # file_id and are represented by a single upsert.
    result["entries_upserted"] = list(new_entries.values())
    result["entries_removed"] = [
        file_id
        for file_id in result["entries_removed"]
        if file_id not in new_entries
    ]
    for directory in sorted(
        cleanup_dirs, key=lambda item: len(item.parts), reverse=True
    ):
        current = directory
        while current != output_root:
            try:
                current.rmdir()
            except OSError:
                break
            if current.parent == current:
                break
            current = current.parent
    emit_progress("finished", force=True)
    return result


def reconcile_missing_entries(
    output_root: Path,
    entries: list[dict],
    actual_rel_paths: set[str],
) -> dict:
    """Remove tracked local artifacts that no longer exist in the 115 scan."""
    result = {
        "deleted": 0,
        "failed": 0,
        "entries_removed": [],
        "issues": [],
    }
    cleanup_dirs: set[Path] = set()
    actual = {
        str(path or "").strip().strip("/")
        for path in actual_rel_paths
        if str(path or "").strip()
    }
    for entry in entries:
        file_id = str(entry.get("file_id") or "")
        source_rel = str(entry.get("source_rel") or "").strip().strip("/")
        if not file_id or source_rel in actual:
            continue
        output_rel = str(entry.get("output_rel") or "")
        if output_rel:
            try:
                target = _safe_target(output_root, output_rel)
                cleanup_dirs.add(target.parent)
                if target.is_file():
                    target.unlink()
                    result["deleted"] += 1
            except Exception as exc:  # noqa: BLE001
                result["failed"] += 1
                result["issues"].append(
                    f"核对删除 {output_rel}：{_short_error(exc)}"
                )
                continue
        result["entries_removed"].append(file_id)
    for directory in sorted(
        cleanup_dirs, key=lambda item: len(item.parts), reverse=True
    ):
        current = directory
        while current != output_root:
            try:
                current.rmdir()
            except OSError:
                break
            if current.parent == current:
                break
            current = current.parent
    return result


def _short_error(exc: Exception) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    return " ".join(message.split())[:240]
