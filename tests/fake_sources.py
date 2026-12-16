from __future__ import annotations

import base64
import json
import threading
import xml.etree.ElementTree as ET
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit


class _QuietHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # noqa: A003
        return

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class FakeOpenList:
    def __init__(
        self,
        files: list[str] | None = None,
        *,
        token: str = "test-token",
        username: str = "openlist-user",
        password: str = "openlist-pass",
    ):
        self.files = set(files or [])
        self.token = token
        self.username = username
        self.password = password
        self.login_token = "login-issued-token"
        self.requests: list[dict] = []
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        outer = self

        class Handler(_QuietHandler):
            def do_POST(self):  # noqa: N802
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    body = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    body = {}
                path = urlsplit(self.path).path
                outer.requests.append(
                    {
                        "path": path,
                        "authorization": self.headers.get("Authorization") or "",
                    }
                )
                if path == "/api/auth/login":
                    if (
                        body.get("username") == outer.username
                        and body.get("password") == outer.password
                    ):
                        payload = {"code": 200, "message": "success", "data": {"token": outer.login_token}}
                    else:
                        payload = {"code": 401, "message": "password is incorrect", "data": None}
                elif path == "/api/fs/list":
                    auth = self.headers.get("Authorization") or ""
                    if auth not in {outer.token, outer.login_token}:
                        payload = {"code": 401, "message": "token is invalid", "data": None}
                    else:
                        payload = outer._list_payload(
                            str(body.get("path") or "/"),
                            int(body.get("page") or 1),
                            int(body.get("per_page") or 0),
                        )
                else:
                    payload = {"code": 404, "message": "not found", "data": None}
                self._send(
                    200,
                    json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8",
                )

        self._handler = Handler

    def _entries(self, path: str) -> list[dict]:
        normalized = "/" + path.strip("/") if path.strip("/") else "/"
        prefix = "/" if normalized == "/" else normalized.rstrip("/") + "/"
        directories: set[str] = set()
        files: list[str] = []
        for full in sorted(self.files):
            if not full.startswith(prefix):
                continue
            rest = full[len(prefix):]
            if "/" in rest:
                directories.add(rest.split("/", 1)[0])
            else:
                files.append(rest)
        entries = [{"name": name, "is_dir": True, "size": 0} for name in sorted(directories)]
        entries += [{"name": name, "is_dir": False, "size": 1} for name in files]
        return entries

    def _list_payload(self, path: str, page: int, per_page: int) -> dict:
        entries = self._entries(path)
        total = len(entries)
        if per_page <= 0:
            content = entries
            has_more = False
            pages_total = 1 if total else 0
        else:
            start = max(0, (max(1, page) - 1) * per_page)
            content = entries[start:start + per_page]
            has_more = start + per_page < total
            pages_total = (total + per_page - 1) // per_page
        return {
            "code": 200,
            "message": "success",
            "data": {
                "content": content,
                "total": total,
                "page": page,
                "per_page": per_page,
                "has_more": has_more,
                "pages_total": pages_total,
            },
        }

    def add_file(self, path: str) -> None:
        self.files.add(path)

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=3)


class FakeWebDAV:
    def __init__(
        self,
        files: list[str] | None = None,
        *,
        base_path: str = "/dav",
        username: str = "dav-user",
        password: str = "dav-pass",
    ):
        self.files = set(files or [])
        self.base_path = base_path.rstrip("/")
        self.username = username
        self.password = password
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        outer = self
        expected = "Basic " + base64.b64encode(
            f"{username}:{password}".encode("utf-8")
        ).decode("ascii")

        class Handler(_QuietHandler):
            def do_PROPFIND(self):  # noqa: N802
                if (self.headers.get("Authorization") or "") != expected:
                    self._send(401, b"auth required", "text/plain; charset=utf-8")
                    return
                raw_path = unquote(urlsplit(self.path).path)
                base = outer.base_path
                if not raw_path.startswith(base):
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                rest = raw_path[len(base):].strip("/")
                remote = "/" + rest if rest else "/"
                if remote != "/" and not any(
                    full.startswith(remote + "/") for full in outer.files
                ):
                    self._send(404, b"not found", "text/plain; charset=utf-8")
                    return
                prefix = "/" if remote == "/" else remote + "/"
                directories: set[str] = set()
                files: list[str] = []
                for full in sorted(outer.files):
                    if not full.startswith(prefix):
                        continue
                    child = full[len(prefix):]
                    if "/" in child:
                        directories.add(child.split("/", 1)[0])
                    else:
                        files.append(child)
                namespace = "DAV:"
                ET.register_namespace("D", namespace)
                multistatus = ET.Element(f"{{{namespace}}}multistatus")

                def add_response(href_path: str, is_dir: bool) -> None:
                    response = ET.SubElement(multistatus, f"{{{namespace}}}response")
                    href = ET.SubElement(response, f"{{{namespace}}}href")
                    href.text = href_path
                    propstat = ET.SubElement(response, f"{{{namespace}}}propstat")
                    prop = ET.SubElement(propstat, f"{{{namespace}}}prop")
                    resource = ET.SubElement(prop, f"{{{namespace}}}resourcetype")
                    if is_dir:
                        ET.SubElement(resource, f"{{{namespace}}}collection")
                    status = ET.SubElement(propstat, f"{{{namespace}}}status")
                    status.text = "HTTP/1.1 200 OK"

                add_response(quote(raw_path.rstrip("/") + "/", safe="/"), True)
                for name in sorted(directories):
                    child = f"{remote.rstrip('/')}/{name}/" if remote != "/" else f"/{name}/"
                    add_response(quote(base + child, safe="/"), True)
                for name in files:
                    child = f"{remote.rstrip('/')}/{name}" if remote != "/" else f"/{name}"
                    add_response(quote(base + child, safe="/"), False)
                body = ET.tostring(multistatus, encoding="utf-8", xml_declaration=True)
                self._send(207, body, "application/xml; charset=utf-8")

        self._handler = Handler

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address[:2]
        return f"http://{host}:{port}{self.base_path}"

    def start(self) -> None:
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler)
        self.server.daemon_threads = True
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        if self.thread:
            self.thread.join(timeout=3)
