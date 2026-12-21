from __future__ import annotations

import base64
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener, urlopen

from tests.fake_sources import FakeOpenList

PROJECT_ROOT = Path(__file__).resolve().parent.parent
TEST_PASSWORD = "Str0ngPass!23"
NEW_PASSWORD = "N3wPassw0rd!"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class ServerProcess:
    def __init__(
        self,
        admin_password: str = TEST_PASSWORD,
        admin_username: str = "admin",
        gateway_public_url: str | None = None,
    ):
        self.web_port = free_port()
        self.gateway_port = free_port()
        self.base_url = f"http://127.0.0.1:{self.web_port}"
        self.gateway_url = f"http://127.0.0.1:{self.gateway_port}"
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-it-")
        self.root = Path(self._tmp.name)
        self.config_dir = self.root / "config"
        self.media_root = self.root / "media"
        self.logo_dir = self.root / "logo"
        self.log_path = self.root / "server.log"
        self._admin_password = admin_password
        self._admin_username = admin_username
        self._gateway_public_url = (
            self.gateway_url if gateway_public_url is None else gateway_public_url
        )
        self.process: subprocess.Popen | None = None

    def env(self) -> dict:
        env = os.environ.copy()
        env.update(
            {
                "STRMBANK_CONFIG_DIR": str(self.config_dir),
                "STRMBANK_MEDIA_ROOT": str(self.media_root),
                "STRMBANK_LOGO_DIR": str(self.logo_dir),
                "STRMBANK_HOST": "127.0.0.1",
                "STRMBANK_WEB_PORT": str(self.web_port),
                "STRMBANK_GATEWAY_PORT": str(self.gateway_port),
                "STRMBANK_ADMIN_USERNAME": self._admin_username,
                "STRMBANK_ADMIN_PASSWORD": self._admin_password,
                "STRMBANK_GATEWAY_PUBLIC_URL": self._gateway_public_url,
                "STRMBANK_LOG_LEVEL": "INFO",
                "PYTHONUNBUFFERED": "1",
                "PYTHONIOENCODING": "utf-8",
                "PYTHONUTF8": "1",
            }
        )
        return env

    def start(self) -> None:
        log_file = self.log_path.open("w", encoding="utf-8")
        try:
            self.process = subprocess.Popen(
                [sys.executable, "-m", "app.main"],
                cwd=str(PROJECT_ROOT),
                env=self.env(),
                stdout=log_file,
                stderr=subprocess.STDOUT,
            )
        finally:
            log_file.close()
        deadline = time.time() + 20
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise AssertionError(f"服务提前退出：\n{self.logs()}")
            try:
                with urlopen(f"{self.base_url}/healthz", timeout=1) as response:
                    if response.status == 200:
                        with urlopen(f"{self.gateway_url}/healthz", timeout=1) as gateway_response:
                            if gateway_response.status == 200:
                                return
            except Exception:
                time.sleep(0.15)
        raise AssertionError(f"服务启动超时：\n{self.logs()}")

    def logs(self) -> str:
        try:
            return self.log_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return ""

    def stop(self) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        try:
            self._tmp.cleanup()
        except OSError:
            pass


@contextmanager
def running_server(**kwargs):
    server = ServerProcess(**kwargs)
    try:
        server.start()
        yield server
    finally:
        server.stop()


class ApiClient:
    def __init__(self, base_url: str):
        self.base_url = base_url
        self.jar = CookieJar()
        self.opener = build_opener(HTTPCookieProcessor(self.jar))
        self.csrf: str | None = None

    def call(
        self,
        method: str,
        path: str,
        body: dict | None = None,
        *,
        csrf: bool = True,
        headers: dict[str, str] | None = None,
    ):
        request_headers = {"Accept": "application/json"}
        if headers:
            request_headers.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        if csrf and self.csrf and method not in {"GET", "HEAD"}:
            request_headers["X-CSRF-Token"] = self.csrf
        request = Request(
            self.base_url + path, data=data, headers=request_headers, method=method
        )
        try:
            response = self.opener.open(request, timeout=15)
            status = response.status
            raw = response.read()
            response_headers = response.headers
        except HTTPError as error:
            status = error.code
            raw = error.read()
            response_headers = error.headers
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else None
        except (UnicodeDecodeError, json.JSONDecodeError):
            payload = None
        return status, payload, response_headers, raw

    def login(self, username: str, password: str) -> tuple[int, dict | None]:
        status, payload, _, _ = self.call(
            "POST", "/api/login", {"username": username, "password": password}, csrf=False
        )
        if status == 200 and payload:
            self.csrf = payload["csrf"]
        return status, payload


def wait_for_run(client: ApiClient, run_id: int, timeout: float = 20.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, payload, _, _ = client.call("GET", f"/api/runs/{run_id}")
        if status != 200:
            raise AssertionError(f"读取任务失败：HTTP {status} {payload}")
        run = payload["run"]
        if run["status"] != "running":
            # The worker updates the run row just before releasing run_lock.
            time.sleep(0.15)
            return run
        time.sleep(0.08)
    raise AssertionError(f"任务 #{run_id} 超时未完成")


def gateway_request(server: ServerProcess, raw_path: str) -> tuple[int, dict, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", server.gateway_port, timeout=5)
    try:
        connection.request("GET", raw_path)
        response = connection.getresponse()
        body = response.read()
        return response.status, {key.lower(): value for key, value in response.getheaders()}, body
    finally:
        connection.close()


class IntegrationTests(unittest.TestCase):
    def test_index_versions_frontend_assets(self) -> None:
        with running_server() as server:
            with urlopen(server.base_url + "/", timeout=10) as response:
                html = response.read().decode("utf-8")
                cache_control = str(response.headers.get("Cache-Control") or "")
            self.assertRegex(html, r"/static/app\.[a-f0-9]{12}\.js")
            self.assertRegex(html, r"/static/styles\.[a-f0-9]{12}\.css")
            self.assertIn("no-store", cache_control)
            versioned = re.search(r"/static/app\.[a-f0-9]{12}\.js", html)
            self.assertIsNotNone(versioned)
            with urlopen(
                server.base_url + versioned.group(0), timeout=10
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(
                    "immutable", str(response.headers.get("Cache-Control") or "")
                )

    def test_organizer_post_override_handles_put_behind_proxy(self) -> None:
        with running_server() as server:
            client = ApiClient(server.base_url)
            status, _ = client.login("admin", TEST_PASSWORD)
            self.assertEqual(status, 200)
            status, payload, _, _ = client.call(
                "POST",
                "/api/organizer",
                {"rename": {"movie_folder": "{title}.{year}"}},
                headers={"X-HTTP-Method-Override": "PUT"},
            )
            self.assertEqual(status, 200)
            self.assertEqual(
                payload["config"]["rename"]["movie_folder"],
                "{title}.{year}",
            )
            status, _, _, _ = client.call(
                "POST",
                "/api/organizer",
                {"rename": {"movie_folder": "{first_letter}-{title}"}},
            )
            self.assertEqual(status, 200)

    def test_full_admin_library_gateway_and_password_flow(self) -> None:
        with running_server() as server:
            client = ApiClient(server.base_url)

            status, _, _, index = client.call("GET", "/")
            self.assertEqual(status, 200)
            self.assertIn(b"Strmbank", index)
            status, payload, _, _ = client.call("GET", "/api/bootstrap")
            self.assertEqual(status, 200)
            self.assertTrue(payload["initialized"])
            self.assertEqual(payload["site_name"], "影栈")
            status, payload, headers, _ = client.call("GET", "/api/dashboard")
            self.assertEqual(status, 401)
            self.assertIn("text/html", client.call("GET", "/")[2].get("Content-Type", ""))
            self.assertIn("default-src 'self'", client.call("GET", "/")[2].get("Content-Security-Policy", ""))

            status, payload = client.login("admin", "WrongPass1")
            self.assertEqual(status, 401)
            status, payload = client.login("admin", TEST_PASSWORD)
            self.assertEqual(status, 200)
            self.assertEqual(payload["user"]["username"], "admin")
            self.assertTrue(client.csrf)

            # Configuration changes require the session CSRF token.
            source = FakeOpenList(
                [
                    "/Movies/电影 一号.mp4",
                    "/Movies/剧集/S01E01.mkv",
                    "/Movies/notes.txt",
                    "/Gateway/片段/测试 01.mp4",
                ]
            )
            source.start()
            self.addCleanup(source.stop)

            library_payload = {
                "name": "电影与剧集",
                "source_type": "openlist",
                "source_url": source.base_url,
                "source_path": "/Movies",
                "source_username": "",
                "source_password": "test-token",
                "output_dir": str(server.media_root / "Movies"),
                "base_url": "http://media.local:5244/dav/Movies",
                "query_string": "?sign=abc",
                "url_mode": "direct",
                "extensions": ".mp4,.mkv",
                "exclude_patterns": "",
                "overwrite": True,
                "delete_orphans": False,
                "enabled": True,
                "interval_minutes": 0,
            }
            status, payload, _, _ = client.call("POST", "/api/libraries", library_payload, csrf=False)
            self.assertEqual(status, 403)
            self.assertEqual(payload["code"], "csrf_failed")
            status, payload, _, _ = client.call("POST", "/api/libraries", library_payload)
            self.assertEqual(status, 201, payload)
            library = payload["library"]
            self.assertEqual(library["artifact_count"], 0)
            self.assertEqual(library["source_type"], "openlist")
            self.assertEqual(library["source_url"], source.base_url)
            self.assertEqual(library["source_path"], "/Movies")
            self.assertTrue(library["source_password_set"])
            self.assertNotIn("source_password", library)
            library_id = library["id"]

            # The same output directory is rejected for a second library.
            duplicate = dict(library_payload, name="重复输出")
            status, payload, _, _ = client.call("POST", "/api/libraries", duplicate)
            self.assertEqual(status, 409)
            self.assertEqual(payload["code"], "output_conflict")

            status, payload, _, _ = client.call("POST", f"/api/libraries/{library_id}/run", {"dry_run": False})
            self.assertEqual(status, 202, payload)
            run = wait_for_run(client, payload["run_id"])
            self.assertEqual(run["status"], "success", run)
            self.assertEqual(run["total"], 2)
            self.assertEqual(run["created"], 2)
            self.assertEqual(run["failed"], 0)
            output_root = server.media_root / "Movies"
            self.assertEqual(
                (output_root / "电影 一号.strm").read_text(encoding="utf-8"),
                "http://media.local:5244/dav/Movies/"
                "%E7%94%B5%E5%BD%B1%20%E4%B8%80%E5%8F%B7.mp4?sign=abc\n",
            )
            self.assertTrue((output_root / "剧集" / "S01E01.strm").is_file())
            status, payload, _, _ = client.call("GET", "/api/dashboard")
            self.assertEqual(status, 200)
            self.assertEqual(payload["stats"]["artifacts"], 2)
            self.assertEqual(payload["stats"]["libraries"], 1)

            # A dry run reports a new file without writing it.
            source.add_file("/Movies/新片.mp4")
            status, payload, _, _ = client.call("POST", f"/api/libraries/{library_id}/run", {"dry_run": True})
            self.assertEqual(status, 202)
            preview = wait_for_run(client, payload["run_id"])
            self.assertEqual(preview["status"], "success")
            self.assertTrue(preview["dry_run"])
            self.assertEqual(preview["created"], 1)
            self.assertFalse((output_root / "新片.strm").exists())
            status, payload, _, _ = client.call("GET", f"/api/libraries/{library_id}")
            self.assertEqual(payload["library"]["artifact_count"], 2)
            self.assertEqual(payload["library"]["last_status"], "success")

            # Gateway-mode library: encoded .strm URL plus a 302 to the configured origin.
            gateway_payload = {
                "name": "网关媒体库",
                "source_type": "openlist",
                "source_url": source.base_url,
                "source_path": "/Gateway",
                "source_username": "",
                "source_password": "test-token",
                "output_dir": str(server.media_root / "Gateway"),
                "base_url": "http://media.example.test/dav",
                "query_string": "?token=xyz",
                "url_mode": "gateway",
                "extensions": ".mp4",
                "exclude_patterns": "",
                "overwrite": True,
                "delete_orphans": False,
                "enabled": True,
                "interval_minutes": 0,
            }
            status, payload, _, _ = client.call("POST", "/api/libraries", gateway_payload)
            self.assertEqual(status, 201, payload)
            gateway_library = payload["library"]
            gateway_id = gateway_library["id"]
            status, payload, _, _ = client.call("POST", f"/api/libraries/{gateway_id}/run", {"dry_run": False})
            self.assertEqual(status, 202)
            gateway_run = wait_for_run(client, payload["run_id"])
            self.assertEqual(gateway_run["status"], "success", gateway_run)
            strm_file = server.media_root / "Gateway" / "片段" / "测试 01.strm"
            gateway_link = strm_file.read_text(encoding="utf-8").strip()
            self.assertTrue(gateway_link.startswith(f"{server.gateway_url}/p/{gateway_id}/"))
            self.assertNotIn("token=xyz", gateway_link)
            parsed = urlsplit(gateway_link)

            status, headers, _ = gateway_request(server, parsed.path)
            self.assertEqual(status, 302)
            self.assertEqual(
                headers.get("location"),
                "http://media.example.test/dav/"
                "%E7%89%87%E6%AE%B5/%E6%B5%8B%E8%AF%95%2001.mp4?token=xyz",
            )

            status, _, _ = gateway_request(server, f"/p/{gateway_id}/..%2Fsecret.mp4")
            self.assertEqual(status, 400)
            status, _, _ = gateway_request(server, f"/p/{gateway_id}/readme.txt")
            self.assertEqual(status, 403)
            status, _, _ = gateway_request(server, "/p/99999/anything.mp4")
            self.assertEqual(status, 404)

            status, payload, _, _ = client.call("PUT", f"/api/libraries/{gateway_id}", {"enabled": False})
            self.assertEqual(status, 200, payload)
            self.assertTrue(payload["library"]["source_password_set"])
            status, _, _ = gateway_request(server, parsed.path)
            self.assertEqual(status, 404)

            # Site settings and an empty gateway value round-trip.
            status, payload, _, _ = client.call(
                "PUT",
                "/api/settings",
                {"site_name": "我的影栈", "gateway_public_url": server.gateway_url},
            )
            self.assertEqual(status, 200, payload)
            self.assertEqual(payload["settings"]["site_name"], "我的影栈")
            self.assertEqual(payload["settings"]["gateway_public_url"], server.gateway_url)
            self.assertEqual(
            set(payload["settings"]["paths"]), {"config", "media", "database", "logs"}
            )
            status, payload, _, _ = client.call("GET", "/api/backups")
            self.assertEqual(status, 404)

            # Custom logo upload, serving, type checks and reset.
            png_bytes = b"\x89PNG\r\n\x1a\n" + b"strmbank-logo-fixture"
            status, payload, _, _ = client.call(
                "POST",
                "/api/logo",
                {
                    "data_url": "data:image/png;base64,"
                    + base64.b64encode(png_bytes).decode("ascii")
                },
            )
            self.assertEqual(status, 200, payload)
            logo_url = payload["settings"]["logo_url"]
            self.assertTrue(logo_url.startswith("/logo/logo-"))
            status, _, headers, served = client.call("GET", logo_url)
            self.assertEqual(status, 200)
            self.assertEqual(headers.get("Content-Type"), "image/png")
            self.assertEqual(served, png_bytes)
            status, payload, _, _ = client.call(
                "POST",
                "/api/logo",
                {
                    "data_url": "data:image/svg+xml;base64,"
                    + base64.b64encode(b"<svg></svg>").decode("ascii")
                },
            )
            self.assertEqual(status, 400)
            status, payload, _, _ = client.call("DELETE", "/api/logo")
            self.assertEqual(status, 200, payload)
            self.assertIsNone(payload["settings"]["logo_url"])
            status, _, _, _ = client.call("GET", logo_url)
            self.assertEqual(status, 404)

            # Password changes invalidate the old password and issue a fresh CSRF token.
            old_csrf = client.csrf
            status, payload, _, _ = client.call(
                "POST",
                "/api/settings/password",
                {"current_password": TEST_PASSWORD, "new_password": NEW_PASSWORD},
            )
            self.assertEqual(status, 200, payload)
            self.assertNotEqual(payload["csrf"], old_csrf)
            client.csrf = payload["csrf"]
            status, payload, _, _ = client.call("GET", "/api/me")
            self.assertEqual(status, 200)
            other = ApiClient(server.base_url)
            self.assertEqual(other.login("admin", TEST_PASSWORD)[0], 401)
            self.assertEqual(other.login("admin", NEW_PASSWORD)[0], 200)

            status, _, _, _ = client.call("POST", "/api/logout", {})
            self.assertEqual(status, 200)
            status, payload, _, _ = client.call("GET", "/api/me")
            self.assertEqual(status, 401)

            server_logs = server.logs()
            self.assertIn("已根据环境变量创建首次管理员", server_logs)

    def test_first_run_setup_wizard_and_duplicate_setup_rejection(self) -> None:
        with running_server(admin_password="", gateway_public_url="") as server:
            client = ApiClient(server.base_url)
            status, payload, _, _ = client.call("GET", "/api/bootstrap")
            self.assertEqual(status, 200)
            self.assertFalse(payload["initialized"])
            self.assertEqual(payload["site_name"], "影栈")

            status, payload, _, _ = client.call("GET", "/api/dashboard")
            self.assertEqual(status, 401)
            status, payload, _, _ = client.call(
                "POST",
                "/api/setup",
                {"username": "curator", "password": "short"},
                csrf=False,
            )
            self.assertEqual(status, 400)
            status, payload, headers, _ = client.call(
                "POST",
                "/api/setup",
                {
                    "username": "curator",
                    "password": "Curator123!",
                },
                csrf=False,
            )
            self.assertEqual(status, 201, payload)
            self.assertEqual(payload["user"]["username"], "curator")
            self.assertEqual(payload["settings"]["site_name"], "影栈")
            self.assertEqual(payload["settings"]["gateway_public_url"], server.gateway_url)
            self.assertIn("strmbank_session=", headers.get("Set-Cookie", ""))
            self.assertIn("HttpOnly", headers.get("Set-Cookie", ""))
            client.csrf = payload["csrf"]
            status, payload, _, _ = client.call("GET", "/api/me")
            self.assertEqual(status, 200)
            self.assertEqual(payload["user"]["username"], "curator")
            status, payload, _, _ = client.call(
                "POST",
                "/api/setup",
                {"username": "other", "password": "OtherPass123"},
                csrf=False,
            )
            self.assertEqual(status, 409)
            status, payload, _, _ = client.call("GET", "/api/bootstrap")
            self.assertTrue(payload["initialized"])
            self.assertEqual(payload["site_name"], "影栈")
            status, _ = client.login("curator", "Curator123!")
            self.assertEqual(status, 200)

    def test_p115_account_api_initial_state_and_validation(self) -> None:
        with running_server() as server:
            client = ApiClient(server.base_url)
            status, _ = client.login("admin", TEST_PASSWORD)
            self.assertEqual(status, 200)

            status, payload, _, _ = client.call("GET", "/api/p115/account")
            self.assertEqual(status, 200)
            account = payload["account"]
            self.assertFalse(account["logged_in"])
            self.assertIn("android", [device["key"] for device in account["devices"]])
            self.assertNotIn("cookies", payload)

            status, payload, _, _ = client.call(
                "POST", "/api/p115/qrcode", {"app": "not-a-device"}
            )
            self.assertEqual(status, 400)
            status, payload, _, _ = client.call(
                "GET", "/api/p115/qrcode/" + "0" * 32
            )
            self.assertEqual(status, 404)
            status, payload, _, _ = client.call("POST", "/api/p115/refresh", {})
            self.assertEqual(status, 409)
            status, payload, _, _ = client.call("GET", "/api/p115/devices")
            self.assertEqual(status, 409)
            status, payload, _, _ = client.call(
                "POST", "/api/p115/devices/logout", {"ssoent": "F1"}
            )
            self.assertEqual(status, 409)
            status, payload, _, _ = client.call("GET", "/api/sync")
            self.assertEqual(status, 200)
            self.assertIn("config", payload)
            self.assertIn("state", payload)
            self.assertFalse(payload["config"]["saved"])
            status, payload, _, _ = client.call(
                "POST", "/api/sync/run", {"mode": "unknown"}
            )
            self.assertEqual(status, 400)
            status, payload, _, _ = client.call("GET", "/api/libraries")
            self.assertEqual(status, 200)
            self.assertFalse(payload["p115_logged_in"])

    def test_aliyun_account_api_initial_state(self) -> None:
        with running_server() as server:
            client = ApiClient(server.base_url)
            status, _ = client.login("admin", TEST_PASSWORD)
            self.assertEqual(status, 200)
            status, payload, _, _ = client.call("GET", "/api/aliyun/account")
            self.assertEqual(status, 200)
            self.assertFalse(payload["logged_in"])
            self.assertIsNone(payload["account"])


if __name__ == "__main__":
    unittest.main()
