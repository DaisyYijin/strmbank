from __future__ import annotations

import base64
import io
import logging
from datetime import datetime, timezone

from . import prepare_p115client

logger = logging.getLogger("strmbank.p115")

DEFAULT_APP = "android"
PROFILE_VERSION = 2
PROFILE_VIP_KEYS = (
    "vip",
    "is_vip",
    "is_svip",
    "vip_info",
    "vip_data",
    "vip_name",
    "vip_title",
    "vip_expire",
    "expire",
    "forever",
    "vip_forever",
    "is_forever",
    "is_privilege",
    "privilege",
    "mark3",
)

DEFAULT_DEVICES: tuple[tuple[str, str], ...] = (
    ("web", "115生活_网页端"),
    ("ios", "115生活_苹果端"),
    ("115ios", "115_苹果端"),
    ("android", "115生活_安卓端"),
    ("115android", "115_安卓端"),
    ("ipad", "115生活_苹果平板端"),
    ("115ipad", "115_苹果平板端"),
    ("tv", "115生活_安卓电视端"),
    ("apple_tv", "115生活_苹果电视端"),
    ("qandroid", "115管理_安卓端"),
    ("qios", "115管理_苹果端"),
    ("qipad", "115管理_苹果平板端"),
    ("os_windows", "115生活_Windows端"),
    ("os_mac", "115生活_macOS端"),
    ("os_linux", "115生活_Linux端"),
    ("os_harmony", "115生活_鸿蒙电脑端"),
    ("wechatmini", "115生活_微信小程序端"),
    ("alipaymini", "115生活_支付宝小程序"),
    ("harmony", "115_鸿蒙端"),
    ("qharmony", "115管理_鸿蒙端"),
)


class P115AuthError(Exception):
    """A sanitized error from the 115 login or profile APIs."""


def _error_text(exc: Exception | str) -> str:
    message = str(exc).strip().replace("\n", " ") or "未知错误"
    return message[:280]


def available_devices() -> list[dict]:
    devices: list[dict] = []
    try:
        prepare_p115client()
        from p115client.const import AVAILABLE_APPS
    except Exception:  # noqa: BLE001 - fall back to the pinned device list
        AVAILABLE_APPS = None
    if isinstance(AVAILABLE_APPS, dict) and AVAILABLE_APPS:
        for key, label in AVAILABLE_APPS.items():
            key_text = str(key or "").strip()
            if key_text:
                devices.append({"key": key_text, "label": str(label)})
    if not devices:
        devices = [{"key": key, "label": label} for key, label in DEFAULT_DEVICES]
    return devices


def device_label(app: str) -> str:
    key = str(app or "").strip()
    for device in available_devices():
        if device["key"] == key:
            return device["label"]
    return key


def validate_app(value: object) -> str:
    app = str(value or DEFAULT_APP).strip() or DEFAULT_APP
    keys = {device["key"] for device in available_devices()}
    if app not in keys:
        raise P115AuthError("不支持的登录设备")
    return app


def _load_client():
    try:
        prepare_p115client()
        from p115client import P115Client
    except Exception as exc:  # noqa: BLE001
        logger.exception("加载 p115client 失败")
        raise P115AuthError(f"115 客户端加载失败：{_error_text(exc)}") from exc
    return P115Client


def _unwrap_data(resp: object) -> dict:
    if not isinstance(resp, dict):
        return {}
    data = resp.get("data")
    if isinstance(data, dict):
        return data
    if "data" in resp:
        return {}
    return resp


def _response_error(resp: object) -> str:
    if not isinstance(resp, dict):
        return ""
    for key in ("message", "error", "msg", "error_msg", "error_description"):
        value = resp.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    for container_key in ("data", "error_info"):
        container = resp.get(container_key)
        if isinstance(container, dict):
            for key in ("message", "error", "msg", "error_msg"):
                value = container.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
    return ""


def _as_int(value: object) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        try:
            return int(value)
        except (OverflowError, ValueError):
            return 0
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text:
            return 0
        try:
            return int(float(text))
        except ValueError:
            return 0
    return 0


def _truthy(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "是"}
    return False


def _clean_text(value: object, limit: int = 200) -> str:
    if value is None:
        return ""
    text = " ".join(str(value).split())
    return text[:limit]


def _normalize_avatar(value: object) -> str:
    if isinstance(value, dict):
        for key in ("face_l", "face_m", "face_s", "large", "medium", "small", "url", "src"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                value = candidate
                break
            if isinstance(candidate, dict):
                nested = _normalize_avatar(candidate)
                if nested:
                    return nested
        else:
            return ""
    text = _clean_text(value, limit=4096)
    if text.startswith("//"):
        text = "https:" + text
    elif text.startswith("http://"):
        text = "https://" + text[len("http://") :]
    if not text.startswith("https://"):
        return ""
    return text


def _parse_timestamp(value: object) -> int:
    number = _as_int(value)
    if number > 0:
        if number > 10**12:
            number //= 1000
        return number
    if isinstance(value, str) and value.strip():
        text = value.strip()
        for pattern in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
            try:
                return int(datetime.strptime(text, pattern).timestamp())
            except (OSError, OverflowError, ValueError):
                continue
    return 0


def vip_name(level: int, forever: bool, raw_name: str = "") -> str:
    if raw_name:
        return raw_name
    if forever:
        return "长期 SVIP" if level >= 2 else "长期 VIP"
    if level <= 0:
        return "普通用户"
    return "SVIP" if level >= 2 else "VIP"


def vip_expire_text(expire: int, forever: bool) -> str:
    if forever:
        return "永久有效"
    if expire <= 0:
        return ""
    try:
        return datetime.fromtimestamp(expire).strftime("%Y-%m-%d")
    except (OverflowError, OSError, ValueError):
        return ""


def format_bytes(value: int) -> str:
    size = max(0, int(value or 0))
    units = ("B", "KB", "MB", "GB", "TB", "PB")
    amount = float(size)
    index = 0
    while amount >= 1024 and index < len(units) - 1:
        amount /= 1024
        index += 1
    if index == 0:
        return f"{int(amount)} B"
    return f"{amount:.2f} {units[index]}"


def _far_future_expiry(value: object) -> bool:
    if isinstance(value, str):
        text = value.strip()
        if len(text) >= 4 and text[:4].isdigit() and int(text[:4]) >= 9000:
            return True
    return _as_int(value) >= 253402214400


def normalize_user_info(raw: object) -> dict:
    if not isinstance(raw, dict):
        return {}
    result: dict = {}
    uid = raw.get("user_id") or raw.get("uid") or raw.get("id")
    if uid not in (None, ""):
        result["user_id"] = _clean_text(uid, 64)
    name = (
        raw.get("user_name")
        or raw.get("name")
        or raw.get("nickname")
        or raw.get("uname")
        or raw.get("display_name")
    )
    if name:
        result["user_name"] = _clean_text(name, 120)
    avatar = raw.get("face") or raw.get("avatar") or raw.get("avatar_url")
    normalized_avatar = _normalize_avatar(avatar)
    if normalized_avatar:
        result["avatar"] = normalized_avatar

    vip_obj = None
    for key in ("vip_info", "vip_data", "vip"):
        candidate = raw.get(key)
        if isinstance(candidate, dict):
            vip_obj = candidate
            break
    vip_source = vip_obj if isinstance(vip_obj, dict) else raw
    vip_value = vip_source.get("vip") if isinstance(vip_obj, dict) else raw.get("vip")
    raw_vip_name = ""
    if isinstance(vip_value, str) and not vip_value.strip().replace("-", "").isdigit():
        raw_vip_name = _clean_text(vip_value, 60)
        vip_value = 0
    level = _as_int(vip_value)
    if level <= 0:
        level = _as_int(
            vip_source.get("level")
            or vip_source.get("vip_level")
            or vip_source.get("level_mask")
            or raw.get("is_svip")
        )
    if level <= 0 and _truthy(raw.get("is_vip")):
        level = 1
    if level <= 0 and _truthy(vip_source.get("is_vip")) and vip_source is not raw:
        level = 1
    raw_vip_name = raw_vip_name or _clean_text(
        raw.get("vip_name")
        or raw.get("vip_title")
        or raw.get("vip_label")
        or (vip_source.get("name") if vip_source is not raw else ""),
        60,
    )
    forever = _truthy(
        raw.get("forever")
        or raw.get("vip_forever")
        or raw.get("is_forever")
        or (vip_source.get("forever") if vip_source is not raw else False)
    )
    expire_value = (
        raw.get("expire")
        or raw.get("vip_expire")
        or raw.get("vip_expire_time")
        or (vip_source.get("expire") if vip_source is not raw else 0)
    )
    expire = _parse_timestamp(expire_value)
    if raw_vip_name in {"普通用户", "普通会员"} and (level > 0 or forever):
        raw_vip_name = ""
    if not forever and level > 0 and _far_future_expiry(expire_value):
        forever = True
    result["vip_level"] = max(0, level)
    result["vip_name"] = vip_name(max(0, level), forever, raw_vip_name)
    result["vip_expire"] = expire
    result["vip_forever"] = forever
    result["is_vip"] = bool(max(0, level) > 0 or forever)
    return result


def _extract_size(value: object) -> int:
    if isinstance(value, dict):
        return _as_int(
            value.get("size")
            or value.get("bytes")
            or value.get("value")
            or value.get("total")
        )
    return _as_int(value)


def normalize_space(raw: object) -> dict:
    if not isinstance(raw, dict):
        return {}
    candidates: list[dict] = []
    for key in ("space_info", "rt_space_info", "space"):
        candidate = raw.get(key)
        if isinstance(candidate, dict):
            candidates.append(candidate)
    candidates.append(raw)
    total = used = remaining = 0
    for candidate in candidates:
        total = _extract_size(
            candidate.get("all_total") or candidate.get("total_size") or candidate.get("total")
        )
        used = _extract_size(
            candidate.get("all_use") or candidate.get("used_size") or candidate.get("used")
        )
        remaining = _extract_size(
            candidate.get("all_remain")
            or candidate.get("remain_size")
            or candidate.get("remaining")
        )
        if total or used or remaining:
            break
    if total and not used and remaining:
        used = max(0, total - remaining)
    if total and not remaining and used:
        remaining = max(0, total - used)
    if used and remaining and not total:
        total = used + remaining
    if not (total or used or remaining):
        return {}
    return {
        "total_size": max(0, total),
        "used_size": max(0, used),
        "remaining_size": max(0, remaining),
    }


def _uid_from_cookies(cookies: str) -> str:
    for piece in str(cookies or "").split(";"):
        if "=" not in piece:
            continue
        key, value = piece.split("=", 1)
        if key.strip().upper() == "UID":
            return value.strip().split("_", 1)[0][:64]
    return ""


def _merge_profile(base: dict, extra: dict) -> dict:
    merged = dict(base or {})
    for key, value in (extra or {}).items():
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        merged[key] = value
    return merged


def finalize_profile(profile: dict) -> dict:
    result = dict(profile or {})
    level = max(0, _as_int(result.get("vip_level")))
    forever = _truthy(result.get("vip_forever"))
    raw_name = _clean_text(result.get("vip_name"), 60)
    result["vip_level"] = level
    result["vip_forever"] = forever
    result["vip_expire"] = max(0, _as_int(result.get("vip_expire")))
    result["vip_name"] = vip_name(level, forever, raw_name if raw_name and raw_name not in {"VIP", "SVIP", "普通用户"} and not raw_name.startswith("长期 ") else "")
    result["is_vip"] = bool(level > 0 or forever)
    result["user_id"] = _clean_text(result.get("user_id"), 64)
    result["user_name"] = _clean_text(result.get("user_name"), 120)
    result["avatar"] = _normalize_avatar(result.get("avatar"))
    result["total_size"] = max(0, _as_int(result.get("total_size")))
    result["used_size"] = max(0, _as_int(result.get("used_size")))
    result["remaining_size"] = max(0, _as_int(result.get("remaining_size")))
    if result["total_size"] and not result["remaining_size"] and result["used_size"]:
        result["remaining_size"] = max(0, result["total_size"] - result["used_size"])
    return result


def _qr_data_url(content: str) -> str:
    try:
        import qrcode
        from qrcode.image.svg import SvgPathImage

        code = qrcode.QRCode(
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=10,
            border=2,
        )
        code.add_data(content)
        code.make(fit=True)
        image = code.make_image(image_factory=SvgPathImage)
        buffer = io.BytesIO()
        image.save(buffer)
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        return "data:image/svg+xml;base64," + encoded
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"生成登录二维码失败：{_error_text(exc)}") from exc


def create_qr_login(app: str) -> dict:
    app = validate_app(app)
    P115Client = _load_client()
    try:
        resp = P115Client.login_qrcode_token()
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"获取 115 登录二维码失败：{_error_text(exc)}") from exc
    data = _unwrap_data(resp)
    uid = _clean_text(data.get("uid"), 128)
    sign = _clean_text(data.get("sign"), 256)
    time_value = _as_int(data.get("time"))
    if not uid or not sign:
        message = _response_error(resp) or "115 未返回登录二维码信息"
        raise P115AuthError(message)
    content = _clean_text(data.get("qrcode"), 512) or f"https://115.com/scan/dg-{uid}"
    return {
        "app": app,
        "uid": uid,
        "sign": sign,
        "time": time_value,
        "qrcode": content,
        "image": _qr_data_url(content),
        "expires_in": 300,
    }


def poll_qr_login(uid: str, time_value: int, sign: str) -> dict:
    P115Client = _load_client()
    try:
        resp = P115Client.login_qrcode_scan_status(
            {"uid": uid, "time": time_value, "sign": sign}
        )
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"查询扫码状态失败：{_error_text(exc)}") from exc
    data = _unwrap_data(resp)
    status_value = _as_int(data.get("status"))
    if status_value == 0:
        return {"status": "waiting", "message": "请使用 115 App 扫描二维码"}
    if status_value == 1:
        return {"status": "scanned", "message": "已扫码，请在手机上确认登录"}
    if status_value == 2:
        return {"status": "confirmed", "message": "已确认登录"}
    if status_value == -1:
        return {"status": "expired", "message": "二维码已过期，请重新生成"}
    if status_value == -2:
        return {"status": "canceled", "message": "已取消登录"}
    message = _response_error(resp) or "二维码状态异常，请重新生成"
    raise P115AuthError(message)


def _normalize_cookie(value: object) -> str:
    if isinstance(value, str):
        text = " ".join(value.strip().lstrip(";").split())
        return text
    if isinstance(value, dict):
        lowered = {
            str(key).strip().lower(): str(item).strip()
            for key, item in value.items()
            if item is not None and str(item).strip()
        }
        parts = []
        for key in ("UID", "CID", "SEID", "KID"):
            item = lowered.get(key.lower())
            if item:
                parts.append(f"{key}={item}")
        if not any(part.startswith("UID=") for part in parts):
            return ""
        if not any(part.startswith("CID=") for part in parts) or not any(
            part.startswith("SEID=") for part in parts
        ):
            return ""
        return "; ".join(parts)
    return ""


def exchange_qr_login(uid: str, app: str) -> dict:
    P115Client = _load_client()
    try:
        resp = P115Client.login_qrcode_scan_result(uid, app=app)
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"115 登录确认失败：{_error_text(exc)}") from exc
    data = _unwrap_data(resp)
    cookies = _normalize_cookie(data.get("cookie"))
    if not cookies:
        message = _response_error(resp) or "115 登录成功但未返回 Cookies"
        raise P115AuthError(message)
    basic = normalize_user_info(data)
    return {"cookies": cookies, "profile": finalize_profile(basic)}


def check_login(cookies: str) -> bool:
    cookies = " ".join(str(cookies or "").strip().split())
    if not cookies:
        return False
    P115Client = _load_client()
    try:
        client = P115Client(cookies)
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"115 客户端初始化失败：{_error_text(exc)}") from exc
    method = getattr(client, "login_status", None)
    if not callable(method):
        return True
    try:
        return bool(method())
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"检查 115 登录状态失败：{_error_text(exc)}") from exc


def _new_client(cookies: str):
    session_cookies = " ".join(str(cookies or "").strip().split())
    if not session_cookies:
        raise P115AuthError("请先登录 115 账号")
    P115Client = _load_client()
    try:
        return P115Client(session_cookies)
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"115 客户端初始化失败：{_error_text(exc)}") from exc


def _iso_from_timestamp(value: object) -> str:
    seconds = _as_int(value)
    if seconds <= 0:
        return ""
    try:
        return (
            datetime.fromtimestamp(seconds, tz=timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z")
        )
    except (OverflowError, OSError, ValueError):
        return ""


def list_login_devices(cookies: str, current_app: str = "") -> list[dict]:
    client = _new_client(cookies)
    try:
        resp = client.login_devices()
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"获取已登录设备失败：{_error_text(exc)}") from exc
    data = _unwrap_data(resp)
    raw_list = data.get("list")
    if not isinstance(raw_list, list):
        raise P115AuthError(_response_error(resp) or "115 未返回已登录设备列表")
    labels: dict[str, str] = {}
    app_to_ssoent: dict[str, str] = {}
    try:
        prepare_p115client()
        from p115client.const import APP_TO_SSOENT, AVAILABLE_APPS, SSOENT_TO_APP

        labels = {
            code: str(AVAILABLE_APPS.get(app, ""))
            for code, app in SSOENT_TO_APP.items()
        }
        app_to_ssoent = {str(app): code for code, app in SSOENT_TO_APP.items()}
        app_to_ssoent.update(APP_TO_SSOENT)
    except Exception:  # noqa: BLE001
        labels = {}
    current_ssoent = app_to_ssoent.get(str(current_app or ""), "")
    devices: list[dict] = []
    for item in raw_list:
        if not isinstance(item, dict):
            continue
        ssoent = _clean_text(item.get("ssoent"), 32)
        if not ssoent:
            continue
        fallback = (
            _clean_text(item.get("desc"), 80)
            or _clean_text(item.get("name"), 80)
            or ssoent
        )
        utime = _as_int(item.get("utime"))
        is_current = _truthy(item.get("is_current")) or (
            bool(current_ssoent) and ssoent == current_ssoent
        )
        devices.append(
            {
                "ssoent": ssoent,
                "device_type": labels.get(ssoent) or fallback,
                "name": _clean_text(item.get("name"), 120),
                "ip": _clean_text(item.get("ip"), 80),
                "city": _clean_text(item.get("city"), 80),
                "utime": utime,
                "login_at": _iso_from_timestamp(utime),
                "is_current": is_current,
                "is_unusual": _truthy(item.get("is_unusual")),
            }
        )
    devices.sort(key=lambda device: (not device["is_current"], -device["utime"]))
    return devices


def logout_login_device(cookies: str, ssoent: str) -> None:
    code = _clean_text(ssoent, 32)
    if not code:
        raise P115AuthError("请选择要退出的设备")
    client = _new_client(cookies)
    try:
        resp = client.logout_by_ssoent({"ssoent": code}, app="web")
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"退出 115 设备失败：{_error_text(exc)}") from exc
    if isinstance(resp, dict) and "state" in resp and not _truthy(resp.get("state")):
        raise P115AuthError(_response_error(resp) or "退出 115 设备失败")


def fetch_profile(cookies: str, fallback: dict | None = None) -> dict:
    cookies = " ".join(str(cookies or "").strip().split())
    if not cookies:
        raise P115AuthError("缺少 115 登录凭据")
    P115Client = _load_client()
    try:
        client = P115Client(cookies)
    except Exception as exc:  # noqa: BLE001
        raise P115AuthError(f"115 客户端初始化失败：{_error_text(exc)}") from exc
    profile = finalize_profile(dict(fallback or {}))
    last_user_error = ""
    membership_seen = False
    for method_name in ("user_info3", "user_my_info", "user_info_open", "user_info"):
        method = getattr(client, method_name, None)
        if not callable(method):
            continue
        try:
            resp = method()
        except Exception as exc:  # noqa: BLE001
            last_user_error = _error_text(exc)
            continue
        raw = _unwrap_data(resp)
        if not raw:
            last_user_error = _response_error(resp) or last_user_error
            continue
        if any(key in raw for key in PROFILE_VIP_KEYS):
            membership_seen = True
        profile = _merge_profile(profile, normalize_user_info(raw))
        if profile.get("user_id") and profile.get("user_name") and membership_seen:
            break
    if last_user_error:
        logger.warning("读取 115 用户资料时出现问题：%s", last_user_error)

    space_error = ""
    for method_name, arguments in (("fs_index_info", (0,)), ("user_space_info", ())):
        method = getattr(client, method_name, None)
        if not callable(method):
            continue
        try:
            resp = method(*arguments)
        except Exception as exc:  # noqa: BLE001
            space_error = _error_text(exc)
            continue
        space = normalize_space(_unwrap_data(resp))
        if space:
            profile = _merge_profile(profile, space)
            break
    if space_error:
        logger.warning("读取 115 存储空间时出现问题：%s", space_error)

    if not profile.get("user_id"):
        profile["user_id"] = _uid_from_cookies(cookies)
    return finalize_profile(profile)
