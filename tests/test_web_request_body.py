import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app.config import load_config
from app.service import AppService
from app.web import WebHandler, WebServer


class WebRequestBodyTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-web-body-")
        root = Path(self._tmp.name)
        config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(root / "config"),
                "STRMBANK_MEDIA_ROOT": str(root / "media"),
                "STRMBANK_LOGO_DIR": str(root / "logo"),
            }
        )
        self.service = AppService(config)
        self.server = WebServer(("127.0.0.1", 0), WebHandler, self.service, config)
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True
        )
        self.thread.start()
        self.addCleanup(self.thread.join, 2)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

    def test_unread_post_body_does_not_corrupt_next_request(self) -> None:
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=5
        )
        self.addCleanup(connection.close)

        def request(method, path, body=None, headers=None):
            headers = dict(headers or {})
            if body is not None:
                headers.setdefault("Content-Type", "application/json")
            connection.request(method, path, body, headers)
            response = connection.getresponse()
            return response, response.read()

        setup_response, setup_body = request(
            "POST",
            "/api/setup",
            json.dumps(
                {"username": "bodyadmin", "password": "BodyTest-12345"}
            ),
        )
        self.assertEqual(setup_response.status, 201)
        cookie = str(setup_response.getheader("Set-Cookie") or "").split(";", 1)[0]
        csrf = json.loads(setup_body)["csrf"]
        qr = {
            "session_id": "a" * 32,
            "qr_link": "https://openapi.alipan.com/oauth/qrcode/" + "a" * 30,
            "qr_image": "",
            "status": "waiting",
            "message": "请使用阿里云盘 App 扫码登录",
        }
        with (
            patch.object(
                self.service, "start_aliyun_qr_login", return_value=qr
            ),
            patch.object(
                self.service,
                "poll_aliyun_qr_login",
                return_value={"status": "waiting", "message": "等待扫码"},
            ),
        ):
            create_response, _ = request(
                "POST",
                "/api/aliyun/qrcode",
                "{}",
                {"Cookie": cookie, "X-CSRF-Token": csrf},
            )
            self.assertEqual(create_response.status, 201)
            poll_response, poll_body = request(
                "GET",
                f"/api/aliyun/qrcode/{qr['session_id']}",
                headers={"Cookie": cookie},
            )
        self.assertEqual(poll_response.status, 200, poll_body.decode("utf-8", "replace"))
        self.assertEqual(json.loads(poll_body)["status"], "waiting")
