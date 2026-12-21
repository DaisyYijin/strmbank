from __future__ import annotations

import posixpath
import re
import json
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from . import cloud


class TransferError(RuntimeError):
    pass


def _extract_receive_code(text: str, url: str) -> str:
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    for key in ("password", "pwd", "receive_code", "code"):
        values = query.get(key) or []
        if values and str(values[0]).strip():
            return str(values[0]).strip()
    match = re.search(
        r"(?:提取码|访问码|密码|口令)\s*[:：=]?\s*([a-zA-Z0-9]{4,12})",
        text,
        re.IGNORECASE,
    )
    return match.group(1) if match else ""


def _clean_url(value: str) -> str:
    return value.strip().rstrip("。，,;；)）]】>》\"'")


def parse_transfer_message(text: object) -> dict | None:
    """Detect a supported magnet/share/download URL in a chat message."""

    source = str(text or "").strip()
    if not source:
        return None
    magnet = re.search(r"(?i)magnet:\?[^\s<>\"']+", source)
    if magnet:
        url = _clean_url(magnet.group(0))
        hash_match = re.search(r"(?i)xt=urn:btih:([a-z0-9]+)", url)
        return {
            "kind": "magnet",
            "label": "磁力链接",
            "url": url,
            "share_code": "",
            "receive_code": "",
            "info_hash": hash_match.group(1) if hash_match else "",
        }
    url_match = re.search(r"https?://[^\s<>\"']+", source)
    if not url_match:
        return None
    url = _clean_url(url_match.group(0))
    parsed_url = urllib.parse.urlsplit(url)
    host = (parsed_url.hostname or "").lower()
    receive_code = _extract_receive_code(source, url)
    path_parts = [part for part in parsed_url.path.split("/") if part]
    share_code = path_parts[1] if len(path_parts) >= 2 and path_parts[0] == "s" else ""
    if host.endswith("115.com") or host.endswith("115cdn.com") or host.endswith("115vod.com"):
        if share_code:
            return {
                "kind": "115_share",
                "label": "115 分享链接",
                "url": url,
                "share_code": share_code,
                "receive_code": receive_code,
                "info_hash": "",
            }
    if host.endswith("alipan.com") or host.endswith("aliyundrive.com"):
        if share_code:
            return {
                "kind": "aliyun_share",
                "label": "阿里云盘分享链接",
                "url": url,
                "share_code": share_code,
                "receive_code": receive_code,
                "info_hash": "",
            }
    return {
        "kind": "url",
        "label": "下载链接",
        "url": url,
        "share_code": "",
        "receive_code": "",
        "info_hash": "",
    }


def _list_from_response(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        for key in ("list", "tasks", "items", "data", "rows"):
            value = payload.get(key)
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                nested = _list_from_response(value)
                if nested:
                    return nested
    return []


def _response_error(payload: object) -> str:
    if not isinstance(payload, dict):
        return ""
    for key in ("error", "errmsg", "message", "msg"):
        value = str(payload.get(key) or "").strip()
        if value and value.lower() not in {"ok", "success", "0"}:
            if payload.get("state") is False or payload.get("success") is False or key in {"error", "errmsg"}:
                return value
    if payload.get("state") is False or payload.get("success") is False:
        return str(payload.get("message") or payload.get("error") or "115 接口返回失败")
    return ""


def _client_and_target(cookies: str, target_path: str):
    if not str(cookies or "").strip():
        raise TransferError("请先登录 115 网盘")
    client = cloud._new_p115_client(cookies)
    normalized = cloud.normalize_source_path(target_path)
    cid = _resolve_target_cid(client, normalized)
    return client, cid


def _resolve_target_cid(client, target_path: str) -> int:
    try:
        return int(cloud._p115_resolve_cid_web(client, target_path))
    except Exception:
        parts = [part for part in target_path.split("/") if part]
        current = 0
        current_path = ""
        for part in parts:
            current_path += "/" + part
            try:
                current = int(cloud._p115_resolve_cid_web(client, current_path))
                continue
            except Exception:
                pass
            try:
                response = client.fs_mkdir(part, pid=current)
                _response_error(response)
            except Exception:
                pass
            try:
                current = int(cloud._p115_resolve_cid_web(client, current_path))
            except Exception as exc:
                raise TransferError(f"创建 115 转存目录失败：{current_path}") from exc
        return current


def transfer_115_share(
    cookies: str,
    share: dict,
    target_path: str,
) -> dict:
    client, cid = _client_and_target(cookies, target_path)
    share_code = str(share.get("share_code") or "").strip()
    receive_code = str(share.get("receive_code") or "").strip()
    if not share_code:
        raise TransferError("115 分享链接缺少分享码")
    snap_payload = {
        "share_code": share_code,
        "receive_code": receive_code,
        "cid": 0,
        "limit": 100,
        "offset": 0,
    }
    try:
        snap = client.share_snap(snap_payload)
    except Exception as exc:
        raise TransferError(f"读取 115 分享内容失败：{exc}") from exc
    error = _response_error(snap)
    if error:
        raise TransferError(f"读取 115 分享内容失败：{error}")
    items = _list_from_response(snap)
    file_ids: list[str] = []
    for item in items:
        file_id = item.get("file_id") or item.get("fid") or item.get("id")
        if file_id not in (None, ""):
            file_ids.append(str(file_id))
    if not file_ids:
        raise TransferError("115 分享链接中没有可用文件")
    receive_payload = {
        "share_code": share_code,
        "receive_code": receive_code,
        "file_id": ",".join(file_ids),
        "cid": cid,
    }
    try:
        received = client.share_receive(receive_payload)
    except Exception as exc:
        raise TransferError(f"115 分享转存失败：{exc}") from exc
    error = _response_error(received)
    if error:
        raise TransferError(f"115 分享转存失败：{error}")
    return {"files": len(file_ids), "message": f"已转存 {len(file_ids)} 个文件"}


def create_cloud_task(
    cookies: str,
    url: str,
    target_path: str,
    info_hash: str = "",
) -> dict:
    client, cid = _client_and_target(cookies, target_path)
    try:
        response = client.clouddownload_task_add_url(
            {"url": url, "wp_path_id": cid}
        )
    except Exception as exc:
        raise TransferError(f"提交 115 云下载任务失败：{exc}") from exc
    error = _response_error(response)
    if error:
        raise TransferError(f"提交 115 云下载任务失败：{error}")
    task_id = ""
    if isinstance(response, dict):
        for key in ("task_id", "info_hash", "hash", "id"):
            value = response.get(key)
            if value not in (None, ""):
                task_id = str(value)
                break
        if not task_id and isinstance(response.get("data"), dict):
            for key in ("task_id", "info_hash", "hash", "id"):
                value = response["data"].get(key)
                if value not in (None, ""):
                    task_id = str(value)
                    break
    return {
        "task_id": task_id or info_hash,
        "info_hash": info_hash,
        "response": response,
    }


def upload_local_file(
    cookies: str,
    local_path: object,
    target_path: str,
) -> dict:
    """Upload a generated local file into a 115 directory."""
    path = Path(str(local_path or ""))
    if not path.is_file():
        raise TransferError(f"待上传文件不存在：{path}")
    client, cid = _client_and_target(cookies, target_path)
    try:
        response = client.upload_file(str(path), pid=cid)
    except Exception as exc:  # noqa: BLE001
        raise TransferError(f"上传文件到 115 失败：{exc}") from exc
    error = _response_error(response)
    if error:
        raise TransferError(f"上传文件到 115 失败：{error}")
    return response if isinstance(response, dict) else {}


def _task_matches(item: dict, task_id: str, info_hash: str) -> bool:
    for key in ("task_id", "info_hash", "infoHash", "hash", "id", "url"):
        value = str(item.get(key) or "").lower()
        if not value:
            continue
        if task_id and task_id.lower() in value:
            return True
        if info_hash and info_hash.lower() in value:
            return True
    return False


def _extract_lixian_tasks(payload: object) -> list[dict]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("data", "info"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        if isinstance(value, dict):
            for nested in ("tasks", "list", "info"):
                if isinstance(value.get(nested), list):
                    return [item for item in value[nested] if isinstance(item, dict)]
    for key in ("tasks", "list", "info"):
        if isinstance(payload.get(key), list):
            return [item for item in payload[key] if isinstance(item, dict)]
    return []


def _poll_web_lixian(cookies: str, task_id: str, info_hash: str) -> dict | None:
    """Poll 115's plain web offline task history, matching the reference project."""
    if not str(cookies or "").strip():
        return None
    try:
        body = urllib.parse.urlencode({"page": 1}).encode("utf-8")
        request = urllib.request.Request(
            "https://115.com/web/lixian/?ac=task_lists",
            data=body,
            headers={
                "User-Agent": "Mozilla/5.0 115Browser/27.0.5.7",
                "Referer": "https://115.com/",
                "Cookie": str(cookies),
                "Content-Type": "application/x-www-form-urlencoded",
            },
            method="POST",
        )
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(request, timeout=15) as response:
            raw = response.read(4 * 1024 * 1024)
        payload = json.loads(raw.decode("utf-8", errors="replace"))
        if isinstance(payload, dict) and payload.get("state") is False:
            return None
        tasks = _extract_lixian_tasks(payload)
        matched = next((item for item in tasks if _task_matches(item, task_id, info_hash)), None)
        if not matched:
            return None
        raw_status = str(matched.get("status") if matched.get("status") is not None else matched.get("state") or "").strip().lower()
        try:
            percent = float(str(matched.get("percentDone") if matched.get("percentDone") is not None else matched.get("percent") or 0).strip().rstrip("%"))
        except (TypeError, ValueError):
            percent = 0.0
        if percent > 1:
            percent /= 100.0
        if raw_status in {"2", "completed", "complete", "done", "finished", "完成", "已完成"} or "完成" in raw_status:
            return {"status": "completed", "message": "115 离线下载已完成", "item": matched}
        if raw_status in {"-1", "failed", "fail", "error", "失败"} or any(word in raw_status for word in ("失败", "failed", "error")):
            return {"status": "failed", "message": str(matched.get("message") or matched.get("error") or "115 离线下载失败"), "item": matched}
        return {"status": "running", "message": f"115 离线下载进行中（{percent * 100:.1f}%）", "item": matched}
    except Exception:  # noqa: BLE001
        return None


def poll_cloud_task(
    cookies: str,
    task_id: str,
    info_hash: str = "",
) -> dict:
    lixian = _poll_web_lixian(cookies, task_id, info_hash) if "=" in str(cookies or "") else None
    if lixian is not None:
        return lixian
    client = cloud._new_p115_client(cookies)
    try:
        response = client.clouddownload_task_list(
            {"page": 1, "page_size": 100, "stat": 0}
        )
    except Exception as exc:
        raise TransferError(f"读取 115 云下载任务失败：{exc}") from exc
    items = _list_from_response(response)
    matched = next(
        (item for item in items if _task_matches(item, task_id, info_hash)),
        None,
    )
    if not matched:
        return {"status": "pending", "message": "云下载任务尚未出现在任务列表"}
    status = str(
        matched.get("status")
        or matched.get("stat")
        or matched.get("state")
        or matched.get("task_status")
        or ""
    ).strip()
    lowered = status.lower()
    try:
        raw_percent = (
            matched.get("percent")
            if matched.get("percent") is not None
            else matched.get("progress")
            if matched.get("progress") is not None
            else matched.get("percentDone")
            if matched.get("percentDone") is not None
            else 0
        )
        percent = float(str(raw_percent).strip().rstrip("%"))
    except (TypeError, ValueError):
        percent = 0.0
    if percent > 1:
        percent = percent / 100.0
    completed_statuses = {"2", "10", "11", "completed", "complete", "finished", "finish", "success", "done", "完成", "已完成", "下载完成"}
    failed_statuses = {"-1", "failed", "fail", "error", "失败", "下载失败"}
    running_statuses = {"0", "1", "-1", "running", "downloading", "pending", "下载中", "进行中", "等待中"}
    if lowered in completed_statuses or any(word in lowered for word in ("完成", "completed", "done")) or (percent >= 1 and lowered not in running_statuses):
        return {"status": "completed", "message": "115 云下载已完成", "item": matched}
    if lowered in failed_statuses or any(word in lowered for word in ("失败", "failed", "error")):
        return {
            "status": "failed",
            "message": str(matched.get("message") or matched.get("error") or "115 云下载失败"),
            "item": matched,
        }
    progress_text = f"（{percent * 100:.1f}%）" if percent > 0 else ""
    return {"status": "running", "message": f"115 云下载进行中{progress_text}", "item": matched}


def target_has_files(cookies: str, target_path: str) -> bool:
    try:
        entries = cloud.list_p115_entries_webapi(cookies, target_path)
    except Exception:
        return False
    return bool(entries)
