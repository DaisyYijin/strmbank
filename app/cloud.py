from __future__ import annotations

import base64
import hashlib
import json
import posixpath
import threading
import time
import unicodedata
import xml.etree.ElementTree as ET
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit
from urllib.request import Request, urlopen

from . import __version__, prepare_p115client
from .generator import GenerationError, normalize_http_url

USER_AGENT = f"Strmbank/{__version__}"
OPENLIST_PAGE_SIZE = 200
HTTP_TIMEOUT = 30
MAX_RESPONSE_BYTES = 16 * 1024 * 1024
MAX_DIRECTORIES = 50_000
MAX_FILES = 300_000

DAV_BODY = (
    b'<?xml version="1.0" encoding="utf-8"?>'
    b'<d:propfind xmlns:d="DAV:"><d:prop><d:resourcetype/></d:prop></d:propfind>'
)


class SourceError(Exception):
    """Raised when a cloud source can be reached but cannot be enumerated."""


class _HTTPStatusError(SourceError):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"HTTP {status}")


def normalize_source_type(value: object) -> str:
    text = str(value or "").strip().lower()
    if text in {"openlist", "alist"}:
        return "openlist"
    if text == "webdav":
        return "webdav"
    if text in {"p115", "115"}:
        return "p115"
    raise SourceError("来源类型仅支持 OpenList、WebDAV 或 115")


def normalize_source_url(value: object) -> str:
    try:
        return normalize_http_url(value, "来源服务地址")
    except GenerationError as exc:
        raise SourceError(str(exc)) from exc


def normalize_source_path(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return "/"
    if len(text) > 1024:
        raise SourceError("来源路径请控制在 1024 个字符以内")
    if "\x00" in text or "\\" in text:
        raise SourceError("来源路径格式有误")
    if not text.startswith("/"):
        text = "/" + text
    parts = [part for part in text.split("/") if part not in {"", "."}]
    if any(part == ".." for part in parts):
        raise SourceError("来源路径中请勿包含 ..")
    return "/" + "/".join(parts) if parts else "/"


def validate_source_settings(
    source_type: object, source_url: object, source_path: object
) -> tuple[str, str, str]:
    normalized_type = normalize_source_type(source_type)
    normalized_path = normalize_source_path(source_path)
    if normalized_type == "p115":
        return normalized_type, "", normalized_path
    return normalized_type, normalize_source_url(source_url), normalized_path


def _host_label(url: str) -> str:
    return urlsplit(url).netloc or url


def _http_request(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    body: bytes | None = None,
    context: str,
    limit: int = MAX_RESPONSE_BYTES,
) -> tuple[int, bytes]:
    request_headers = {"User-Agent": USER_AGENT, **(headers or {})}
    request = Request(url, data=body, headers=request_headers, method=method)
    try:
        with urlopen(request, timeout=HTTP_TIMEOUT) as response:
            raw = response.read(limit + 1)
            status = int(getattr(response, "status", 200))
    except HTTPError as exc:
        raise _HTTPStatusError(int(exc.code)) from exc
    except (URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise SourceError(f"{context}失败：连接 {_host_label(url)} 异常（{reason}）") from exc
    if len(raw) > limit:
        raise SourceError(f"{context}失败：响应内容过大")
    return status, raw


def _decode_json(raw: bytes, context: str) -> dict:
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SourceError(f"{context}失败：返回内容不是有效的 JSON") from exc
    if not isinstance(data, dict):
        raise SourceError(f"{context}失败：返回内容格式有误")
    return data


def _openlist_post(
    base_url: str,
    endpoint: str,
    payload: dict,
    token: str | None,
    context: str,
) -> dict:
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if token:
        headers["Authorization"] = token
    try:
        _, raw = _http_request(
            base_url.rstrip("/") + endpoint,
            method="POST",
            headers=headers,
            body=json.dumps(payload).encode("utf-8"),
            context=context,
        )
    except _HTTPStatusError as exc:
        if exc.status in {401, 403}:
            raise SourceError(f"{context}失败：OpenList 认证失败或没有访问权限") from exc
        if exc.status == 404:
            raise SourceError(f"{context}失败：接口不存在，请检查服务地址") from exc
        raise SourceError(f"{context}失败：HTTP {exc.status}") from exc
    data = _decode_json(raw, context)
    if str(data.get("code", "")) != "200":
        message = str(data.get("message") or data.get("msg") or "未知错误")[:300]
        raise SourceError(f"{context}失败：{message}")
    return data


def _openlist_list_dir(
    base_url: str, path: str, token: str | None
) -> list[dict]:
    items: list[dict] = []
    page = 1
    while True:
        response = _openlist_post(
            base_url,
            "/api/fs/list",
            {
                "path": path,
                "password": "",
                "page": page,
                "per_page": OPENLIST_PAGE_SIZE,
                "refresh": False,
            },
            token,
            f"OpenList 读取目录 {path}",
        )
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        content = data.get("content") if isinstance(data.get("content"), list) else []
        items.extend(item for item in content if isinstance(item, dict))
        if not content or page >= 10_000:
            break

        has_more = data.get("has_more")
        pages_total = data.get("pages_total")
        total = data.get("total")
        if has_more is False:
            break
        if isinstance(pages_total, int) and pages_total > 0 and page >= pages_total:
            break
        if has_more is None:
            if isinstance(total, int) and len(items) >= total:
                break
            if len(content) < OPENLIST_PAGE_SIZE:
                break
        page += 1
    return items


def _valid_entry_name(name: object) -> bool:
    if not isinstance(name, str):
        return False
    if not name or name.startswith(".") or name in {".", ".."}:
        return False
    if len(name) > 512 or "\x00" in name or "/" in name or "\\" in name:
        return False
    return True


def list_openlist_files(
    source_url: str,
    source_path: str,
    username: str,
    password: str,
) -> list[str]:
    base_url = normalize_source_url(source_url)
    root_path = normalize_source_path(source_path)
    if username:
        response = _openlist_post(
            base_url,
            "/api/auth/login",
            {"username": username, "password": password},
            None,
            "OpenList 登录",
        )
        data = response.get("data") if isinstance(response.get("data"), dict) else {}
        token = data.get("token")
        if not isinstance(token, str) or not token:
            raise SourceError("OpenList 登录成功，但响应中缺少 token")
    else:
        token = password or None

    files: list[str] = []
    visited_directories = 0
    stack: list[tuple[str, str]] = [(root_path, "")]
    while stack:
        current_path, current_rel = stack.pop()
        visited_directories += 1
        if visited_directories > MAX_DIRECTORIES:
            raise SourceError("来源目录数量超过上限，请缩小来源路径范围")
        entries = _openlist_list_dir(base_url, current_path, token)
        for entry in entries:
            name = entry.get("name")
            if not _valid_entry_name(name):
                continue
            child_rel = f"{current_rel}/{name}" if current_rel else name
            child_path = (
                posixpath.join(current_path, name)
                if current_path != "/"
                else "/" + name
            )
            if entry.get("is_dir"):
                stack.append((child_path, child_rel))
            else:
                files.append(child_rel)
                if len(files) > MAX_FILES:
                    raise SourceError("来源文件数量超过上限，请缩小来源路径范围")
    return sorted(files)


def _local_name(tag: object) -> str:
    return str(tag).rsplit("}", 1)[-1]


def _webdav_propfind(
    request_url: str, auth_header: str | None
) -> list[tuple[str, bool]]:
    headers = {
        "Depth": "1",
        "Content-Type": "application/xml; charset=utf-8",
        "Accept": "application/xml, text/xml, */*",
    }
    if auth_header:
        headers["Authorization"] = auth_header
    try:
        _, raw = _http_request(
            request_url,
            method="PROPFIND",
            headers=headers,
            body=DAV_BODY,
            context="WebDAV 列目录",
            limit=MAX_RESPONSE_BYTES,
        )
    except _HTTPStatusError as exc:
        if exc.status in {401, 403}:
            raise SourceError("WebDAV 认证失败或没有访问权限") from exc
        if exc.status == 404:
            raise SourceError("WebDAV 来源路径不存在") from exc
        if exc.status == 405:
            raise SourceError("该服务未启用 WebDAV PROPFIND（HTTP 405）") from exc
        raise SourceError(f"WebDAV 列目录失败：HTTP {exc.status}") from exc
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise SourceError("WebDAV 返回的目录数据不是有效的 XML") from exc

    base_url = request_url if request_url.endswith("/") else request_url + "/"
    root_path = unquote(urlsplit(base_url).path).rstrip("/")
    prefix = root_path + "/" if root_path else "/"
    entries: list[tuple[str, bool]] = []
    for response in root.iter():
        if _local_name(response.tag) != "response":
            continue
        href = None
        for child in response:
            if _local_name(child.tag) == "href" and child.text:
                href = child.text.strip()
                break
        if not href:
            continue
        is_dir = False
        for propstat in response:
            if _local_name(propstat.tag) != "propstat":
                continue
            status_text = ""
            prop = None
            for child in propstat:
                if _local_name(child.tag) == "status" and child.text:
                    status_text = child.text
                elif _local_name(child.tag) == "prop":
                    prop = child
            if prop is None or (status_text and " 200 " not in status_text):
                continue
            for element in prop.iter():
                if _local_name(element.tag) == "collection":
                    is_dir = True
                    break
        full_path = unquote(urlsplit(urljoin(base_url, href)).path).rstrip("/")
        if full_path == root_path:
            continue
        if not full_path.startswith(prefix):
            continue
        name = full_path[len(prefix):]
        if not name or "/" in name:
            continue
        entries.append((name, is_dir))
    return entries


def _webdav_url(base_url: str, remote_path: str) -> str:
    parts = urlsplit(base_url)
    base_path = parts.path.rstrip("/")
    encoded = "/".join(
        quote(segment, safe="")
        for segment in remote_path.strip("/").split("/")
        if segment
    )
    if encoded:
        path = f"{base_path}/{encoded}/"
    else:
        path = f"{base_path}/" if base_path else "/"
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))


def list_webdav_files(
    source_url: str,
    source_path: str,
    username: str,
    password: str,
) -> list[str]:
    base_url = normalize_source_url(source_url)
    root_path = normalize_source_path(source_path)
    auth_header = None
    if username or password:
        token = base64.b64encode(f"{username}:{password}".encode("utf-8")).decode("ascii")
        auth_header = "Basic " + token

    files: list[str] = []
    visited_directories = 0
    stack: list[tuple[str, str, str]] = [
        (root_path, "", _webdav_url(base_url, root_path))
    ]
    while stack:
        current_path, current_rel, url = stack.pop()
        visited_directories += 1
        if visited_directories > MAX_DIRECTORIES:
            raise SourceError("来源目录数量超过上限，请缩小来源路径范围")
        entries = sorted(_webdav_propfind(url, auth_header), key=lambda item: item[0])
        for name, is_dir in entries:
            if not _valid_entry_name(name):
                continue
            child_rel = f"{current_rel}/{name}" if current_rel else name
            if is_dir:
                child_path = (
                    posixpath.join(current_path, name)
                    if current_path != "/"
                    else "/" + name
                )
                stack.append((child_path, child_rel, _webdav_url(base_url, child_path)))
            else:
                files.append(child_rel)
                if len(files) > MAX_FILES:
                    raise SourceError("来源文件数量超过上限，请缩小来源路径范围")
    return sorted(files)


def _p115_error(exc: Exception) -> str:
    message = str(exc).strip() or exc.__class__.__name__
    return message.replace("\n", " ")[:280]


def _p115_get_id(get_id_fn, client, path: str, *, ensure_file: bool = False, refresh: bool = False):
    """Work around p115client get_id_to_path leaving ``patht`` unbound for leading-slash paths."""
    if str(path or "").strip() in {"", "/"}:
        return 0
    kwargs = {"ensure_file": ensure_file}
    if refresh:
        kwargs["refresh"] = True
    try:
        return get_id_fn(
            client,
            path=path,
            **kwargs,
        )
    except UnboundLocalError as exc:
        message = str(exc)
        if "patht" not in message and "path" not in message:
            raise
        relaxed = str(path).lstrip("/")
        try:
            return get_id_fn(
                client,
                path=relaxed,
                **kwargs,
            )
        except UnboundLocalError as retry_exc:
            if "patht" not in str(retry_exc) and "path" not in str(retry_exc):
                raise
            return get_id_fn(
                client,
                {"path": relaxed},
                **kwargs,
            )


def _load_p115client():
    try:
        prepare_p115client()
        from p115client import P115Client
        from p115client.tool import get_id, iter_files
    except Exception as exc:  # noqa: BLE001
        raise SourceError(f"115 客户端加载失败：{_p115_error(exc)}") from exc
    return P115Client, get_id, iter_files


def _new_p115_client(cookies: str):
    P115Client, _, _ = _load_p115client()
    try:
        return P115Client(cookies)
    except Exception as exc:  # noqa: BLE001 - surface a sanitized error
        raise SourceError(f"115 客户端初始化失败：{_p115_error(exc)}") from exc


def delete_p115_files(cookies: str, file_ids: list[str]) -> None:
    client = _new_p115_client(cookies)
    try:
        client.fs_delete(file_ids)
    except Exception as exc:  # noqa: BLE001 - surface a sanitized error
        raise SourceError(f"115 文件删除失败：{_p115_error(exc)}") from exc


_P115_DIR_CACHE: dict[str, tuple[float, list[dict]]] = {}
_P115_DIR_CACHE_LOCK = threading.Lock()
_P115_DIR_CACHE_TTL = 120.0
_P115_DIR_CACHE_MAX = 400
_P115_FILE_ORIGINS = (
    "https://webapi.115.com",
    "http://web.api.115.com",
    "https://115cdn.com/webapi",
    "https://115vod.com/webapi",
)


def _p115_dir_cache_key(cookies: str, cid: int | str) -> str:
    digest = hashlib.sha256(cookies.encode("utf-8")).hexdigest()[:20]
    return f"{digest}:{cid}"


def _p115_dir_cache_get(cookies: str, cid: int | str) -> list[dict] | None:
    key = _p115_dir_cache_key(cookies, cid)
    now = time.monotonic()
    with _P115_DIR_CACHE_LOCK:
        entry = _P115_DIR_CACHE.get(key)
        if not entry:
            return None
        expires_at, directories = entry
        if expires_at <= now:
            _P115_DIR_CACHE.pop(key, None)
            return None
        return [dict(item) for item in directories]


def _p115_dir_cache_put(cookies: str, cid: int | str, directories: list[dict]) -> None:
    key = _p115_dir_cache_key(cookies, cid)
    with _P115_DIR_CACHE_LOCK:
        if len(_P115_DIR_CACHE) >= _P115_DIR_CACHE_MAX:
            _P115_DIR_CACHE.clear()
        _P115_DIR_CACHE[key] = (
            time.monotonic() + _P115_DIR_CACHE_TTL,
            [dict(item) for item in directories],
        )


def _p115_dirs_from_entries(entries: object, base_path: str) -> list[dict]:
    directories: list[dict] = []
    seen: set[str] = set()
    if not isinstance(entries, list):
        return directories
    for attr in entries:
        if not isinstance(attr, dict):
            continue
        is_dir = attr.get("is_dir")
        if is_dir is None:
            if "n" in attr:
                is_dir = "fid" not in attr
            elif "fn" in attr:
                is_dir = str(attr.get("fc")) == "0"
            elif "file_name" in attr or "category_name" in attr:
                if "file_category" in attr:
                    is_dir = str(attr.get("file_category")) == "0"
                elif "sha1" in attr:
                    is_dir = not attr.get("sha1")
                elif "file_sha1" in attr:
                    is_dir = not attr.get("file_sha1")
                elif "category_id" in attr:
                    is_dir = "file_id" not in attr
                else:
                    is_dir = not ("file_size" in attr or "size" in attr)
            elif "cid" in attr:
                is_dir = "fid" not in attr
            elif "f" in attr:
                is_dir = str(attr.get("f")) == "0"
            else:
                is_dir = not ("s" in attr or "fs" in attr)
        if not is_dir:
            continue
        name = str(
            attr.get("n")
            or attr.get("name")
            or attr.get("file_name")
            or attr.get("category_name")
            or attr.get("fn")
            or ""
        ).strip()
        if not name:
            continue
        child = posixpath.join(base_path, name)
        if child in seen:
            continue
        seen.add(child)
        raw_id = attr.get("cid")
        if raw_id in (None, ""):
            raw_id = attr.get("id")
        if raw_id in (None, ""):
            raw_id = attr.get("file_id")
        if raw_id in (None, ""):
            raw_id = attr.get("category_id")
        if raw_id in (None, ""):
            raw_id = attr.get("fileId")
        if raw_id in (None, ""):
            raw_id = attr.get("categoryId")
        if raw_id in (None, ""):
            raw_id = attr.get("fid")
        try:
            child_cid = str(int(raw_id)) if raw_id not in (None, "") else None
        except (TypeError, ValueError):
            child_cid = None
        item = {"name": name, "path": child}
        if child_cid is not None:
            item["cid"] = child_cid
        directories.append(item)
    directories.sort(key=lambda item: item["name"].lower())
    return directories


def _p115_fetch_dir_page(client, payload: dict) -> dict:
    errors: list[str] = []
    for origin in _P115_FILE_ORIGINS:
        try:
            response = client.fs_files(payload, base_url=origin)
        except Exception as exc:  # noqa: BLE001
            errors.append(_p115_error(exc))
            continue
        if isinstance(response, dict) and isinstance(response.get("data"), list):
            if response.get("state") is False:
                errors.append(_p115_error(Exception(str(response.get("error") or "状态为空"))))
                continue
            return response
        errors.append("返回格式有误")
    try:
        response = client.fs_files_app(payload)
        if isinstance(response, dict) and isinstance(response.get("data"), list):
            return response
    except Exception as exc:  # noqa: BLE001
        errors.append(_p115_error(exc))
    raise SourceError("115 目录读取失败：" + "；".join(dict.fromkeys(errors[-3:])))


def _list_p115_child_dirs(client, cid: int | str, base_path: str) -> list[dict]:
    """List only the current directory, using the lightweight paginated webapi."""
    directories: list[dict] = []
    seen: set[str] = set()
    offset = 0
    for _page in range(50):
        payload = {
            "cid": str(cid if cid not in (None, "") else "0"),
            "cur": 1,
            "show_dir": 1,
            "limit": 1150,
            "offset": offset,
            "asc": 1,
            "fc_mix": 1,
            "o": "user_ptime",
        }
        response = _p115_fetch_dir_page(client, payload)
        data = response.get("data") or []
        for item in _p115_dirs_from_entries(data, base_path):
            if item["path"] not in seen:
                seen.add(item["path"])
                directories.append(item)
        try:
            count = int(response.get("count") or 0)
        except (TypeError, ValueError):
            count = 0
        offset += len(data)
        if not data or (count > 0 and offset >= count):
            break
    directories.sort(key=lambda item: item["name"].lower())
    return directories


def _browse_p115_children(
    client, cookies: str, cid_value: int, base_path: str, *, refresh: bool = False
) -> list[dict]:
    if not refresh:
        cached = _p115_dir_cache_get(cookies, cid_value)
        if cached is not None:
            for item in cached:
                item["path"] = posixpath.join(base_path, item["name"])
            return cached
    directories = _list_p115_child_dirs(client, cid_value, base_path)
    _p115_dir_cache_put(
        cookies,
        cid_value,
        [
            {key: value for key, value in item.items() if key in {"name", "cid"}}
            for item in directories
        ],
    )
    return directories


def browse_p115_directories(
    cookies: str,
    path: str = "/",
    cid: int | str | None = None,
    refresh: bool = False,
) -> dict:
    cookies = str(cookies or "").strip()
    if not cookies:
        raise SourceError("请先在左侧「账号登陆」中登录 115 账号")
    current = normalize_source_path(path)
    client = _new_p115_client(cookies)
    if cid is not None and str(cid).strip() != "":
        try:
            cid_value = int(str(cid).strip())
        except ValueError as exc:
            raise SourceError("115 目录标识有误") from exc
    else:
        cid_value = 0
        prefix_parts: list[str] = []
        for part in [item for item in current.split("/") if item]:
            base_path = "/" + "/".join(prefix_parts) if prefix_parts else "/"
            children = _browse_p115_children(
                client, cookies, cid_value, base_path, refresh=refresh
            )
            match = next(
                (item for item in children if item["name"] == part), None
            )
            if match is None:
                normalized_part = unicodedata.normalize("NFKC", part).strip().casefold()
                match = next(
                    (
                        item
                        for item in children
                        if unicodedata.normalize("NFKC", item["name"]).strip().casefold()
                        == normalized_part
                    ),
                    None,
                )
            if not match or "cid" not in match:
                raise SourceError(
                    f"115 目录不存在或当前 Cookies 无权访问：{current}"
                )
            cid_value = int(match["cid"])
            prefix_parts.append(part)

    directories = _browse_p115_children(
        client, cookies, cid_value, current, refresh=refresh
    )
    parent = None if current == "/" else (posixpath.dirname(current) or "/")
    return {
        "cid": str(cid_value),
        "path": current,
        "parent": parent,
        "directories": directories,
    }


def list_p115_entries(library: dict) -> list[dict]:
    cookies = str(library.get("source_password") or "").strip()
    if not cookies:
        raise SourceError("请先在左侧「账号登陆」中扫码登录 115 账号")
    root_path = normalize_source_path(library.get("source_path"))
    _, get_id, iter_files = _load_p115client()
    client = _new_p115_client(cookies)
    try:
        cid = int(_p115_get_id(get_id, client, root_path, ensure_file=False))
    except Exception as exc:  # noqa: BLE001
        raise SourceError(f"115 目录不存在或当前 Cookies 无权访问：{root_path}") from exc
    if cid <= 0:
        raise SourceError(f"115 目录不存在：{root_path}")

    entries: list[dict] = []
    seen_paths: set[str] = set()
    try:
        attrs = iter_files(
            client,
            cid,
            type=99,
            with_path=True,
            max_workers=3,
            cooldown=0.5,
        )
        for attr in attrs:
            if not isinstance(attr, dict) or attr.get("is_dir"):
                continue
            raw_path = attr.get("path")
            if not raw_path:
                continue
            full_path = "/" + str(raw_path).lstrip("/")
            if root_path == "/":
                rel_path = full_path.lstrip("/")
            elif full_path.startswith(root_path + "/"):
                rel_path = full_path[len(root_path) + 1:]
            else:
                # Some iter_files versions return a path relative to the target directory.
                rel_path = str(raw_path).lstrip("/")
            if not rel_path or rel_path in seen_paths:
                continue
            pickcode = str(attr.get("pickcode") or attr.get("pick_code") or "")
            if not pickcode and attr.get("id") is not None:
                try:
                    pickcode = str(client.to_pickcode(int(attr["id"])))
                except Exception:  # noqa: BLE001
                    pickcode = ""
            if not pickcode:
                continue
            seen_paths.add(rel_path)
            entries.append(
                {
                    "path": rel_path,
                    "pickcode": pickcode,
                    "file_id": str(attr.get("id") or attr.get("fid") or ""),
                    "sha1": str(attr.get("sha1") or ""),
                    "size": attr.get("size") or 0,
                }
            )
    except SourceError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise SourceError(f"115 扫描失败：{_p115_error(exc)}") from exc
    return sorted(entries, key=lambda item: item["path"])


def _p115_web_is_dir(attr: dict) -> bool:
    if "fc" in attr:
        try:
            return int(attr["fc"]) == 0
        except (TypeError, ValueError):
            return False
    if "sha" in attr or "sha1" in attr:
        return not (attr.get("sha") or attr.get("sha1"))
    if "cid" in attr:
        return "fid" not in attr
    return not ("s" in attr or "fs" in attr)


def _p115_web_name(attr: dict) -> str:
    return str(attr.get("n") or attr.get("fn") or attr.get("file_name") or "").strip()


def _p115_resolve_cid_web(client, path: str) -> int:
    normalized = normalize_source_path(path)
    if normalized == "/":
        return 0
    current = 0
    parts: list[str] = []
    for part in [item for item in normalized.split("/") if item]:
        base_path = "/" + "/".join(parts) if parts else "/"
        children = _list_p115_child_dirs(client, current, base_path)
        match = next((item for item in children if item["name"] == part), None)
        if not match or not match.get("cid"):
            raise SourceError(f"115 目录不存在或当前 Cookies 无权访问：{normalized}")
        current = int(match["cid"])
        parts.append(part)
    return current


def list_p115_entries_webapi(cookies: str, source_path: str) -> list[dict]:
    cookies = str(cookies or "").strip()
    if not cookies:
        raise SourceError("请先在左侧「账号登陆」中扫码登录 115 账号")
    client = _new_p115_client(cookies)
    root_cid = _p115_resolve_cid_web(client, source_path)
    entries: list[dict] = []
    stack: list[tuple[int, str]] = [(root_cid, "")]
    visited: set[int] = set()
    while stack:
        cid, relative_dir = stack.pop()
        if cid in visited:
            continue
        visited.add(cid)
        offset = 0
        for _page in range(100):
            payload = {
                "cid": str(cid),
                "cur": 1,
                "show_dir": 1,
                "limit": 1150,
                "offset": offset,
                "asc": 1,
                "fc_mix": 1,
                "o": "user_ptime",
            }
            response = _p115_fetch_dir_page(client, payload)
            data = response.get("data") or []
            for attr in data:
                if not isinstance(attr, dict):
                    continue
                name = _p115_web_name(attr)
                if not name:
                    continue
                child_rel = posixpath.join(relative_dir, name) if relative_dir else name
                if _p115_web_is_dir(attr):
                    raw_cid = attr.get("cid") or attr.get("id") or attr.get("file_id")
                    try:
                        child_cid = int(raw_cid)
                    except (TypeError, ValueError):
                        continue
                    stack.append((child_cid, child_rel))
                    continue
                file_id = str(attr.get("fid") or attr.get("id") or attr.get("file_id") or "")
                pickcode = str(attr.get("pc") or attr.get("pickcode") or attr.get("pick_code") or "")
                if not file_id or not pickcode:
                    continue
                entries.append(
                    {
                        "path": child_rel,
                        "pickcode": pickcode,
                        "file_id": file_id,
                        "sha1": str(attr.get("sha") or attr.get("sha1") or ""),
                        "size": int(attr.get("s") or attr.get("fs") or 0),
                    }
                )
            try:
                count = int(response.get("count") or 0)
            except (TypeError, ValueError):
                count = 0
            offset += len(data)
            if not data or (count > 0 and offset >= count):
                break
    return sorted(entries, key=lambda item: item["path"])


def list_p115_tree_with_client(client, source_path: str) -> list[dict]:
    root_path = normalize_source_path(source_path)
    root_cid = _p115_resolve_cid_web(client, root_path)
    entries: list[dict] = []
    stack: list[tuple[int, str]] = [(root_cid, "")]
    visited: set[int] = set()
    while stack:
        cid, relative_dir = stack.pop()
        if cid in visited:
            continue
        visited.add(cid)
        offset = 0
        for _page in range(100):
            payload = {
                "cid": str(cid),
                "cur": 1,
                "show_dir": 1,
                "limit": 1150,
                "offset": offset,
                "asc": 1,
                "fc_mix": 1,
                "o": "user_ptime",
            }
            response = _p115_fetch_dir_page(client, payload)
            data = response.get("data") or []
            for attr in data:
                if not isinstance(attr, dict):
                    continue
                name = _p115_web_name(attr)
                if not name:
                    continue
                child_rel = posixpath.join(relative_dir, name) if relative_dir else name
                is_dir = _p115_web_is_dir(attr)
                raw_id = (
                    attr.get("cid") or attr.get("id") or attr.get("file_id")
                    if is_dir
                    else attr.get("fid") or attr.get("id") or attr.get("file_id")
                )
                entry_id = str(raw_id or "")
                if not entry_id:
                    continue
                entry = {
                    "id": entry_id,
                    "name": name,
                    "rel_path": child_rel,
                    "path": (
                        "/" + child_rel
                        if root_path == "/"
                        else root_path.rstrip("/") + "/" + child_rel
                    ),
                    "is_dir": is_dir,
                    "size": int(attr.get("s") or attr.get("fs") or 0),
                    "pickcode": str(
                        attr.get("pc") or attr.get("pickcode") or attr.get("pick_code") or ""
                    ),
                    "sha1": str(attr.get("sha") or attr.get("sha1") or ""),
                }
                entries.append(entry)
                if is_dir:
                    try:
                        stack.append((int(entry_id), child_rel))
                    except (TypeError, ValueError):
                        continue
            try:
                count = int(response.get("count") or 0)
            except (TypeError, ValueError):
                count = 0
            offset += len(data)
            if not data or (count > 0 and offset >= count):
                break
    return sorted(entries, key=lambda item: item["rel_path"])


def resolve_p115_download_url(library: dict, pickcode: str, user_agent: str = "") -> str:
    cookies = str(library.get("source_password") or "").strip()
    if not cookies:
        raise SourceError("缺少 115 登录凭据，请先在左侧「账号登陆」中登录")
    if not pickcode:
        raise SourceError("缺少 115 文件标识")
    client = _new_p115_client(cookies)
    try:
        url = str(
            client.download_url(
                str(pickcode),
                user_agent=str(user_agent or "")[:512],
                app="android",
            )
        )
    except Exception as exc:  # noqa: BLE001
        raise SourceError(f"115 下载链接获取失败：{_p115_error(exc)}") from exc
    if not url.startswith(("http://", "https://")):
        raise SourceError("115 返回的下载地址格式有误")
    return url


def list_source_entries(library: dict) -> list[dict]:
    source_type = normalize_source_type(library.get("source_type"))
    if source_type == "p115":
        return list_p115_entries(library)
    source_url = str(library.get("source_url") or "")
    source_path = str(library.get("source_path") or "/")
    username = str(library.get("source_username") or "")
    password = str(library.get("source_password") or "")
    if source_type == "openlist":
        paths = list_openlist_files(source_url, source_path, username, password)
    else:
        paths = list_webdav_files(source_url, source_path, username, password)
    return [{"path": path, "pickcode": ""} for path in paths]


def list_source_files(library: dict) -> list[str]:
    return [entry["path"] for entry in list_source_entries(library)]
