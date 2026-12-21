"""Resource source search helpers used by subscription detail checks.

Each adapter returns a normalized list of resource entries.  Network failures
are reported per source so one slow source never blocks the others.
"""

from __future__ import annotations

import base64
import html
import http.cookiejar
import http.cookies
import json
import re
import gzip
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from typing import Any

USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
MAGNET_RE = re.compile(r"magnet:\?xt=urn:btih:[^\"'<>\s]+", re.I)
SHARE_RE = re.compile(r"https?://(?:115\.com|115cdn\.com|anxia\.com)/s/[A-Za-z0-9_-]+(?:\?[^\"'<>\s<>]*)?", re.I)


def _get(
    url: str,
    *,
    headers: dict | None = None,
    opener=None,
    data: bytes | None = None,
    timeout: int = 15,
    proxy: str = "",
) -> tuple[int, bytes]:
    # Keep the request header shape minimal. Guanying binds its anti-bot
    # clearance to the exact header shape; adding Accept there breaks it.
    req_headers = {"User-Agent": USER_AGENT, "Accept-Encoding": "gzip"}
    if headers:
        req_headers.update(headers)
    request = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    if opener is None and proxy:
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": proxy, "https": proxy})
        )
    open_fn = opener.open if opener is not None else urllib.request.urlopen
    try:
        with open_fn(request, timeout=timeout) as response:
            payload = response.read()
            encoding = ""
            try:
                encoding = str(response.headers.get("Content-Encoding") or "").lower()
            except Exception:  # noqa: BLE001
                pass
            if "gzip" in encoding or payload[:2] == b"\x1f\x8b":
                payload = gzip.decompress(payload)
            return int(getattr(response, "status", 200) or 200), payload
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read() if hasattr(exc, "read") else b""


def _resource_type(url: str) -> str:
    low = url.lower()
    if low.startswith("magnet:"):
        return "magnet"
    for key, label in (
        ("115.com", "115"), ("115cdn.com", "115"), ("115vod.com", "115"), ("anxia.com", "115"),
        ("pan.baidu.com", "baidu"), ("aliyundrive.com", "aliyun"), ("alipan.com", "aliyun"),
        ("quark.cn", "quark"), ("uc.cn", "uc"), ("xunlei.com", "xunlei"),
    ):
        if key in low:
            return label
    return "link"


def _normalize_item(title: str, url: str, source: str, extra: dict | None = None) -> dict:
    item = {
        "title": title.strip() or url,
        "url": url.strip(),
        "type": _resource_type(url),
        "source": source,
        "password": "",
        "size": "",
        "date": "",
    }
    if extra:
        for key in ("password", "size", "date"):
            if extra.get(key):
                item[key] = str(extra[key]).replace("\r", " ").replace("\n", " ").strip()[:200]
    return item


GUANYING_ALLOWED_TYPES = frozenset({"115", "aliyun"})


def _guanying_filter_items(items: list[dict]) -> list[dict]:
    return [
        item
        for item in items
        if str(item.get("type") or "").lower() in GUANYING_ALLOWED_TYPES
    ]


def _normalize_base(value: str, default: str = "") -> str:
    url = str(value or default or "").strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, flags=re.I):
        url = "https://" + url
    try:
        parsed = urllib.parse.urlsplit(url)
        hostname = (parsed.hostname or "").encode("idna").decode("ascii")
        if not hostname:
            return ""
        # The Guanying site redirects the apex domain to www. A POST to the
        # apex host would be converted to GET while following the redirect,
        # dropping the captcha/POW form body. Normalize to the canonical host
        # before any request is sent.
        if hostname == "xn--wcv59z.com":
            hostname = "www.xn--wcv59z.com"
        netloc = hostname + (f":{parsed.port}" if parsed.port else "")
        path = urllib.parse.quote(parsed.path or "/", safe="/%:@")
        return urllib.parse.urlunsplit((parsed.scheme.lower(), netloc, path, "", "")).rstrip("/")
    except Exception:  # noqa: BLE001
        return ""


def search_pansou(base_url: str, query: str) -> dict:
    base = _normalize_base(base_url, "https://pansou.app")
    if not base:
        return {"status": "error", "message": "盘搜实例地址格式有误", "items": []}
    url = f"{base}/api/search?kw={urllib.parse.quote(query)}&res=merged_by_type"
    last_message = ""
    payload = None
    for attempt in range(2):
        if attempt == 1:
            time.sleep(1.5)
        try:
            status, raw = _get(url, headers={"Accept": "application/json"}, timeout=30 - 15 * attempt)
            if status != 200:
                last_message = f"盘搜返回 HTTP {status}"
                continue
            payload = json.loads(raw[: 32 * 1024 * 1024].decode("utf-8", errors="replace"))
            last_message = ""
            break
        except Exception as exc:  # noqa: BLE001
            last_message = f"盘搜搜索失败：{exc}"
    if last_message or not isinstance(payload, dict):
        return {"status": "error", "message": last_message or "盘搜响应异常", "items": []}
    if payload.get("code") not in (0, 200, None) and payload.get("data") is None:
        return {"status": "error", "message": str(payload.get("message") or "盘搜响应异常"), "items": []}
    data = payload.get("data") if isinstance(payload.get("data"), dict) else {}
    merged = data.get("merged_by_type") if isinstance(data.get("merged_by_type"), dict) else {}
    blocked_types = {"123", "123pan", "pan123", "123云盘", "123网盘", "quark", "夸克", "ali", "aliyun", "aliyundrive", "alipan", "阿里"}
    blocked_hosts = ("quark.cn", "alipan.com", "aliyundrive.com", "123pan.com", "123pan.cn", "123684.com", "123684.cn", "123865.com", "123865.cn", "123912.com", "123912.cn")
    items = []
    seen: set[str] = set()
    for cloud_type, entries in merged.items():
        if str(cloud_type or "").strip().lower() in blocked_types or not isinstance(entries, list):
            continue
        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("url"):
                continue
            link = str(entry["url"]).strip()
            if not link or link in seen:
                continue
            host = (urllib.parse.urlsplit(link).hostname or "").lower()
            if any(host == item or host.endswith("." + item) for item in blocked_hosts):
                continue
            seen.add(link)
            item = _normalize_item(str(entry.get("note") or cloud_type), link, "盘搜", {
                "password": entry.get("password") or "",
                "date": entry.get("datetime") or "",
            })
            item["type"] = str(cloud_type or item["type"])
            low = link.lower()
            item["action"] = "offline" if low.startswith(("magnet:", "ed2k:")) else ("transfer" if item["type"] == "115" else "open")
            items.append(item)
    rank = {"115": 1, "baidu": 2, "uc": 3, "xunlei": 4}
    items.sort(key=lambda item: str(item.get("date") or ""), reverse=True)
    items.sort(key=lambda item: rank.get(str(item.get("type") or ""), 9))
    if not items:
        return {"status": "empty", "message": "盘搜没有找到匹配资源", "items": []}
    return {"status": "ok", "message": f"找到 {len(items)} 条盘搜资源", "items": items}


def _tg_cloud_links(text: str) -> list[str]:
    links = [html.unescape(value) for value in MAGNET_RE.findall(text)]
    links.extend(html.unescape(value) for value in SHARE_RE.findall(text))
    return list(dict.fromkeys(links))


def search_tg(channels: str, query: str, proxy: str = "") -> dict:
    names = [line.strip().lstrip("@") for line in str(channels or "").splitlines() if line.strip()]
    if not names:
        return {"status": "error", "message": "尚未配置 TG 频道", "items": []}
    items: list[dict] = []
    errors: list[str] = []
    for channel in names[:20]:
        try:
            url = f"https://t.me/s/{urllib.parse.quote(channel)}?q={urllib.parse.quote(query)}"
            try:
                status, raw = _get(url, timeout=15, proxy=proxy)
            except Exception:  # noqa: BLE001 - transient TLS/connection resets are common
                time.sleep(0.6)
                status, raw = _get(url, timeout=15, proxy=proxy)
            if status != 200:
                errors.append(f"@{channel} HTTP {status}")
                continue
            page = raw.decode("utf-8", errors="replace")
            segments = page.split("tgme_widget_message_wrap")[1:]
            for seg in segments:
                links = _tg_cloud_links(seg)
                if not links:
                    continue
                text = html.unescape(re.sub(r"<[^>]+>", " ", seg))
                text = re.sub(r"\s+", " ", text).strip()
                title = text[:180] if text else f"@{channel} 资源"
                password = ""
                pass_match = re.search(r"(?:提取码|密码|password)[:：\s]*([0-9A-Za-z]{3,12})", text, re.I)
                if pass_match:
                    password = pass_match.group(1)
                date_match = re.search(r'class="tgme_widget_message_date"[^>]*>.*?datetime="([^"]+)"', seg, re.S)
                for link in links:
                    item = _normalize_item(title, link, "TG 频道", {"password": password, "date": date_match.group(1) if date_match else ""})
                    item["channel"] = f"@{channel}"
                    items.append(item)
        except Exception as exc:  # noqa: BLE001
            errors.append(f"@{channel} {exc}")
    deduped = []
    seen = set()
    for item in items:
        if item["url"] in seen:
            continue
        seen.add(item["url"])
        deduped.append(item)
    if deduped:
        return {"status": "ok", "message": f"找到 {len(deduped)} 条 TG 频道资源", "items": deduped[:40]}
    if errors:
        hint = "" if proxy else "（当前直连 Telegram 网页；如网络阻断，请先在核心设置配置项目代理）"
        return {"status": "error", "message": "TG 频道搜索失败：" + "；".join(errors[:2]) + hint, "items": []}
    return {"status": "empty", "message": "TG 频道没有找到匹配资源", "items": []}


class _GuanyingJar(http.cookiejar.CookieJar):
    """Permissive single-site cookie jar matching the reference project's gyJar.

    The site sometimes clears/sets verification cookies with a narrow path or
    without a domain attribute. A strict browser-style jar drops them; the
    reference sends every stored name/value back to the same site.
    """

    def __init__(self):
        super().__init__()
        self._values: dict[str, str] = {}

    def extract_cookies(self, response, request):
        try:
            headers = response.headers.get_all("Set-Cookie") or []
        except Exception:  # noqa: BLE001
            headers = []
        for header in headers:
            try:
                cookie = http.cookies.SimpleCookie()
                cookie.load(header)
                for name, morsel in cookie.items():
                    if morsel.value or morsel.value == "":
                        self._values[name] = morsel.value
            except Exception:  # noqa: BLE001
                continue

    def add_cookie_header(self, request):
        if self._values:
            request.add_unredirected_header(
                "Cookie", "; ".join(f"{name}={value}" for name, value in self._values.items())
            )

    def clear(self, *args, **kwargs):
        self._values.clear()
        super().clear(*args, **kwargs)


def _guanying_opener(base: str) -> urllib.request.OpenerDirector:
    jar = _GuanyingJar()
    return urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))


def _guanying_pow(opener: urllib.request.OpenerDirector, base: str) -> tuple[bool, str]:
    """Solve the site's RSW proof-of-work challenge and store its cookie."""
    last_message = "观影浏览器验证提交被站点拒绝，请稍后重试"
    page_challenge_id = ""
    try:
        _, page_raw = _get(base + "/", opener=opener, timeout=15)
        page_text = page_raw.decode("utf-8", errors="replace")
        found = re.search(r'powChallengeId\s*=\s*["\']([^"\']+)["\']', page_text)
        if found:
            page_challenge_id = found.group(1)
    except Exception:  # noqa: BLE001
        pass
    for _ in range(2):
        try:
            challenge_headers = {"X-Pow-Id": page_challenge_id} if page_challenge_id else None
            status, raw = _get(
                base + "/res/pow", opener=opener, headers=challenge_headers, timeout=15
            )
            if status != 200:
                last_message = f"获取观影浏览器验证挑战失败（HTTP {status}）"
                continue
            challenge = json.loads(raw.decode("utf-8", errors="replace"))
            challenge_id = str(challenge.get("challenge_id") or page_challenge_id or "")
            modulus = int(str(challenge.get("N") or ""), 16)
            value = int(str(challenge.get("x") or ""), 16)
            rounds = int(challenge.get("t") or 0)
            if not modulus or not value or rounds <= 0 or rounds > 10000000:
                last_message = "观影浏览器验证挑战格式异常"
                continue
            solution_deadline = time.monotonic() + 6
            for _ in range(rounds):
                if time.monotonic() > solution_deadline:
                    raise TimeoutError("观影浏览器验证计算超时")
                value = (value * value) % modulus
            form_fields = {"y": format(value, "x")}
            if challenge_id:
                form_fields["id"] = challenge_id
            form = urllib.parse.urlencode(form_fields).encode()
            status2, raw2 = _get(
                base + "/res/pow",
                data=form,
                opener=opener,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=15,
            )
            text2 = raw2.decode("utf-8", errors="replace")
            try:
                payload = json.loads(text2)
            except json.JSONDecodeError:
                payload = {}
            if status2 == 200 and isinstance(payload, dict) and payload.get("success"):
                return True, ""
            last_message = f"观影浏览器验证提交被站点拒绝（HTTP {status2}）：{text2[:120]}"
        except Exception as exc:  # noqa: BLE001
            last_message = f"观影浏览器验证处理失败：{exc}"
    return False, last_message


def _guanying_login(
    base: str,
    username: str,
    password: str,
    opener: urllib.request.OpenerDirector | None = None,
    code: str = "",
    allow_pow: bool = True,
) -> tuple[bool, str, urllib.request.OpenerDirector | None]:
    base = _normalize_base(base)
    if not base:
        return False, "请填写观影站点地址", None
    if not username or not password:
        return False, "请填写观影账号和密码", None
    if opener is None:
        opener = _guanying_opener(base)
    form = urllib.parse.urlencode({
        "code": code, "siteid": "1", "dosubmit": "1", "username": username,
        "password": password, "cookietime": "10506240",
    }).encode()
    try:
        for attempt in range(2):
            status, raw = _get(
                base + "/user/login", data=form, opener=opener,
                headers={"X-Requested-With": "XMLHttpRequest", "Content-Type": "application/x-www-form-urlencoded"},
            )
            body = raw.decode("utf-8", errors="replace")
            try:
                payload = json.loads(body)
            except json.JSONDecodeError:
                payload = None
            if isinstance(payload, dict):
                code = payload.get("code")
                if str(code) in {"0", "200"}:
                    return True, "观影账号登录通过", opener
                message = str(payload.get("msg") or "账号登录失败")
                needs_pow = any(
                    marker in message or marker in body
                    for marker in ("浏览器验证", "powSolve", "pow.core", "验证已过期")
                )
                if needs_pow and allow_pow and attempt == 0:
                    solved, pow_message = _guanying_pow(opener, base)
                    if solved:
                        continue
                    return False, f"观影登录失败：{message}；{pow_message}", opener
                if payload.get("captcha") or "验证码" in message:
                    return False, "观影登录需要验证码：" + message, opener
                return False, f"观影登录失败：{message}", opener
            if allow_pow and any(marker in body for marker in ("powSolve", "pow.core", "浏览器验证已过期")) and attempt == 0:
                solved, pow_message = _guanying_pow(opener, base)
                if solved:
                    continue
                return False, f"观影登录失败：{pow_message}", opener
            if any(marker in body for marker in ("nologin-e02c", "请登录后继续", "未登录，访问受限")):
                return False, "观影账号登录未通过", opener
            if status >= 400:
                return False, f"观影登录返回 HTTP {status}", opener
            return True, "观影账号登录通过", opener
        return False, "观影登录失败：浏览器验证后仍未通过", opener
    except Exception as exc:  # noqa: BLE001
        return False, f"观影登录失败：{exc}", None


def _guanying_search(base: str, username: str, password: str, query: str) -> dict:
    base = _normalize_base(base)
    if not base:
        return {"status": "error", "message": "观影站点地址格式有误", "items": []}
    ok, message, opener = _guanying_login(base, username, password)
    if not ok or opener is None:
        return {"status": "error", "message": message, "items": []}
    try:
        url = base + "/search?q=" + urllib.parse.quote(query) + "&type=4"
        status, raw = _get(url, opener=opener, timeout=20)
        body = raw.decode("utf-8", errors="replace")
        if any(marker in body for marker in ("powSolve", "pow.core", "浏览器验证已过期")):
            solved, pow_message = _guanying_pow(opener, base)
            if not solved:
                return {"status": "error", "message": pow_message, "items": []}
            status, raw = _get(url, opener=opener, timeout=20)
            body = raw.decode("utf-8", errors="replace")
        if status != 200:
            return {"status": "error", "message": f"观影搜索返回 HTTP {status}", "items": []}
        match = re.search(r"_obj\.search\s*=\s*(\{.*?\})\s*;", body, re.S)
        if not match:
            return {"status": "empty", "message": "观影未返回搜索结果", "items": []}
        obj = json.loads(match.group(1))
        rows = obj.get("l") if isinstance(obj, dict) else None
        if not isinstance(rows, dict):
            return {"status": "empty", "message": "观影搜索响应中没有资源", "items": []}
        titles = rows.get("title") or []
        ids = rows.get("i") or []
        dirs = rows.get("d") or []
        sizes = rows.get("size") or []
        items = []
        for index, title in enumerate(titles[:15]):
            if index >= len(ids):
                break
            item_id = str(ids[index])
            kind = str(dirs[index]) if index < len(dirs) and dirs[index] else "bt"
            detail_url = f"{base.rstrip('/')}/{'bt' if kind == 'bt' else kind}/{item_id}"
            # Torrent results generally expose a magnet on the detail page.
            magnet = ""
            try:
                _, detail_raw = _get(detail_url, opener=opener, timeout=10)
                found = MAGNET_RE.search(detail_raw.decode("utf-8", errors="replace"))
                magnet = found.group(0) if found else ""
            except Exception:  # noqa: BLE001
                pass
            link = magnet or detail_url
            items.append(_normalize_item(str(title), link, "观影", {"size": sizes[index] if index < len(sizes) else ""}))
        items = _guanying_filter_items(items)
        if not items:
            return {"status": "empty", "message": "观影没有找到匹配资源", "items": []}
        return {"status": "ok", "message": f"找到 {len(items)} 条观影资源", "items": items}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": f"观影搜索失败：{exc}", "items": []}


def _guanying_image_dimensions(data: bytes) -> tuple[int, int]:
    """Read raster dimensions without pulling in an image dependency."""
    try:
        if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
            return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        if data[:6] in {b"GIF87a", b"GIF89a"} and len(data) >= 10:
            return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
        if data.startswith(b"\xff\xd8"):
            index = 2
            while index + 4 <= len(data):
                if data[index] != 0xFF:
                    index += 1
                    continue
                marker = data[index + 1]
                index += 2
                if marker in {0xD8, 0xD9}:
                    continue
                if marker == 0xDA or index + 2 > len(data):
                    break
                length = int.from_bytes(data[index:index + 2], "big")
                if length < 2 or index + length > len(data):
                    break
                if marker in {0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF} and length >= 7:
                    height = int.from_bytes(data[index + 3:index + 5], "big")
                    width = int.from_bytes(data[index + 5:index + 7], "big")
                    if width > 0 and height > 0:
                        return width, height
                index += length
        if data[:4] == b"RIFF" and data[8:12] == b"WEBP" and len(data) >= 30:
            chunk = data[12:16]
            if chunk == b"VP8X":
                width = int.from_bytes(data[24:27], "little") + 1
                height = int.from_bytes(data[27:30], "little") + 1
                if width > 0 and height > 0:
                    return width, height
            if chunk == b"VP8 " and len(data) >= 30:
                width = int.from_bytes(data[26:28], "little") & 0x3FFF
                height = int.from_bytes(data[28:30], "little") & 0x3FFF
                if width > 0 and height > 0:
                    return width, height
    except (IndexError, ValueError):
        pass
    return 0, 0


def _guanying_captcha_fetch(
    opener: urllib.request.OpenerDirector, base: str
) -> tuple[bool, dict | str]:
    """Fetch the image click captcha using the same cookie session as login."""
    headers = {
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    try:
        for attempt in range(2):
            status, raw = _get(
                base + "/res/captcha/2",
                data=b"webp=",
                opener=opener,
                headers=headers,
                timeout=15,
            )
            body = raw.decode("utf-8", errors="replace")
            try:
                probed = json.loads(body)
            except json.JSONDecodeError:
                probed = {}
            is_challenge = (
                any(marker in body for marker in ("powSolve", "pow.core", "浏览器验证已过期"))
                or (isinstance(probed, dict) and probed.get("N") and probed.get("x") and probed.get("t"))
            )
            if is_challenge and attempt == 0:
                solved, pow_message = _guanying_pow(opener, base)
                if not solved:
                    return False, pow_message
                continue
            payload = probed
            if not isinstance(payload, dict) or not payload.get("img"):
                return False, f"取观影验证码失败（HTTP {status}）：{body[:120]}"
            text_images = payload.get("text_img")
            if not isinstance(text_images, list):
                text_images = []
            text = str(payload.get("text") or "")
            if not text and not text_images:
                return False, f"取观影验证码失败（HTTP {status}）：验证码缺少文字提示"
            image_type = str(payload.get("type") or "jpeg")
            try:
                image_bytes = base64.b64decode(str(payload["img"]))
            except Exception:  # noqa: BLE001
                image_bytes = b""
            width, height = _guanying_image_dimensions(image_bytes)
            return True, {
                "image": f"data:image/{image_type};base64,{payload['img']}",
                "text": text,
                "text_images": [
                    str(item) if str(item).startswith("data:image/") else f"data:image/png;base64,{item}"
                    for item in text_images
                    if str(item).strip()
                ],
                "count": len(text) or len(text_images),
                "width": width or 350,
                "height": height or 200,
            }
        return False, "观影验证码获取失败"
    except Exception as exc:  # noqa: BLE001
        return False, f"取观影验证码失败：{exc}"


def _guanying_captcha_response_ok(payload: object, body: str = "") -> bool:
    """Accept the response variants used by Guanying/clicaptcha."""
    if isinstance(payload, bool):
        return payload
    if isinstance(payload, (int, float)):
        return int(payload) == 1
    if isinstance(payload, dict):
        for key in ("success", "state", "status", "ok"):
            if key in payload:
                value = payload.get(key)
                if value is True:
                    return True
                if str(value).strip().lower() in {"1", "true", "ok", "success", "200"}:
                    return True
                if value is False or str(value).strip().lower() in {"0", "false", "fail", "error"}:
                    return False
        # The site's captcha JS treats only code 200 as success. In
        # particular, a wrong click returns {"code":0}, which must not be
        # mistaken for success (login uses 0/200 differently).
        if str(payload.get("code")) in {"1", "200"}:
            return True
        nested = payload.get("data")
        if isinstance(nested, dict):
            return _guanying_captcha_response_ok(nested, "")
        return False
    return str(body or "").strip().lower() in {"1", "true", "ok", "success"}


def _guanying_captcha_check(
    opener: urllib.request.OpenerDirector, base: str, info: str
) -> tuple[bool, str]:
    headers = {
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded",
    }
    form = urllib.parse.urlencode({"do": "check", "info": info}).encode()
    try:
        _, raw = _get(
            base + "/res/captcha/2",
            data=form,
            opener=opener,
            headers=headers,
            timeout=10,
        )
        body = raw.decode("utf-8", errors="replace")
        try:
            payload = json.loads(body)
        except json.JSONDecodeError:
            payload = None
        if _guanying_captcha_response_ok(payload, body):
            return True, ""
        if isinstance(payload, dict) and payload.get("N") and payload.get("x") and payload.get("t"):
            return False, "观影验证会话已过期，请点击「换一张」重试"
        message = ""
        if isinstance(payload, dict):
            message = str(
                payload.get("msg")
                or payload.get("message")
                or payload.get("error")
                or ""
            ).strip()
        return False, message or "未点中正确区域，请重试"
    except Exception as exc:  # noqa: BLE001
        return False, f"观影验证码校验失败：{exc}"


def _guanying_captcha_info(points: list, width: int = 350, height: int = 200) -> str:
    width = max(1, int(width or 350))
    height = max(1, int(height or 200))
    scale_x = width / 350
    scale_y = height / 200
    coords = []
    for point in points:
        try:
            x = max(0, min(width, int(round(float(point[0]) * scale_x))))
            y = max(0, min(height, int(round(float(point[1]) * scale_y))))
        except (TypeError, ValueError, IndexError):
            continue
        coords.append(f"{x},{y}")
    return "-".join(coords) + f";{width};{height}"


def search_mukaku(base_url: str, token: str, username: str, password: str, query: str) -> dict:
    base = _normalize_base(base_url, "https://web5.mukaku.com")
    if not base:
        return {"status": "error", "message": "不太灵影视站点地址格式有误", "items": []}
    if not token and not (username and password):
        return {"status": "error", "message": "尚未配置不太灵影视 Token 或账号", "items": []}
    params = urllib.parse.urlencode({
        "app_id": "83768d9ad4", "identity": "23734adac0301bccdcb107c4aa21f96c",
        "sb": query, "page": "1", "limit": "20",
    })
    headers = {"Accept": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        url = base + "/prod/api/v1/getVideoList?" + params
        if token:
            url += "&access_token=" + urllib.parse.quote(token)
        status, raw = _get(url, headers=headers, timeout=15)
        if status != 200:
            return {"status": "error", "message": f"不太灵影视搜索返回 HTTP {status}", "items": []}
        body = raw.decode("utf-8", errors="replace")
        if "验证" in body[:500] and "html" in body[:500].lower():
            return {"status": "error", "message": "不太灵影视需要浏览器通过滑块验证", "items": []}
        payload = json.loads(body)
        rows = payload.get("data") if isinstance(payload, dict) else None
        if isinstance(rows, dict):
            rows = rows.get("data") or rows.get("list") or []
        if not isinstance(rows, list) or not rows:
            return {"status": "empty", "message": "不太灵影视没有找到匹配影视", "items": []}
        items = []
        for row in rows[:20]:
            if not isinstance(row, dict):
                continue
            title = str(row.get("title") or row.get("otitle") or "").strip()
            video_id = row.get("id")
            if not title or not video_id:
                continue
            # Detail resources normally require a VIP token; provide the site detail link when absent.
            link = f"{base}/video/{video_id}"
            item = _normalize_item(title, link, "不太灵影视", {"date": str(row.get("years") or "")})
            item["detail_only"] = True
            items.append(item)
        if not items:
            return {"status": "empty", "message": "不太灵影视没有找到匹配影视", "items": []}
        return {"status": "ok", "message": f"找到 {len(items)} 部不太灵影视影片，详情链接可查看资源", "items": items}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": f"不太灵影视搜索失败：{exc}", "items": []}


class _AdultCardHtmlParser(HTMLParser):
    def __init__(self, link_prefix: str = "") -> None:
        super().__init__()
        self.link_prefix = link_prefix
        self.cards: list[dict] = []
        self.current: dict | None = None
        self.depth = 0
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key: value or "" for key, value in attrs}
        classes = values.get("class", "").split()
        href = values.get("href", "")
        if tag == "a" and self.current is None and (
            "movie-box" in classes or (self.link_prefix and href.startswith(self.link_prefix))
        ):
            self.current = {
                "href": href,
                "title": values.get("title", ""),
                "image": "",
            }
            self.depth = 1
            self.text_parts = []
            return
        if self.current is None:
            return
        if tag == "a":
            self.depth += 1
        if tag == "img":
            src = values.get("src", "") or values.get("data-src", "")
            if src and not self.current["image"]:
                self.current["image"] = src
            if values.get("title") and not self.current["title"]:
                self.current["title"] = values["title"]
            if values.get("alt") and not self.current["title"]:
                self.current["title"] = values["alt"]

    def handle_data(self, data: str) -> None:
        if self.current is not None:
            self.text_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if self.current is None or tag != "a":
            return
        self.depth -= 1
        if self.depth > 0:
            return
        self.current["text"] = " ".join(" ".join(self.text_parts).split())
        self.cards.append(self.current)
        self.current = None
        self.text_parts = []


def _adult_web_cards(base: str, query: str, proxy: str, site: str) -> dict:
    base = _normalize_base(base, "https://www.javbus.com" if site == "javbus" else "https://javdb.com")
    text = str(query or "").strip()
    if not base or not text:
        return {"status": "empty", "message": "缺少搜索关键词", "items": []}
    if site == "javbus":
        url = f"{base}/search/{urllib.parse.quote(text, safe='')}"
        link_prefix = ""
    else:
        url = f"{base}/search?{urllib.parse.urlencode({'q': text, 'f': 'all'})}"
        link_prefix = "/v/"
    try:
        _, raw = _get(url, proxy=proxy, timeout=20)
        if raw[:2] == b"\x1f\x8b":
            raw = gzip.decompress(raw)
        html_text = raw.decode("utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": f"{site.upper()} 搜索失败：{exc}", "items": []}
    parser = _AdultCardHtmlParser(link_prefix)
    try:
        parser.feed(html_text)
    except Exception:  # noqa: BLE001
        pass
    results: list[dict] = []
    seen: set[str] = set()
    for card in parser.cards:
        title_text = str(card.get("title") or "").strip()
        body_text = str(card.get("text") or "").strip()
        source_text = f"{title_text} {body_text}".strip()
        number_match = re.search(r"(?i)\b([A-Z]{2,10}[-_ ]?\d{2,6}|FC2[-_ ]?PPV[-_ ]?\d{5,8})\b", source_text)
        if not number_match:
            continue
        code = re.sub(r"[^A-Z0-9]+", "-", number_match.group(1).upper()).strip("-")
        if code in seen:
            continue
        seen.add(code)
        image = str(card.get("image") or "").strip()
        if image.startswith("//"):
            image = "https:" + image
        elif image.startswith("/"):
            image = base + image
        date_match = re.search(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", body_text)
        release_date = (
            f"{date_match.group(1)}-{int(date_match.group(2)):02d}-{int(date_match.group(3)):02d}"
            if date_match
            else ""
        )
        display_title = title_text or body_text or code
        results.append(
            {
                "code": code,
                "title": display_title,
                "actress": "",
                "actresses": [],
                "studio": "",
                "release_date": release_date,
                "year": release_date[:4],
                "poster_url": image,
                "series": "",
                "genres": [],
                "provider": site,
                "source_url": urllib.parse.urljoin(base + "/", card.get("href") or ""),
            }
        )
    return {
        "status": "ok" if results else "empty",
        "message": f"{site.upper()} 找到 {len(results)} 条结果" if results else f"{site.upper()} 没有找到匹配结果",
        "items": results,
    }


def search_javbus_adult(base_url: str, query: str, proxy: str = "") -> dict:
    return _adult_web_cards(base_url, query, proxy, "javbus")


def search_javdb_adult(base_url: str, query: str, proxy: str = "") -> dict:
    return _adult_web_cards(base_url, query, proxy, "javdb")


def search_sukebei_nyaa(base_url: str, query: str, proxy: str = "") -> dict:
    """Search Sukebei Nyaa RSS by code/keyword and return magnet resources."""
    base = _normalize_base(base_url, "https://sukebei.nyaa.si")
    text = str(query or "").strip()
    if not base:
        return {"status": "error", "message": "Sukebei Nyaa 站点地址格式有误", "items": []}
    if not text:
        return {"status": "empty", "message": "缺少搜索关键词", "items": []}
    url = f"{base}/?{urllib.parse.urlencode({'page': 'rss', 'q': text, 'c': '0_0', 'f': '0'})}"
    opener = None
    if str(proxy or "").strip():
        normalized = str(proxy).strip()
        if "://" not in normalized:
            normalized = "http://" + normalized
        opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({"http": normalized, "https": normalized})
        )
    try:
        _, raw = _get(url, opener=opener, timeout=20)
        root = ET.fromstring(raw)
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": f"Sukebei Nyaa 搜索失败：{exc}", "items": []}
    def nyaa_value(node, local_name: str) -> str:
        for child in node:
            if str(child.tag).split("}", 1)[-1] == local_name:
                return str(child.text or "").strip()
        return ""

    items: list[dict] = []
    for node in root.findall("./channel/item"):
        title = str(node.findtext("title") or "").strip()
        if not title:
            continue
        info_hash = nyaa_value(node, "infoHash")
        link = str(node.findtext("link") or node.findtext("guid") or "").strip()
        magnet = (
            f"magnet:?xt=urn:btih:{info_hash}&dn={urllib.parse.quote(title)}"
            if info_hash
            else (link if link.startswith("magnet:") else "")
        )
        if not magnet:
            continue
        items.append(
            {
                "title": title,
                "url": magnet,
                "type": "magnet",
                "source": "Sukebei Nyaa",
                "size": nyaa_value(node, "size"),
                "seeders": nyaa_value(node, "seeders"),
            }
        )
    return {
        "status": "ok" if items else "empty",
        "message": f"找到 {len(items)} 条 Sukebei Nyaa 资源" if items else "Sukebei Nyaa 没有找到匹配资源",
        "items": items[:100],
    }


def search_source(
    name: str,
    provider: dict,
    query: str,
    browser_ready: bool = False,
    proxy: str = "",
) -> dict:
    if name == "盘搜":
        return search_pansou(str(provider.get("base_url") or ""), query)
    if name == "TG 频道":
        return search_tg(str(provider.get("channels") or ""), query, proxy=proxy)
    if name == "观影":
        return _guanying_search(
            str(provider.get("base_url") or "").rstrip("/"),
            str(provider.get("username") or ""),
            str(provider.get("password") or ""),
            query,
        )
    if name == "不太灵影视":
        return search_mukaku(
            str(provider.get("base_url") or ""),
            str(provider.get("token") or ""),
            str(provider.get("username") or ""),
            str(provider.get("password") or ""),
            query,
        )
    if name in {"RE0", "颠影"}:
        return {
            "status": "unavailable",
            "message": "该来源使用浏览器模拟登录，资源搜索执行器尚未接入",
            "items": [],
        }
    return {"status": "unavailable", "message": "未知资源来源", "items": []}


def parse_guanying_search_results(base: str, body: str, detail_pages: list | None = None) -> dict:
    """Parse Guanying search HTML returned by the real browser session."""
    base = str(base or "").rstrip("/")
    try:
        match = re.search(r"_obj\.search\s*=\s*(\{.*?\})\s*;", str(body or ""), re.S)
        if not match:
            return {"status": "empty", "message": "观影未返回搜索结果", "items": []}
        obj = json.loads(match.group(1))
        rows = obj.get("l") if isinstance(obj, dict) else None
        if not isinstance(rows, dict):
            return {"status": "empty", "message": "观影搜索响应中没有资源", "items": []}
        titles = rows.get("title") or []
        ids = rows.get("i") or []
        dirs = rows.get("d") or []
        sizes = rows.get("size") or []
        details = detail_pages if isinstance(detail_pages, list) else []
        items = []
        for index, title in enumerate(titles[:15]):
            if index >= len(ids):
                break
            item_id = str(ids[index])
            kind = str(dirs[index]) if index < len(dirs) and dirs[index] else "bt"
            detail_url = f"{base}/{'bt' if kind == 'bt' else kind}/{item_id}"
            detail_body = str(details[index]) if index < len(details) and details[index] else ""
            found = MAGNET_RE.search(detail_body) if detail_body else None
            magnet = found.group(0) if found else ""
            link = magnet or detail_url
            items.append(_normalize_item(str(title), link, "观影", {"size": sizes[index] if index < len(sizes) else ""}))
        items = _guanying_filter_items(items)
        if not items:
            return {"status": "empty", "message": "观影没有找到匹配资源", "items": []}
        return {"status": "ok", "message": f"找到 {len(items)} 条观影资源", "items": items}
    except Exception as exc:  # noqa: BLE001
        return {"status": "error", "message": f"观影搜索结果解析失败：{exc}", "items": []}


def parse_guanying_detail_items(detail: dict, base: str = "") -> list[dict]:
    """Build resource items from /res/downurl/{type}/{id} magnet + pan lists."""
    if not isinstance(detail, dict):
        return []
    items: list[dict] = []
    down = detail.get("downlist") if isinstance(detail.get("downlist"), dict) else {}
    rows = down.get("list") if isinstance(down.get("list"), dict) else {}
    hashes = rows.get("m") or []
    titles = rows.get("t") or []
    sizes = rows.get("s") or []
    times = rows.get("n") or []
    for index, raw_hash in enumerate(hashes):
        value = str(raw_hash or "").strip()
        if not re.fullmatch(r"[0-9a-fA-F]{40}|[A-Za-z2-7]{32}", value):
            continue
        name = str(titles[index] if index < len(titles) and titles[index] else value).strip()
        magnet = "magnet:?xt=urn:btih:" + value.lower() + ("&dn=" + urllib.parse.quote(name) if name else "")
        items.append(_normalize_item(name, magnet, "观影", {
            "size": sizes[index] if index < len(sizes) else "",
            "date": times[index] if index < len(times) else "",
        }))
    pan = detail.get("panlist") if isinstance(detail.get("panlist"), dict) else {}
    urls = pan.get("url") or []
    names = pan.get("name") or []
    passwords = pan.get("p") or []
    times = pan.get("time") or []
    for index, raw_url in enumerate(urls):
        link = str(raw_url or "").strip()
        if not link:
            continue
        title = str(names[index] if index < len(names) and names[index] else link).strip()
        items.append(_normalize_item(title, link, "观影", {
            "password": passwords[index] if index < len(passwords) else "",
            "date": times[index] if index < len(times) else "",
        }))
    return _guanying_filter_items(items)
