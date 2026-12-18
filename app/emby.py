from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path, PurePosixPath
from typing import Any

from . import organizer


class EmbyError(Exception):
    """An Emby API request failed."""


def _message_from_http_error(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read(4096).decode("utf-8", errors="ignore")
        data = json.loads(raw)
        if isinstance(data, dict):
            return str(data.get("Message") or data.get("message") or data.get("error") or "")
        return raw[:200]
    except Exception:  # noqa: BLE001
        return ""


def request_json(
    base_url: str,
    api_key: str,
    method: str,
    path: str,
    payload: Any = None,
    *,
    timeout: float = 20,
) -> Any:
    base = str(base_url or "").strip().rstrip("/")
    if not base:
        raise EmbyError("请先设置 Emby 服务器地址")
    if not str(api_key or "").strip():
        raise EmbyError("请先设置 Emby API Key")
    url = base + path
    headers = {
        "Accept": "application/json",
        "User-Agent": "Strmbank",
        "X-Emby-Token": str(api_key).strip(),
    }
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            status = int(getattr(response, "status", 200))
            raw = response.read(4 * 1024 * 1024)
    except urllib.error.HTTPError as exc:
        message = _message_from_http_error(exc)
        suffix = f"：{message}" if message else ""
        if exc.code in {401, 403}:
            raise EmbyError(f"Emby 认证失败，请检查 API Key{suffix}") from exc
        raise EmbyError(f"Emby 请求失败（HTTP {exc.code}）{suffix}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise EmbyError(f"Emby 连接失败：{exc}") from exc
    if status not in {200, 201, 204}:
        raise EmbyError(f"Emby 返回 HTTP {status}")
    if not raw.strip():
        return {}
    try:
        return json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise EmbyError("Emby 返回内容格式有误") from exc


def list_virtual_folders(base_url: str, api_key: str) -> list[dict]:
    data: Any = None
    last_error: EmbyError | None = None
    for path in ("/Library/VirtualFolders/Query", "/Library/VirtualFolders"):
        try:
            data = request_json(base_url, api_key, "GET", path)
            break
        except EmbyError as exc:
            last_error = exc
            if "HTTP 404" not in str(exc) and "HTTP 405" not in str(exc):
                raise
    if data is None and last_error is not None:
        raise last_error
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        items = data.get("Items") or data.get("items") or data.get("VirtualFolders") or []
        if isinstance(items, list):
            return [item for item in items if isinstance(item, dict)]
    return []


def refresh_libraries(base_url: str, api_key: str) -> dict:
    """Ask Emby to scan all configured libraries so new STRM files appear."""
    result = request_json(base_url, api_key, "POST", "/Library/Refresh")
    return result if isinstance(result, dict) else {}


def category_libraries(media_root: Path, category_yaml: str) -> list[dict]:
    try:
        rules = organizer.parse_category_yaml(category_yaml)
    except ValueError as exc:
        raise EmbyError(f"二级分类 YAML 解析失败：{exc}") from exc
    libraries: list[dict] = []
    seen: set[str] = set()
    root = Path(media_root)
    for rule in rules:
        category = str(rule.get("category") or "").strip().strip("/")
        if not category:
            continue
        name = category.rsplit("/", 1)[-1].strip()
        if not name:
            continue
        media_type = str(rule.get("media_type") or "movie")
        duplicate = name in seen
        if not duplicate:
            seen.add(name)
        collection_type = "tvshows" if media_type == "tv" else "movies"
        relative = PurePosixPath(category)
        path = (root / Path(*relative.parts)).as_posix()
        libraries.append(
            {
                "name": name,
                "category": category,
                "media_type": media_type,
                "collection_type": collection_type,
                "path": path,
                "exists": (root / Path(*relative.parts)).is_dir(),
                "duplicate": duplicate,
            }
        )
    return libraries


def _library_options(item: dict) -> dict:
    media_kind = "Series" if item.get("collection_type") == "tvshows" else "Movie"
    type_option = {
        "Type": media_kind,
        "MetadataFetchers": ["TheMovieDb"],
        "MetadataFetcherOrder": ["TheMovieDb"],
        "ImageFetchers": ["TheMovieDb"],
        "ImageFetcherOrder": ["TheMovieDb"],
    }
    return {
        "EnableRealtimeMonitor": True,
        "SaveLocalMetadata": True,
        "SaveLocalThumbnailSets": False,
        "MetadataSavers": ["Nfo"],
        "PreferredMetadataLanguage": "zh",
        "PreferredImageLanguage": "zh",
        "MetadataCountryCode": "CN",
        "PathInfos": [{"Path": item["path"]}],
        "TypeOptions": [type_option],
    }


def create_libraries(
    base_url: str,
    api_key: str,
    libraries: list[dict],
) -> list[dict]:
    existing = list_virtual_folders(base_url, api_key)
    existing_names = {
        str(item.get("Name") or item.get("name") or "").strip()
        for item in existing
        if str(item.get("Name") or item.get("name") or "").strip()
    }
    results: list[dict] = []
    for item in libraries:
        entry = {
            "name": item["name"],
            "category": item.get("category", ""),
            "media_type": item.get("media_type", ""),
            "collection_type": item.get("collection_type", "movies"),
            "path": item.get("path", ""),
            "status": "",
            "message": "",
        }
        if item.get("duplicate"):
            entry["status"] = "duplicate"
            entry["message"] = "二级分类名称重复，已跳过"
            results.append(entry)
            continue
        if not item.get("exists"):
            entry["status"] = "missing_path"
            entry["message"] = "本地分类目录不存在，请先同步或创建目录"
            results.append(entry)
            continue
        if item["name"] in existing_names:
            entry["status"] = "existing"
            entry["message"] = "Emby 中已有同名媒体库"
            results.append(entry)
            continue
        options = _library_options(item)
        query = urllib.parse.urlencode(
            {
                "name": item["name"],
                "collectionType": item["collection_type"],
                "refreshLibrary": "true",
            }
        )
        payload = {
            "Name": item["name"],
            "CollectionType": item["collection_type"],
            "LibraryOptions": options,
        }
        try:
            request_json(
                base_url,
                api_key,
                "POST",
                f"/Library/VirtualFolders?{query}",
                payload,
            )
        except EmbyError as exc:
            entry["status"] = "failed"
            entry["message"] = str(exc)
        else:
            entry["status"] = "created"
            entry["message"] = "已创建，使用 Emby 自带 TMDB 刮削（中文）"
            existing_names.add(item["name"])
        results.append(entry)
    return results
