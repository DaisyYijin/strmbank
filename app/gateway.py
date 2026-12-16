from __future__ import annotations

import json
import logging
import posixpath
import re
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .cloud import SourceError, resolve_p115_download_url
from .config import Config
from .generator import GenerationError, normalize_http_url, normalize_query, parse_extensions
from .service import AppService

logger = logging.getLogger("strmbank.gateway")


class GatewayServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address, handler_class, service: AppService, config: Config):
        self.service = service
        self.config = config
        super().__init__(server_address, handler_class)


class GatewayHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "StrmbankGateway"
    sys_version = ""

    server: GatewayServer

    def log_message(self, fmt: str, *args) -> None:  # noqa: A003
        logger.debug("%s - %s", self.address_string(), fmt % args)

    def do_GET(self) -> None:  # noqa: N802
        self._dispatch()

    def do_HEAD(self) -> None:  # noqa: N802
        self._dispatch()

    def do_POST(self) -> None:  # noqa: N802
        self._text(405, "请求方法未启用")

    def do_PUT(self) -> None:  # noqa: N802
        self._text(405, "请求方法未启用")

    def do_DELETE(self) -> None:  # noqa: N802
        self._text(405, "请求方法未启用")

    def _text(self, status: int, text: str) -> None:
        body = (text + "\n").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def _redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()

    def _dispatch(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path == "/healthz":
            try:
                with self.server.service.db() as conn:
                    conn.execute("SELECT 1").fetchone()
                self._json(200, {"status": "ok", "service": "strmbank-gateway"})
            except Exception:  # noqa: BLE001
                self._json(503, {"status": "degraded", "service": "strmbank-gateway"})
            return
        if parsed.path == "/":
            self._text(200, "Strmbank 播放网关 · 在线")
            return
        direct_match = re.fullmatch(r"/d/([^/]+)(?:/.*)?", parsed.path)
        if direct_match:
            raw_code = urllib.parse.unquote(direct_match.group(1))
            pickcode = raw_code.rsplit(".", 1)[0] if "." in raw_code else raw_code
            if not re.fullmatch(r"[A-Za-z0-9_-]+", pickcode):
                self._text(400, "STRM 提取码格式有误")
                return
            try:
                p115_cookies = self.server.service.p115_cookies()
                location = resolve_p115_download_url(
                    {"source_password": p115_cookies},
                    pickcode,
                    self.headers.get("User-Agent") or "",
                )
            except SourceError as exc:
                logger.warning("115 换链失败（STRM 直链）：%s", exc)
                self._text(502, "115 下载链接获取失败，请先在「账号登陆」确认登录或稍后重试")
                return
            self._redirect(location)
            return
        library_match = re.fullmatch(r"/p/(\d+)/(.+)", parsed.path)
        sync_match = re.fullmatch(r"/s/(.+)", parsed.path)
        if not library_match and not sync_match:
            self._text(404, "STRM 链接不存在")
            return

        try:
            if sync_match:
                rel_path = urllib.parse.unquote(sync_match.group(1))
            else:
                library_id = int(library_match.group(1))
                rel_path = urllib.parse.unquote(library_match.group(2))
        except (ValueError, UnicodeDecodeError):
            self._text(400, "STRM 链接格式有误")
            return
        if (
            not rel_path
            or rel_path.startswith("/")
            or "\\" in rel_path
            or "\x00" in rel_path
            or "://" in rel_path
        ):
            self._text(400, "媒体路径有误")
            return
        parts = rel_path.split("/")
        if any(part in {"", ".", ".."} for part in parts):
            self._text(400, "媒体路径有误")
            return

        if sync_match:
            try:
                with self.server.service.db() as conn:
                    sync_config = conn.execute(
                        "SELECT extensions FROM media_sync_config WHERE id = 1"
                    ).fetchone()
                    if not sync_config:
                        self._text(404, "媒体同步尚未配置")
                        return
                    extension = posixpath.splitext(rel_path)[1].lower()
                    if extension not in parse_extensions(sync_config["extensions"]):
                        self._text(403, "该文件类型未加入媒体同步")
                        return
                    entry = conn.execute(
                        "SELECT pickcode FROM media_sync_entries "
                        "WHERE source_rel = ? AND kind = 'video' "
                        "ORDER BY updated_at DESC LIMIT 1",
                        (rel_path,),
                    ).fetchone()
                    pickcode = entry["pickcode"] if entry else ""
                    p115_cookies = self.server.service.p115_cookies()
            except Exception:  # noqa: BLE001
                logger.exception("媒体同步网关跳转处理异常")
                self._text(500, "网关暂时不可用")
                return
            if not pickcode:
                self._text(404, "该 STRM 尚未关联 115 文件，请重新执行全量同步")
                return
            try:
                location = resolve_p115_download_url(
                    {"source_password": p115_cookies},
                    pickcode,
                    self.headers.get("User-Agent") or "",
                )
            except SourceError as exc:
                logger.warning("115 换链失败（媒体同步）：%s", exc)
                self._text(502, "115 下载链接获取失败，请先在「账号登陆」确认登录或稍后重试")
                return
            self._redirect(location)
            return

        try:
            with self.server.service.db() as conn:
                row = conn.execute(
                    "SELECT base_url, query_string, extensions, enabled, source_type, "
                    "source_password FROM libraries WHERE id = ?",
                    (library_id,),
                ).fetchone()
                if not row or not row["enabled"]:
                    self._text(404, "媒体库未启用或已删除")
                    return
                extension = posixpath.splitext(rel_path)[1].lower()
                if extension not in parse_extensions(row["extensions"]):
                    self._text(403, "该文件类型未加入此媒体库")
                    return
                if row["source_type"] == "p115":
                    artifact = conn.execute(
                        "SELECT pickcode FROM artifacts WHERE library_id = ? AND source_rel = ? "
                        "ORDER BY generated_at DESC LIMIT 1",
                        (library_id, rel_path),
                    ).fetchone()
                    pickcode = artifact["pickcode"] if artifact else ""
                    p115_cookies = self.server.service.p115_cookies()
                else:
                    pickcode = ""
                    p115_cookies = ""
                    base_url = normalize_http_url(row["base_url"], "媒体源地址")
                    query = normalize_query(row["query_string"])
                    location = base_url + "/" + urllib.parse.quote(rel_path, safe="/") + query
        except (GenerationError, ValueError):
            self._text(404, "媒体库配置有误")
            return
        except Exception:  # noqa: BLE001
            logger.exception("网关跳转处理异常")
            self._text(500, "网关暂时不可用")
            return

        if row["source_type"] == "p115":
            if not pickcode:
                self._text(404, "该 STRM 尚未关联 115 文件，请重新生成媒体库")
                return
            try:
                location = resolve_p115_download_url(
                    {"source_password": p115_cookies or row["source_password"]},
                    pickcode,
                    self.headers.get("User-Agent") or "",
                )
            except SourceError as exc:
                logger.warning("115 换链失败（媒体库 #%s）：%s", library_id, exc)
                self._text(502, "115 下载链接获取失败，请先在「账号登陆」确认登录或稍后重试")
                return

        self._redirect(location)


def create_gateway_server(config: Config, service: AppService) -> GatewayServer:
    return GatewayServer((config.host, config.gateway_port), GatewayHandler, service, config)
