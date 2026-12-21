from __future__ import annotations

import hmac
import hashlib
import json
import logging
import re
import traceback
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from .config import Config
from .security import SESSION_TTL_SECONDS
from .service import AppService, ServiceError

logger = logging.getLogger("strmbank.web")

COOKIE_NAME = "strmbank_session"
DEFAULT_BODY_LIMIT = 1_000_000
LOGO_BODY_LIMIT = 3_500_000

CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".json": "application/json; charset=utf-8",
    ".woff2": "font/woff2",
}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "X-Robots-Tag": "noindex, nofollow",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob: https:; style-src 'self'; "
        "script-src 'self'; connect-src 'self'; font-src 'self'; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
}


def auto_gateway_url(
    host_header: str,
    web_port: int,
    gateway_port: int,
    scheme: str,
    *,
    infer_mapped_port: bool = True,
) -> str:
    host_header = (host_header or "").strip()
    if not host_header:
        return ""
    try:
        parsed = urllib.parse.urlsplit("//" + host_header)
        hostname = parsed.hostname
        external_port = parsed.port
    except ValueError:
        return ""
    if not hostname:
        return ""
    host = f"[{hostname}]" if ":" in hostname else hostname
    port = gateway_port
    if (
        infer_mapped_port
        and external_port
        and external_port not in {80, 443}
    ):
        offset = external_port - web_port
        candidate = gateway_port + offset
        if 1 <= candidate <= 65535:
            port = candidate
    return f"{scheme}://{host}:{port}"


class WebServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_class, service: AppService, config: Config):
        self.service = service
        self.config = config
        super().__init__(server_address, handler_class)


class WebHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "Strmbank"
    sys_version = ""

    server: WebServer

    # ------------------------------------------------------------------ plumbing
    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        path = getattr(self, "path", "")
        target = logger.info if path.startswith(("/api/", "/wecom/", "/onebot/")) else logger.debug
        target("%s - %s", self.address_string(), fmt % args)

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        for key, value in SECURITY_HEADERS.items():
            self.send_header(key, value)
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD" and body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _send_json(self, status: int, payload: dict, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        extra = {"Cache-Control": "no-store"}
        if headers:
            extra.update(headers)
        self._send_bytes(status, body, "application/json; charset=utf-8", headers=extra)

    def _error(self, status: int, message: str, code: str = "error") -> None:
        self._send_json(status, {"error": message, "code": code})

    def _read_body(self, limit: int = DEFAULT_BODY_LIMIT) -> bytes:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return b""
        try:
            length = int(raw_length)
        except ValueError as exc:
            raise ServiceError("请求长度有误") from exc
        if length < 0:
            raise ServiceError("请求长度有误")
        if length > limit:
            raise ServiceError("请求内容过大", 413, "payload_too_large")
        if length == 0:
            return b""
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ServiceError("请求内容不完整")
        self._request_body_read = getattr(self, "_request_body_read", 0) + len(raw)
        return raw

    def _discard_unread_body(self) -> None:
        # Handlers that ignore a request body must not leave it for the next keep-alive request.
        remaining = getattr(self, "_request_body_length", 0) - getattr(
            self, "_request_body_read", 0
        )
        if remaining <= 0:
            return
        if remaining > DEFAULT_BODY_LIMIT:
            self.close_connection = True
            return
        try:
            while remaining > 0:
                chunk = self.rfile.read(remaining)
                if not chunk:
                    break
                remaining -= len(chunk)
        except (OSError, ValueError):
            self.close_connection = True

    def _read_json(self, limit: int = DEFAULT_BODY_LIMIT) -> dict:
        raw = self._read_body(limit)
        if not raw:
            return {}
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ServiceError("请求数据格式有误") from exc
        if not isinstance(payload, dict):
            raise ServiceError("请求数据格式有误")
        return payload

    def _session_token(self) -> str | None:
        raw_cookie = self.headers.get("Cookie")
        if not raw_cookie:
            return None
        for piece in raw_cookie.split(";"):
            if "=" not in piece:
                continue
            key, value = piece.split("=", 1)
            if key.strip() == COOKIE_NAME:
                return value.strip() or None
        return None

    def _cookie_flags(self) -> str:
        flags = "Path=/; HttpOnly; SameSite=Lax"
        if self.server.config.cookie_secure:
            flags += "; Secure"
        return flags

    def _set_session_cookie(self, token: str) -> str:
        return (
            f"{COOKIE_NAME}={token}; {self._cookie_flags()}; Max-Age={SESSION_TTL_SECONDS}"
        )

    def _clear_session_cookie(self) -> str:
        return f"{COOKIE_NAME}=; {self._cookie_flags()}; Max-Age=0"

    def _client_ip(self) -> str:
        peer = self.client_address[0] if self.client_address else "unknown"
        return peer or "unknown"

    def _auto_gateway_url(self, *, infer_mapped_port: bool = True) -> str:
        host_header = (self.headers.get("Host") or "").strip()
        scheme = "https" if self.server.config.cookie_secure else "http"
        return auto_gateway_url(
            host_header,
            self.server.config.web_port,
            self.server.config.gateway_port,
            scheme,
            infer_mapped_port=infer_mapped_port,
        )

    def _authenticate(self, require_csrf: bool) -> tuple[dict, str]:
        token = self._session_token()
        session = self.server.service.get_session(token)
        if not session or not token:
            raise ServiceError("请先登录", 401, "unauthenticated")
        if require_csrf:
            supplied = self.headers.get("X-CSRF-Token") or ""
            if not hmac.compare_digest(supplied, session["csrf"]):
                raise ServiceError("页面会话已过期，请刷新后重试", 403, "csrf_failed")
        self.server.service.remember_gateway_url(
            self._auto_gateway_url(),
            self._auto_gateway_url(infer_mapped_port=False),
        )
        return session, token

    # ------------------------------------------------------------------ methods
    def do_GET(self) -> None:  # noqa: N802
        self._dispatch("GET")

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch("HEAD")

    def do_POST(self) -> None:  # noqa: N802
        self._dispatch("POST")

    def do_PUT(self) -> None:  # noqa: N802
        self._dispatch("PUT")

    def do_DELETE(self) -> None:  # noqa: N802
        self._dispatch("DELETE")

    def do_PATCH(self) -> None:  # noqa: N802
        self._send_json(405, {"error": "请求方法未启用", "code": "method_not_allowed"})

    def _dispatch(self, method: str) -> None:
        self._request_body_length = 0
        self._request_body_read = 0
        raw_length = self.headers.get("Content-Length")
        if raw_length:
            try:
                self._request_body_length = max(0, int(raw_length))
            except ValueError:
                pass
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if method == "POST":
            override = str(self.headers.get("X-HTTP-Method-Override") or "").upper()
            if override in {"PUT", "PATCH", "DELETE"}:
                method = override
        try:
            if path == "/healthz":
                if method not in {"GET", "HEAD"}:
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._handle_health()
                return
            if path.startswith("/api/"):
                if method == "HEAD":
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._handle_api(method, path, parsed.query)
                return
            if path == "/" or path == "/index.html":
                if method not in {"GET", "HEAD"}:
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._serve_index()
                return
            if path.startswith("/static/"):
                if method not in {"GET", "HEAD"}:
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._serve_static(path[len("/static/"):])
                return
            if path.startswith("/logo/"):
                if method not in {"GET", "HEAD"}:
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._serve_logo(path[len("/logo/"):])
                return
            if path == "/wecom/callback":
                if method not in {"GET", "POST"}:
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._handle_wecom_callback(method, parsed.query)
                return
            if path == "/onebot/event":
                if method != "POST":
                    self._error(405, "请求方法未启用", "method_not_allowed")
                    return
                self._handle_onebot_event(parsed.query)
                return
            self._error(404, "页面不存在", "not_found")
        except ServiceError as exc:
            logger.warning(
                "请求失败：%s %s -> HTTP %s [%s] %s",
                method,
                path,
                exc.status,
                exc.code,
                exc.message,
            )
            if exc.status >= 500:
                try:
                    self.server.service.add_log(
                        f"接口处理失败：{method} {path}：{exc.message}",
                        "error",
                        "web",
                        f"HTTP {exc.status} {exc.code}",
                        console=False,
                    )
                except Exception:  # noqa: BLE001
                    logger.exception("写入接口失败日志时出现异常")
            self._error(exc.status, exc.message, exc.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:  # noqa: BLE001
            logger.exception("处理请求时出现异常：%s %s", method, path)
            try:
                self.server.service.add_log(
                    f"接口处理异常：{method} {path}",
                    "error",
                    "web",
                    traceback.format_exc(),
                    console=False,
                )
            except Exception:  # noqa: BLE001
                logger.exception("写入接口异常日志时出现异常")
            try:
                self._error(500, "服务内部异常，请稍后重试", "internal_error")
            except (BrokenPipeError, ConnectionResetError):
                pass
        finally:
            self._discard_unread_body()

    # ------------------------------------------------------------------ public pages / files
    def _handle_health(self) -> None:
        try:
            with self.server.service.db() as conn:
                conn.execute("SELECT 1").fetchone()
            healthy = True
        except Exception:  # noqa: BLE001
            healthy = False
        payload = {
            "status": "ok" if healthy else "degraded",
            "service": "strmbank",
            "version": self.server.config.version,
        }
        self._send_json(200 if healthy else 503, payload)

    def _serve_index(self) -> None:
        index = self.server.config.static_dir / "index.html"
        if not index.is_file():
            self._error(500, "前端资源缺失", "missing_frontend")
            return
        html = index.read_text(encoding="utf-8")
        for asset in ("theme.js", "styles.css", "app.js"):
            asset_path = self.server.config.static_dir / asset
            if asset_path.is_file():
                digest = hashlib.sha1(asset_path.read_bytes()).hexdigest()[:12]
                base, suffix = asset.rsplit(".", 1)
                html = html.replace(
                    f'/static/{asset}"', f'/static/{base}.{digest}.{suffix}"'
                )
        self._send_bytes(
            200,
            html.encode("utf-8"),
            "text/html; charset=utf-8",
            headers={
                "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                "Pragma": "no-cache",
                "Expires": "0",
            },
        )

    def _serve_static(self, name: str) -> None:
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,90}", name):
            self._error(404, "资源不存在", "not_found")
            return
        static_root = self.server.config.static_dir.resolve()
        actual_name = name
        hashed = re.fullmatch(r"(app|styles|theme)\.([0-9a-f]{12})\.(js|css)", name)
        if hashed:
            base, digest, suffix = hashed.groups()
            expected_suffix = "css" if base == "styles" else "js"
            if suffix == expected_suffix:
                actual_name = f"{base}.{suffix}"
        candidate = static_root / actual_name
        try:
            resolved = candidate.resolve()
            resolved.relative_to(static_root)
        except (OSError, ValueError):
            self._error(404, "资源不存在", "not_found")
            return
        if not resolved.is_file():
            self._error(404, "资源不存在", "not_found")
            return
        query = urllib.parse.urlsplit(self.path).query
        if name in {"theme.js", "styles.css", "app.js"} and "v=" not in query:
            digest = hashlib.sha1(resolved.read_bytes()).hexdigest()[:12]
            self._send_bytes(
                302,
                b"",
                "text/plain; charset=utf-8",
                headers={
                    "Location": f"/static/{name}?v={digest}",
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )
            return
        content_type = CONTENT_TYPES.get(resolved.suffix.lower(), "application/octet-stream")
        self._send_bytes(
            200,
            resolved.read_bytes(),
            content_type,
            headers={
                "Cache-Control": (
                    "public, max-age=31536000, immutable"
                    if hashed or "v=" in query
                    else "no-store"
                )
            },
        )

    def _serve_logo(self, name: str) -> None:
        decoded = urllib.parse.unquote(name)
        target = self.server.service.logo_disk_path(decoded)
        if not target:
            self._error(404, "Logo 不存在", "not_found")
            return
        content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
        self._send_bytes(
            200,
            target.read_bytes(),
            content_type,
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @staticmethod
    def _query_dict(query: str) -> dict[str, str]:
        return {
            key: values[0] if values else ""
            for key, values in urllib.parse.parse_qs(query).items()
        }

    def _handle_wecom_callback(self, method: str, query: str) -> None:
        body = self._read_body() if method == "POST" else b""
        result = self.server.service.handle_wecom_callback(
            method, self._query_dict(query), body
        )
        self._send_bytes(
            200,
            result.encode("utf-8"),
            "text/plain; charset=utf-8",
            headers={"Cache-Control": "no-store"},
        )

    def _handle_onebot_event(self, query: str) -> None:
        payload = self._read_json()
        token = self._query_dict(query).get("token", "")
        result = self.server.service.handle_onebot_event(token, payload)
        self._send_json(200, result)

    # ------------------------------------------------------------------ API
    def _handle_api(self, method: str, path: str, query: str) -> None:
        service = self.server.service

        if path == "/api/emby/webhook":
            if method != "POST":
                self._error(405, "请求方法未启用", "method_not_allowed")
                return
            payload = self._read_json()
            token = self._query_dict(query).get("token", "")
            self._send_json(200, service.handle_emby_webhook(token, payload))
            return

        if path == "/api/bootstrap":
            if method != "GET":
                self._error(405, "请求方法未启用", "method_not_allowed")
                return
            self._send_json(200, service.bootstrap())
            return

        if path == "/api/setup":
            if method != "POST":
                self._error(405, "请求方法未启用", "method_not_allowed")
                return
            payload = self._read_json()
            service.setup(payload)
            service.remember_gateway_url(
                self._auto_gateway_url(),
                self._auto_gateway_url(infer_mapped_port=False),
            )
            session = service.create_session()
            settings = service.get_settings(str(payload.get("username", "")).strip())
            self._send_json(
                201,
                {
                    "user": {"username": settings["admin_username"]},
                    "csrf": session["csrf"],
                    "settings": settings,
                },
                headers={"Set-Cookie": self._set_session_cookie(session["token"])},
            )
            return

        if path == "/api/login":
            if method != "POST":
                self._error(405, "请求方法未启用", "method_not_allowed")
                return
            payload = self._read_json()
            user = service.login(payload.get("username"), payload.get("password"), self._client_ip())
            service.remember_gateway_url(
                self._auto_gateway_url(),
                self._auto_gateway_url(infer_mapped_port=False),
            )
            session = service.create_session()
            settings = service.get_settings(user["username"])
            self._send_json(
                200,
                {"user": user, "csrf": session["csrf"], "settings": settings},
                headers={"Set-Cookie": self._set_session_cookie(session["token"])},
            )
            return

        mutating = method in {"POST", "PUT", "DELETE"}
        session, token = self._authenticate(require_csrf=mutating)
        handler = self._match_api(method, path)
        if handler is None:
            self._error(404, "接口不存在", "not_found")
            return
        handler(self, service, session, token, method, path, query)

    def _match_api(
        self, method: str, path: str
    ) -> Callable | None:
        def allow(routes: dict[str, Callable]) -> Callable | None:
            return routes.get(method)

        if path == "/api/logout":
            return allow({"POST": WebHandler._api_logout})
        if path == "/api/me":
            return allow({"GET": WebHandler._api_me})
        if path == "/api/dashboard":
            return allow({"GET": WebHandler._api_dashboard})
        if path == "/api/settings":
            return allow({"GET": WebHandler._api_settings_get, "PUT": WebHandler._api_settings_put})
        if path == "/api/settings/password":
            return allow({"POST": WebHandler._api_password})
        if path == "/api/settings/admin":
            return allow({"POST": WebHandler._api_admin_credentials})
        if path == "/api/settings/tmdb/test":
            return allow({"POST": WebHandler._api_tmdb_test})
        if path == "/api/settings/metatube/test":
            return allow({"POST": WebHandler._api_metatube_test})
        if path == "/api/settings/proxy/test":
            return allow({"POST": WebHandler._api_proxy_test})
        if path == "/api/settings/emby/test":
            return allow({"POST": WebHandler._api_emby_test})
        if path == "/api/notifications":
            return allow(
                {
                    "GET": WebHandler._api_notifications_get,
                    "PUT": WebHandler._api_notifications_put,
                }
            )
        if path == "/api/notifications/test":
            return allow({"POST": WebHandler._api_notifications_test})
        if path == "/api/organizer":
            return allow(
                {
                    "GET": WebHandler._api_organizer_get,
                    "PUT": WebHandler._api_organizer_put,
                    "POST": WebHandler._api_organizer_put,
                }
            )
        if path == "/api/scraper":
            return allow({"GET": WebHandler._api_scraper_get})
        if path == "/api/scraper/run":
            return allow({"POST": WebHandler._api_scraper_run})
        if path == "/api/scraper/config":
            return allow({"POST": WebHandler._api_scraper_config_update})
        if path == "/api/emby/libraries":
            return allow({"GET": WebHandler._api_emby_libraries_get})
        if path == "/api/emby/libraries/generate":
            return allow({"POST": WebHandler._api_emby_libraries_generate})
        if path == "/api/emby/media-info":
            return allow({"GET": WebHandler._api_emby_media_info_get})
        if path == "/api/emby/media-info/complete":
            return allow({"POST": WebHandler._api_emby_media_info_complete})
        if path == "/api/organizer/ai/test":
            return allow({"POST": WebHandler._api_organizer_ai_test})
        if path == "/api/organizer/yaml/check":
            return allow({"POST": WebHandler._api_organizer_yaml_check})
        if path == "/api/subscriptions":
            return allow({"GET": WebHandler._api_subscriptions_get})
        if path == "/api/subscriptions/search":
            return allow({"POST": WebHandler._api_subscriptions_search})
        if path == "/api/subscriptions/trending":
            return allow({"GET": WebHandler._api_subscriptions_trending})
        if path == "/api/subscriptions/settings":
            return allow(
                {
                    "GET": WebHandler._api_subscriptions_settings_get,
                    "POST": WebHandler._api_subscriptions_settings_update,
                }
            )
        if path == "/api/subscriptions/automation":
            return allow(
                {
                    "GET": WebHandler._api_subscriptions_automation_get,
                    "POST": WebHandler._api_subscriptions_automation_update,
                }
            )
        if path == "/api/subscriptions/discover":
            return allow({"POST": WebHandler._api_subscriptions_discover})
        if path == "/api/subscriptions/browser/check":
            return allow({"POST": WebHandler._api_subscriptions_browser_check})
        if path == "/api/subscriptions/browser/status":
            return allow({"GET": WebHandler._api_subscriptions_browser_status})
        if path == "/api/subscriptions/browser/download":
            return allow({"POST": WebHandler._api_subscriptions_browser_download})
        if path == "/api/subscriptions/providers/test":
            return allow({"POST": WebHandler._api_subscriptions_provider_test})
        if path == "/api/subscriptions/detail":
            return allow({"POST": WebHandler._api_subscriptions_detail})
        if path == "/api/subscriptions/transfer":
            return allow({"POST": WebHandler._api_subscriptions_transfer})
        if path == "/api/subscriptions/check-now":
            return allow({"POST": WebHandler._api_subscriptions_check_now})
        if path == "/api/subscriptions/unlock":
            return allow({"POST": WebHandler._api_subscriptions_unlock})
        if path == "/api/subscriptions/guanying/captcha":
            return allow({"POST": WebHandler._api_subscriptions_guanying_captcha})
        if path == "/api/subscriptions/guanying/captcha/verify":
            return allow({"POST": WebHandler._api_subscriptions_guanying_captcha_verify})
        if path == "/api/subscriptions/checkins":
            return allow({"GET": WebHandler._api_subscriptions_checkins_get})
        if path == "/api/subscriptions/checkin/config":
            return allow({"POST": WebHandler._api_subscriptions_checkin_config})
        if path == "/api/subscriptions/checkin/run":
            return allow({"POST": WebHandler._api_subscriptions_checkin_run})
        if path == "/api/subscriptions/health":
            return allow({"GET": WebHandler._api_subscriptions_health_get})
        if path == "/api/subscriptions/health/config":
            return allow({"POST": WebHandler._api_subscriptions_health_update})
        if path == "/api/subscriptions/add":
            return allow({"POST": WebHandler._api_subscriptions_add})
        if path == "/api/subscriptions/adult/add":
            return allow({"POST": WebHandler._api_subscriptions_adult_add})
        if path == "/api/subscriptions/adult/search":
            return allow({"POST": WebHandler._api_subscriptions_adult_search})
        if path == "/api/subscriptions/adult/image":
            return allow({"GET": WebHandler._api_subscriptions_adult_image})
        if path == "/api/subscriptions/adult/sources":
            return allow(
                {
                    "GET": WebHandler._api_subscriptions_adult_sources_get,
                    "POST": WebHandler._api_subscriptions_adult_sources_update,
                }
            )
        if path == "/api/subscriptions/complete":
            return allow({"POST": WebHandler._api_subscriptions_complete})
        if path == "/api/subscriptions/remove":
            return allow({"POST": WebHandler._api_subscriptions_remove})
        if path == "/api/aliyun/config":
            return allow(
                {
                    "GET": WebHandler._api_aliyun_config_get,
                    "POST": WebHandler._api_aliyun_config_update,
                }
            )
        if path == "/api/aliyun/account":
            return allow({"GET": WebHandler._api_aliyun_account})
        if path == "/api/aliyun/qrcode":
            return allow({"POST": WebHandler._api_aliyun_qrcode_create})
        if re.fullmatch(r"/api/aliyun/qrcode/[a-f0-9]{32}", path):
            return allow({"GET": WebHandler._api_aliyun_qrcode_poll})
        if path == "/api/organizer/directories/create":
            return allow({"POST": WebHandler._api_organizer_create_dirs})
        if path == "/api/organizer/run":
            return allow({"POST": WebHandler._api_organizer_run})
        if path == "/api/logs":
            return allow({"GET": WebHandler._api_logs_get})
        if path == "/api/logs/clear":
            return allow({"POST": WebHandler._api_logs_clear})
        if path == "/api/logo":
            return allow({"POST": WebHandler._api_logo_upload, "DELETE": WebHandler._api_logo_reset})
        if path == "/api/p115/account":
            return allow({"GET": WebHandler._api_p115_account})
        if path == "/api/p115/checkin/config":
            return allow(
                {
                    "GET": WebHandler._api_p115_checkin_config_get,
                    "POST": WebHandler._api_p115_checkin_config_update,
                }
            )
        if path == "/api/p115/checkin/run":
            return allow({"POST": WebHandler._api_p115_checkin_run})
        if path == "/api/p115/devices":
            return allow({"GET": WebHandler._api_p115_devices})
        if path == "/api/p115/devices/logout":
            return allow({"POST": WebHandler._api_p115_devices_logout})
        if path == "/api/p115/qrcode":
            return allow({"POST": WebHandler._api_p115_qrcode_create})
        if re.fullmatch(r"/api/p115/qrcode/[a-f0-9]{32}", path):
            return allow({"GET": WebHandler._api_p115_qrcode_poll})
        if path == "/api/p115/refresh":
            return allow({"POST": WebHandler._api_p115_refresh})
        if path == "/api/p115/logout":
            return allow({"POST": WebHandler._api_p115_logout})
        if path == "/api/libraries":
            return allow(
                {"GET": WebHandler._api_libraries, "POST": WebHandler._api_library_create}
            )
        library_match = re.fullmatch(r"/api/libraries/(\d+)", path)
        if library_match:
            return allow(
                {
                    "GET": WebHandler._api_library_get,
                    "PUT": WebHandler._api_library_update,
                    "DELETE": WebHandler._api_library_delete,
                }
            )
        if re.fullmatch(r"/api/libraries/\d+/run", path):
            return allow({"POST": WebHandler._api_library_run})
        if path == "/api/sync/config":
            return allow({"PUT": WebHandler._api_sync_config})
        if path == "/api/sync/cron":
            return allow({"PUT": WebHandler._api_sync_cron})
        if path == "/api/sync/cron/preview":
            return allow({"GET": WebHandler._api_sync_cron_preview})
        if path == "/api/sync/run":
            return allow({"POST": WebHandler._api_sync_run})
        if path == "/api/sync":
            return allow({"GET": WebHandler._api_sync})
        if path == "/api/browse/local":
            return allow({"GET": WebHandler._api_browse_local})
        if path == "/api/browse/p115":
            return allow({"GET": WebHandler._api_browse_p115})
        if path == "/api/browse/aliyun":
            return allow({"GET": WebHandler._api_browse_aliyun})
        if path == "/api/runs":
            return allow({"GET": WebHandler._api_runs})
        if re.fullmatch(r"/api/runs/\d+", path):
            return allow({"GET": WebHandler._api_run_get})
        return None

    @staticmethod
    def _path_int(path: str, pattern: str) -> int:
        match = re.fullmatch(pattern, path)
        if not match:
            raise ServiceError("接口地址有误", 404, "not_found")
        return int(match.group(1))

    # ------------------------------------------------------------------ API handlers
    def _api_logout(self, service, session, token, method, path, query) -> None:
        service.logout(token)
        self._send_json(200, {"ok": True}, headers={"Set-Cookie": self._clear_session_cookie()})

    def _api_me(self, service, session, token, method, path, query) -> None:
        self._send_json(
            200,
            {
                "user": {"username": session["username"]},
                "csrf": session["csrf"],
                "settings": service.get_settings(session["username"]),
            },
        )

    def _api_dashboard(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.dashboard())

    def _api_libraries(self, service, session, token, method, path, query) -> None:
        self._send_json(
            200,
            {
                "libraries": service.list_libraries(),
                "active_run_id": service.active_run_id,
                "p115_logged_in": bool(service.p115_account_state().get("logged_in")),
            },
        )

    def _api_p115_account(self, service, session, token, method, path, query) -> None:
        self._send_json(200, {"account": service.p115_account_state()})

    def _api_p115_devices(self, service, session, token, method, path, query) -> None:
        self._send_json(200, {"devices": service.list_p115_devices()})

    def _api_p115_devices_logout(
        self, service, session, token, method, path, query
    ) -> None:
        payload = self._read_json()
        account = service.logout_p115_device(payload.get("ssoent"))
        self._send_json(200, {"ok": True, "account": account})

    def _api_p115_qrcode_create(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(201, {"qr": service.start_p115_qr(payload.get("app"))})

    def _api_p115_checkin_config_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_p115_checkin_config())

    def _api_p115_checkin_config_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_p115_checkin_config(self._read_json()))

    def _api_p115_checkin_run(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.run_p115_checkin())

    def _api_p115_qrcode_poll(self, service, session, token, method, path, query) -> None:
        match = re.fullmatch(r"/api/p115/qrcode/([a-f0-9]{32})", path)
        if not match:
            raise ServiceError("二维码会话无效，请重新生成", 404, "qr_not_found")
        self._send_json(200, service.poll_p115_qr(match.group(1)))

    def _api_p115_refresh(self, service, session, token, method, path, query) -> None:
        self._send_json(200, {"account": service.refresh_p115_account()})

    def _api_p115_logout(self, service, session, token, method, path, query) -> None:
        self._send_json(200, {"account": service.logout_p115_account(), "ok": True})

    def _api_library_create(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        library = service.create_library(payload)
        self._send_json(201, {"library": library})

    def _api_library_get(self, service, session, token, method, path, query) -> None:
        library_id = self._path_int(path, r"/api/libraries/(\d+)")
        library = service.get_library(library_id)
        if not library:
            raise ServiceError("媒体库不存在", 404, "not_found")
        self._send_json(200, {"library": library})

    def _api_library_update(self, service, session, token, method, path, query) -> None:
        library_id = self._path_int(path, r"/api/libraries/(\d+)")
        payload = self._read_json()
        library = service.update_library(library_id, payload)
        self._send_json(200, {"library": library})

    def _api_library_delete(self, service, session, token, method, path, query) -> None:
        library_id = self._path_int(path, r"/api/libraries/(\d+)")
        service.delete_library(library_id)
        self._send_json(200, {"ok": True})

    def _api_library_run(self, service, session, token, method, path, query) -> None:
        library_id = self._path_int(path, r"/api/libraries/(\d+)/run")
        payload = self._read_json()
        dry_run = payload.get("dry_run", False)
        if not isinstance(dry_run, bool):
            raise ServiceError("dry_run 需为布尔值")
        run_id = service.start_run(library_id, dry_run, trigger="manual")
        self._send_json(202, {"run_id": run_id, "status": "running"})

    def _api_sync_config(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.update_sync_config(payload))

    def _api_sync_cron(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.update_sync_cron(payload))

    def _api_sync_cron_preview(self, service, session, token, method, path, query) -> None:
        params = urllib.parse.parse_qs(query)
        expression = (params.get("expression") or [""])[0]
        self._send_json(200, {"next_runs": service.preview_sync_cron(expression)})

    def _api_sync_run(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        mode = payload.get("mode")
        if mode not in {"full", "incremental"}:
            raise ServiceError("同步模式有误")
        run_id = service.start_sync(mode)
        self._send_json(202, {"run_id": run_id, "status": "running"})

    def _api_sync(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.sync_overview())

    def _api_scraper_get(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.get_scraper())

    def _api_scraper_run(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.start_scrape(self._read_json()))

    def _api_scraper_config_update(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.update_scraper_config(self._read_json()))

    def _api_emby_libraries_get(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.get_emby_libraries())

    def _api_emby_libraries_generate(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.generate_emby_libraries(self._read_json()))

    def _api_emby_media_info_get(self, service, session, token, method, path, query) -> None:
        self._send_json(200, service.get_emby_media_info())

    def _api_emby_media_info_complete(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.complete_emby_media(self._read_json()))

    def _api_browse_local(self, service, session, token, method, path, query) -> None:
        params = urllib.parse.parse_qs(query)
        path_value = (params.get("path") or [""])[0]
        parent_value = (params.get("parent") or [""])[0].lower()
        self._send_json(
            200,
            service.browse_local_directories(
                path_value,
                parent=parent_value in {"1", "true", "yes"},
            ),
        )

    def _api_browse_p115(self, service, session, token, method, path, query) -> None:
        params = urllib.parse.parse_qs(query)
        path_value = (params.get("path") or [""])[0]
        cid_value = (params.get("cid") or [None])[0]
        refresh_value = (params.get("refresh") or [""])[0].lower()
        self._send_json(
            200,
            service.browse_p115_directories(
                path_value,
                cid_value,
                refresh=refresh_value in {"1", "true", "yes"},
            ),
        )

    def _api_browse_aliyun(self, service, session, token, method, path, query) -> None:
        params = urllib.parse.parse_qs(query)
        path_value = (params.get("path") or ["/"])[0]
        self._send_json(200, service.browse_aliyun_directories(path_value))

    def _api_runs(self, service, session, token, method, path, query) -> None:
        params = urllib.parse.parse_qs(query)
        raw_limit = (params.get("limit") or ["50"])[0]
        try:
            limit = int(raw_limit)
        except ValueError as exc:
            raise ServiceError("limit 参数有误") from exc
        self._send_json(200, {"runs": service.list_runs(limit)})

    def _api_run_get(self, service, session, token, method, path, query) -> None:
        run_id = self._path_int(path, r"/api/runs/(\d+)")
        run = service.get_run(run_id)
        if not run:
            raise ServiceError("任务不存在", 404, "not_found")
        self._send_json(200, {"run": run})

    def _api_settings_get(self, service, session, token, method, path, query) -> None:
        self._send_json(200, {"settings": service.get_settings(session["username"])})

    def _api_settings_put(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        settings = service.update_settings(payload)
        self._send_json(200, {"settings": settings})

    def _api_password(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        service.change_password(payload.get("current_password"), payload.get("new_password"))
        new_session = service.create_session()
        self._send_json(
            200,
            {"ok": True, "csrf": new_session["csrf"]},
            headers={"Set-Cookie": self._set_session_cookie(new_session["token"])},
        )

    def _api_admin_credentials(
        self, service, session, token, method, path, query
    ) -> None:
        payload = self._read_json()
        username = service.update_admin_credentials(
            payload.get("current_password"),
            payload.get("new_username"),
            payload.get("new_password", ""),
        )
        new_session = service.create_session()
        self._send_json(
            200,
            {
                "ok": True,
                "user": {"username": username},
                "csrf": new_session["csrf"],
                "settings": service.get_settings(username),
            },
            headers={"Set-Cookie": self._set_session_cookie(new_session["token"])},
        )

    def _api_tmdb_test(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.test_tmdb_connection(payload))

    def _api_metatube_test(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.test_metatube_connection(payload))

    def _api_proxy_test(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.test_project_proxy(payload))

    def _api_emby_test(self, service, session, token, method, path, query) -> None:
        payload = self._read_json()
        self._send_json(200, service.test_emby_connection(payload))

    def _api_notifications_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_notifications())

    def _api_notifications_put(
        self, service, session, token, method, path, query
    ) -> None:
        payload = self._read_json()
        self._send_json(200, service.update_notifications(payload))

    def _api_notifications_test(
        self, service, session, token, method, path, query
    ) -> None:
        payload = self._read_json()
        result = service.test_notification(
            payload.get("channel"), payload.get("config")
        )
        self._send_json(200, result)

    def _api_organizer_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_organizer())

    def _api_organizer_put(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_organizer(self._read_json()))

    def _api_organizer_ai_test(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.test_organizer_ai(self._read_json()))

    def _api_organizer_yaml_check(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.analyze_organizer_yaml(self._read_json()))

    def _api_subscriptions_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscriptions())

    def _api_subscriptions_search(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service._tmdb_subscription_search(self._read_json()))

    def _api_subscriptions_trending(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscription_trending())

    def _api_subscriptions_settings_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscription_settings())

    def _api_subscriptions_settings_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_subscription_settings(self._read_json()))

    def _api_subscriptions_automation_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscription_automation_settings())

    def _api_subscriptions_automation_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_subscription_automation_settings(self._read_json()))

    def _api_subscriptions_discover(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.discover_subscriptions(self._read_json()))

    def _api_subscriptions_browser_check(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.check_subscription_browser())

    def _api_subscriptions_browser_status(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscription_browser_status())

    def _api_subscriptions_browser_download(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(202, service.start_subscription_browser_download())

    def _api_subscriptions_provider_test(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.test_subscription_provider(self._read_json()))

    def _api_subscriptions_detail(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_subscription_detail(self._read_json()))

    def _api_subscriptions_transfer(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.submit_subscription_resource(self._read_json()))

    def _api_subscriptions_check_now(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.check_subscription_now(self._read_json()))

    def _api_subscriptions_unlock(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.unlock_subscription_resource(self._read_json()))

    def _api_subscriptions_guanying_captcha(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.start_guanying_captcha(self._read_json()))

    def _api_subscriptions_guanying_captcha_verify(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.verify_guanying_captcha(self._read_json()))

    def _api_subscriptions_checkins_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_source_checkins())

    def _api_subscriptions_checkin_config(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_source_checkin(self._read_json()))

    def _api_subscriptions_checkin_run(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.run_source_checkin(self._read_json()))

    def _api_subscriptions_health_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_source_health())

    def _api_subscriptions_health_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_source_health(self._read_json()))

    def _api_subscriptions_add(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.add_subscription(self._read_json()))

    def _api_subscriptions_remove(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.remove_subscription(self._read_json()))

    def _api_subscriptions_adult_add(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.add_adult_subscription(self._read_json()))

    def _api_subscriptions_adult_search(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.search_adult_subscriptions(self._read_json()))

    def _api_subscriptions_adult_image(
        self, service, session, token, method, path, query
    ) -> None:
        params = urllib.parse.parse_qs(query)
        url = (params.get("url") or [""])[0]
        body, content_type = service.fetch_adult_image(url)
        self._send_bytes(
            200,
            body,
            content_type,
            headers={"Cache-Control": "private, max-age=3600"},
        )

    def _api_subscriptions_adult_sources_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, {"adult_sources": service.get_adult_subscription_sources()})

    def _api_subscriptions_adult_sources_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_adult_subscription_sources(self._read_json()))

    def _api_subscriptions_complete(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.set_subscription_completed(self._read_json()))

    def _api_aliyun_config_get(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_aliyun_config())

    def _api_aliyun_account(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.get_aliyun_account())

    def _api_aliyun_config_update(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.update_aliyun_config(self._read_json()))

    def _api_aliyun_qrcode_create(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(201, {"qr": service.start_aliyun_qr_login()})

    def _api_aliyun_qrcode_poll(
        self, service, session, token, method, path, query
    ) -> None:
        match = re.fullmatch(r"/api/aliyun/qrcode/([a-f0-9]{32})", path)
        if not match:
            raise ServiceError(
                "阿里云盘二维码会话无效，请重新生成",
                404,
                "aliyun_qr_not_found",
            )
        self._send_json(200, service.poll_aliyun_qr_login(match.group(1)))

    def _api_organizer_run(
        self, service, session, token, method, path, query
    ) -> None:
        payload = self._read_json()
        self._send_json(200, service.run_organizer(bool(payload.get("dry_run", False))))

    def _api_organizer_create_dirs(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(
            200,
            service.create_organizer_directories(),
            headers={"Clear-Site-Data": '"cache"'},
        )

    def _api_logs_get(
        self, service, session, token, method, path, query
    ) -> None:
        limit = self._query_dict(query).get("limit", "200")
        self._send_json(200, service.get_logs(limit))

    def _api_logs_clear(
        self, service, session, token, method, path, query
    ) -> None:
        self._send_json(200, service.clear_logs())

    def _api_logo_upload(self, service, session, token, method, path, query) -> None:
        payload = self._read_json(LOGO_BODY_LIMIT)
        settings = service.upload_logo(payload.get("data_url"))
        self._send_json(200, {"settings": settings})

    def _api_logo_reset(self, service, session, token, method, path, query) -> None:
        settings = service.reset_logo()
        self._send_json(200, {"settings": settings})


def create_web_server(config: Config, service: AppService) -> WebServer:
    return WebServer((config.host, config.web_port), WebHandler, service, config)
