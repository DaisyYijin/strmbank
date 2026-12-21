from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import struct
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from copy import deepcopy

from .generator import GenerationError, normalize_http_url


class NotificationError(Exception):
    """A notification channel failed to send or validate a message."""


DEFAULT_NOTIFICATIONS = {
    "telegram": {
        "enabled": False,
        "token": "",
        "chat_id": "",
    },
    "wecom": {
        "enabled": False,
        "corp_id": "",
        "secret": "",
        "agent_id": "",
        "api_url": "https://qyapi.weixin.qq.com",
        "to_user": "@all",
        "token": "",
        "encoding_aes_key": "",
    },
    "qq": {
        "enabled": False,
        "api_url": "http://127.0.0.1:3000",
        "access_token": "",
        "target_type": "group",
        "target": "",
        "admin": "",
        "event_token": "",
    },
    "emby": {
        "enabled": False,
        "token": "",
        "delete_files": False,
    },
}


def _as_bool(value: object, label: str) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError(f"{label}选项有误")


def _as_text(value: object, max_length: int, label: str) -> str:
    text = str(value or "").strip()
    if len(text) > max_length:
        raise ValueError(f"{label}过长")
    return text


def _as_url(value: object, label: str, default: str = "") -> str:
    raw = str(value or "").strip()
    if not raw:
        raw = default
    if not raw:
        return ""
    try:
        return normalize_http_url(raw, label)
    except GenerationError as exc:
        raise ValueError(str(exc)) from exc


def _clean_url_or_empty(value: object, label: str, default: str) -> str:
    raw = str(value or "").strip()
    return _as_url(raw, label, default) if raw else default


def load_notification_config(raw: str | dict | None) -> dict:
    config = deepcopy(DEFAULT_NOTIFICATIONS)
    if isinstance(raw, str) and raw.strip():
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError:
            raw = None
    if not isinstance(raw, dict):
        return config
    for channel in ("telegram", "wecom", "qq", "emby"):
        section = raw.get(channel)
        if isinstance(section, dict):
            config[channel].update(section)
    config["emby"].pop("events", None)
    return config


def _validate_telegram(section: dict) -> None:
    if not section["enabled"]:
        return
    if not section["token"]:
        raise ValueError("请填写 Telegram Bot Token")
    if not section["chat_id"]:
        raise ValueError("请填写 Telegram Chat ID")


def _validate_wecom(section: dict) -> None:
    if section["encoding_aes_key"]:
        try:
            raw = base64.b64decode(section["encoding_aes_key"] + "=")
        except Exception as exc:  # noqa: BLE001
            raise ValueError("企业微信 EncodingAESKey 格式有误") from exc
        if len(raw) != 32:
            raise ValueError("企业微信 EncodingAESKey 需为 43 位")
    if bool(section["token"]) != bool(section["encoding_aes_key"]):
        raise ValueError("企业微信回调 Token 与 EncodingAESKey 需同时填写")
    if section["enabled"]:
        if not section["corp_id"]:
            raise ValueError("请填写企业微信企业 ID")
        if not section["secret"]:
            raise ValueError("请填写企业微信应用 Secret")
        if not section["agent_id"] or not str(section["agent_id"]).isdigit():
            raise ValueError("请填写企业微信应用 Agent ID")
        _as_url(section["api_url"], "企业微信 API 地址", "https://qyapi.weixin.qq.com")


def _validate_qq(section: dict) -> None:
    if section["target_type"] not in {"group", "private"}:
        raise ValueError("QQ 消息目标类型有误")
    if section["enabled"]:
        if not section["api_url"]:
            raise ValueError("请填写 QQ OneBot 服务地址")
        _as_url(section["api_url"], "QQ OneBot 服务地址")
        if not section["target"]:
            raise ValueError("请填写 QQ 目标群号或 QQ 号")


def _validate_emby(section: dict) -> None:
    if (section["enabled"] or section["delete_files"]) and not section["token"]:
        section["token"] = secrets.token_urlsafe(24)


def merge_notification_config(current: dict | None, payload: object) -> dict:
    if not isinstance(payload, dict):
        raise ValueError("提交的数据格式有误")
    config = load_notification_config(current)
    for channel in ("telegram", "wecom", "qq", "emby"):
        if channel not in payload:
            continue
        update = payload[channel]
        if not isinstance(update, dict):
            raise ValueError(f"{channel} 配置格式有误")
        section = config[channel]
        if channel == "telegram":
            for key in ("token", "chat_id"):
                if key in update:
                    section[key] = _as_text(update[key], 512, f"Telegram {key}")
            if "enabled" in update:
                section["enabled"] = _as_bool(update["enabled"], "Telegram 启用状态")
            _validate_telegram(section)
        elif channel == "wecom":
            for key, label, limit in (
                ("corp_id", "企业微信企业 ID", 256),
                ("secret", "企业微信应用 Secret", 512),
                ("agent_id", "企业微信 Agent ID", 64),
                ("to_user", "企业微信接收用户", 256),
                ("token", "企业微信回调 Token", 256),
                ("encoding_aes_key", "企业微信 EncodingAESKey", 128),
            ):
                if key in update:
                    section[key] = _as_text(update[key], limit, label)
            if "api_url" in update:
                section["api_url"] = _as_url(
                    update["api_url"],
                    "企业微信 API 地址",
                    "https://qyapi.weixin.qq.com",
                )
            if "enabled" in update:
                section["enabled"] = _as_bool(update["enabled"], "企业微信启用状态")
            _validate_wecom(section)
        elif channel == "qq":
            for key, label, limit in (
                ("access_token", "QQ OneBot Access Token", 512),
                ("target", "QQ 目标", 128),
                ("admin", "QQ 管理 QQ", 128),
                ("event_token", "QQ 事件回调 Token", 256),
            ):
                if key in update:
                    section[key] = _as_text(update[key], limit, label)
            for key, label in (
                ("api_url", "QQ OneBot 服务地址"),
                ("target_type", "QQ 消息目标类型"),
            ):
                if key in update:
                    section[key] = _as_text(update[key], 512, label)
            if "enabled" in update:
                section["enabled"] = _as_bool(update["enabled"], "QQ 启用状态")
            if section["enabled"] and not section["event_token"]:
                section["event_token"] = secrets.token_urlsafe(24)
            _validate_qq(section)
        else:
            if "token" in update:
                section["token"] = _as_text(update["token"], 256, "Emby Webhook Token")
            if "enabled" in update:
                section["enabled"] = _as_bool(update["enabled"], "Emby 通知启用状态")
            if "delete_files" in update:
                section["delete_files"] = _as_bool(
                    update["delete_files"], "Emby 删除联动"
                )
            _validate_emby(section)
    return config


def _utf8_clip(text: str, max_bytes: int) -> str:
    raw = str(text or "").encode("utf-8")
    if len(raw) <= max_bytes:
        return str(text or "")
    return raw[:max_bytes].decode("utf-8", errors="ignore") + "…"


def _request_json(
    request: urllib.request.Request,
    *,
    proxy: str = "",
    label: str = "",
    timeout: float = 10,
) -> dict:
    handlers = (
        [urllib.request.ProxyHandler({"http": proxy, "https": proxy})]
        if proxy
        else [urllib.request.ProxyHandler({})]
    )
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(1024 * 1024)
    except urllib.error.HTTPError as exc:
        detail = ""
        try:
            payload = json.loads(exc.read(2048).decode("utf-8"))
            if isinstance(payload, dict):
                detail = str(
                    payload.get("description")
                    or payload.get("errmsg")
                    or payload.get("message")
                    or ""
                )
        except Exception:  # noqa: BLE001
            detail = ""
        suffix = f"：{detail}" if detail else ""
        raise NotificationError(
            f"{label}请求失败（HTTP {exc.code}）{suffix}"
        ) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise NotificationError(f"{label}连接失败，请检查配置或网络") from exc
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NotificationError(f"{label}返回内容格式有误") from exc
    if not isinstance(data, dict):
        raise NotificationError(f"{label}返回内容格式有误")
    return data


def send_telegram(
    config: dict,
    text: str,
    proxy: str = "",
    *,
    chat_id: str | None = None,
) -> None:
    token = str(config.get("token") or "").strip()
    target = str(chat_id if chat_id is not None else config.get("chat_id") or "").strip()
    if not token or not target:
        raise NotificationError("Telegram 配置不完整")
    url = f"https://api.telegram.org/bot{urllib.parse.quote(token, safe=':')}/sendMessage"
    form = urllib.parse.urlencode(
        {
            "chat_id": target,
            "text": _utf8_clip(text, 3900),
            "disable_web_page_preview": "true",
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=form,
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "Strmbank",
        },
        method="POST",
    )
    data = _request_json(request, proxy=proxy, label="Telegram")
    if not data.get("ok"):
        detail = data.get("description") or "发送失败"
        raise NotificationError(f"Telegram 发送失败：{detail}")


def telegram_get_updates(
    token: str, offset: int, proxy: str = "", timeout: int = 0
) -> list[dict]:
    token = str(token or "").strip()
    if not token:
        return []
    query = urllib.parse.urlencode(
        {
            "offset": int(offset),
            "timeout": int(timeout),
            "allowed_updates": json.dumps(["message", "edited_message"]),
        }
    )
    request = urllib.request.Request(
        f"https://api.telegram.org/bot{urllib.parse.quote(token, safe=':')}/getUpdates?{query}",
        headers={"Accept": "application/json", "User-Agent": "Strmbank"},
        method="GET",
    )
    data = _request_json(request, proxy=proxy, label="Telegram")
    if not data.get("ok"):
        detail = data.get("description") or "获取更新失败"
        raise NotificationError(f"Telegram 获取更新失败：{detail}")
    updates = data.get("result") or []
    return updates if isinstance(updates, list) else []


def _wecom_access_token(config: dict, proxy: str = "") -> str:
    base = _as_url(
        config.get("api_url"), "企业微信 API 地址", "https://qyapi.weixin.qq.com"
    )
    query = urllib.parse.urlencode(
        {
            "corpid": str(config.get("corp_id") or "").strip(),
            "corpsecret": str(config.get("secret") or "").strip(),
        }
    )
    request = urllib.request.Request(
        f"{base}/cgi-bin/gettoken?{query}",
        headers={"Accept": "application/json", "User-Agent": "Strmbank"},
        method="GET",
    )
    data = _request_json(request, proxy=proxy, label="企业微信")
    if int(data.get("errcode") or 0) != 0:
        detail = data.get("errmsg") or "获取 access_token 失败"
        raise NotificationError(f"企业微信获取 access_token 失败：{detail}")
    token = str(data.get("access_token") or "")
    if not token:
        raise NotificationError("企业微信未返回 access_token")
    return token


def send_wecom(
    config: dict,
    text: str,
    proxy: str = "",
    *,
    to_user: str | None = None,
) -> None:
    if not config.get("corp_id") or not config.get("secret") or not config.get("agent_id"):
        raise NotificationError("企业微信配置不完整")
    token = _wecom_access_token(config, proxy)
    base = _as_url(
        config.get("api_url"), "企业微信 API 地址", "https://qyapi.weixin.qq.com"
    )
    agent_id = str(config.get("agent_id") or "").strip()
    payload = {
        "touser": to_user or str(config.get("to_user") or "@all"),
        "msgtype": "text",
        "agentid": int(agent_id) if agent_id.isdigit() else agent_id,
        "text": {"content": _utf8_clip(text, 1800)},
    }
    request = urllib.request.Request(
        f"{base}/cgi-bin/message/send?access_token={urllib.parse.quote(token, safe='')}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "User-Agent": "Strmbank",
        },
        method="POST",
    )
    data = _request_json(request, proxy=proxy, label="企业微信")
    if int(data.get("errcode") or 0) != 0:
        detail = data.get("errmsg") or "发送失败"
        raise NotificationError(f"企业微信发送失败：{detail}")


def send_qq_onebot(
    config: dict,
    text: str,
    *,
    target_type: str | None = None,
    target: str | None = None,
) -> None:
    base = _as_url(config.get("api_url"), "QQ OneBot 服务地址")
    target_type = target_type or str(config.get("target_type") or "group")
    target = str(target or config.get("target") or "").strip()
    if target_type not in {"group", "private"} or not target:
        raise NotificationError("QQ OneBot 目标配置有误")
    endpoint = "/send_group_msg" if target_type == "group" else "/send_private_msg"
    body = {"message": _utf8_clip(text, 3900)}
    body["group_id" if target_type == "group" else "user_id"] = (
        int(target) if target.isdigit() else target
    )
    headers = {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "User-Agent": "Strmbank",
    }
    access_token = str(config.get("access_token") or "").strip()
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    request = urllib.request.Request(
        f"{base}{endpoint}",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    data = _request_json(request, label="QQ OneBot")
    if data.get("status") == "failed" or int(data.get("retcode") or 0) != 0:
        detail = data.get("message") or data.get("wording") or "发送失败"
        raise NotificationError(f"QQ OneBot 发送失败：{detail}")


def dispatch_notifications(
    config: dict, title: str, content: str, proxy: str = ""
) -> dict:
    text = _utf8_clip(f"{title}\n{content}".strip(), 3900)
    results: dict[str, dict] = {}
    channels = (
        ("telegram", lambda section, text: send_telegram(section, text, proxy=proxy)),
        ("wecom", lambda section, text: send_wecom(section, text, proxy=proxy)),
        ("qq", send_qq_onebot),
    )
    for channel, sender in channels:
        section = config.get(channel) or {}
        if not section.get("enabled"):
            continue
        try:
            sender(section, text)
        except NotificationError as exc:
            results[channel] = {"ok": False, "message": str(exc)}
        except Exception as exc:  # noqa: BLE001
            results[channel] = {"ok": False, "message": f"{channel} 发送异常"}
        else:
            results[channel] = {"ok": True, "message": "发送成功"}
    return results


def parse_emby_event(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    event = str(payload.get("Event") or payload.get("event") or "").strip().lower()
    if not event:
        return None
    item = payload.get("Item") or payload.get("item") or {}
    if not isinstance(item, dict):
        item = {}
    item_type = str(item.get("Type") or item.get("type") or "")
    item_name = str(item.get("Name") or item.get("name") or "").strip()
    name = str(
        item_name
        or item.get("Path")
        or "未知媒体"
    ).strip()
    if item_type == "Episode":
        series = str(item.get("SeriesName") or item.get("seriesName") or "").strip()
        season = item.get("ParentIndexNumber") or item.get("SeasonNumber")
        episode = item.get("IndexNumber")
        parts = [part for part in (series, f"S{season}" if season else "", f"E{episode}" if episode else "") if part]
        if parts:
            name = f"{' '.join(parts)} · {name}"
    category: str | None = None
    if event in {"test", "webhook.test"}:
        category = "test"
    elif "library.new" in event or event in {"item.added", "media.added"}:
        category = "added"
    elif "playback.start" in event or "playback.unpause" in event:
        category = "play"
    elif "playback.stop" in event or "playback.pause" in event:
        category = "stop"
    elif "library.deleted" in event or event in {"item.deleted", "media.deleted"}:
        category = "deleted"
    if not category:
        return None
    if category == "test":
        return {
            "category": "test",
            "title": "Emby 通知测试",
            "content": "Emby → Strmbank 通知链路正常",
        }
    season_number = None
    if item_type.lower() in {"season", "episode"}:
        raw_season = (
            item.get("IndexNumber")
            if item_type.lower() == "season"
            else item.get("ParentIndexNumber") or item.get("SeasonNumber")
        )
        try:
            if raw_season is not None and str(raw_season).strip().isdigit():
                season_number = int(str(raw_season).strip())
        except (TypeError, ValueError):
            season_number = None
    labels = {
        "added": "Emby 入库",
        "play": "Emby 播放",
        "stop": "Emby 暂停或停止",
        "deleted": "Emby 删除",
    }
    title = f"{labels[category]}：{name}"
    lines: list[str] = []
    year = item.get("ProductionYear") or item.get("year")
    if year:
        lines.append(f"年份：{year}")
    user = payload.get("User") or payload.get("user") or {}
    if isinstance(user, dict) and user.get("Name"):
        lines.append(f"用户：{user.get('Name')}")
    path = str(item.get("Path") or item.get("path") or "").strip()
    if path:
        lines.append(f"路径：{path}")
    if not lines:
        lines.append(f"事件：{event}")
    return {
        "category": category,
        "title": title,
        "content": "\n".join(lines),
        "item_type": item_type,
        "path": path,
        "item_name": item_name,
        "season_number": season_number,
    }


def _wecom_signature(token: str, timestamp: str, nonce: str, encrypted: str) -> str:
    values = "".join(sorted([token, timestamp, nonce, encrypted]))
    return hashlib.sha1(values.encode("utf-8")).hexdigest()


def _wecom_verify_signature(
    config: dict,
    encrypted: str,
    query: dict[str, str],
) -> None:
    token = str(config.get("token") or "")
    signature = query.get("msg_signature") or query.get("signature") or ""
    timestamp = query.get("timestamp") or ""
    nonce = query.get("nonce") or ""
    expected = _wecom_signature(token, timestamp, nonce, encrypted)
    if not signature or not hmac.compare_digest(signature, expected):
        raise NotificationError("企业微信回调签名校验失败")


def _wecom_decrypt(config: dict, encrypted: str) -> str:
    try:
        from Crypto.Cipher import AES
    except Exception as exc:  # noqa: BLE001
        raise NotificationError("企业微信互动需要 pycryptodome 支持") from exc
    key_text = str(config.get("encoding_aes_key") or "")
    if len(key_text) != 43:
        raise NotificationError("企业微信 EncodingAESKey 需为 43 位")
    try:
        key = base64.b64decode(key_text + "=")
        cipher = AES.new(key, AES.MODE_CBC, key[:16])
        plain = cipher.decrypt(base64.b64decode(encrypted))
        pad = plain[-1]
        if pad < 1 or pad > 32:
            raise ValueError
        plain = plain[:-pad]
        message_length = struct.unpack(">I", plain[16:20])[0]
        message = plain[20 : 20 + message_length].decode("utf-8")
        corp_id = plain[20 + message_length :].decode("utf-8")
    except Exception as exc:  # noqa: BLE001
        raise NotificationError("企业微信回调解密失败") from exc
    expected_corp = str(config.get("corp_id") or "")
    if expected_corp and corp_id != expected_corp:
        raise NotificationError("企业微信回调企业 ID 不一致")
    return message


def wecom_verify_callback(config: dict, query: dict[str, str]) -> str:
    encrypted = query.get("echostr") or ""
    if not encrypted:
        raise NotificationError("企业微信回调缺少 echostr")
    _wecom_verify_signature(config, encrypted, query)
    return _wecom_decrypt(config, encrypted)


def wecom_parse_message(
    config: dict, query: dict[str, str], body: bytes
) -> dict:
    try:
        envelope = ET.fromstring(body.decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise NotificationError("企业微信回调内容格式有误") from exc
    encrypted = (envelope.findtext("Encrypt") or "").strip()
    if not encrypted:
        raise NotificationError("企业微信回调缺少加密内容")
    _wecom_verify_signature(config, encrypted, query)
    plain = _wecom_decrypt(config, encrypted)
    try:
        root = ET.fromstring(plain)
    except Exception as exc:  # noqa: BLE001
        raise NotificationError("企业微信回调消息格式有误") from exc
    return {
        "from_user": (root.findtext("FromUserName") or "").strip(),
        "msg_type": (root.findtext("MsgType") or "").lower(),
        "content": (root.findtext("Content") or "").strip(),
        "event": (root.findtext("Event") or "").strip(),
        "msg_id": (root.findtext("MsgId") or "").strip(),
        "create_time": (root.findtext("CreateTime") or "").strip(),
    }


def parse_onebot_message(payload: object) -> dict | None:
    if not isinstance(payload, dict) or payload.get("post_type") != "message":
        return None
    message_type = str(payload.get("message_type") or "")
    if message_type not in {"group", "private"}:
        return None
    text = str(payload.get("raw_message") or "").strip()
    if not text and isinstance(payload.get("message"), list):
        pieces: list[str] = []
        for segment in payload.get("message") or []:
            if isinstance(segment, dict) and segment.get("type") == "text":
                data = segment.get("data") or {}
                if isinstance(data, dict) and data.get("text"):
                    pieces.append(str(data["text"]))
        text = "".join(pieces).strip()
    if not text:
        return None
    user_id = payload.get("user_id")
    group_id = payload.get("group_id")
    return {
        "message_type": message_type,
        "message_id": str(payload.get("message_id") or ""),
        "user_id": str(user_id or ""),
        "group_id": str(group_id or ""),
        "text": text,
    }
