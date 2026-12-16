from __future__ import annotations

import http.client
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app import p115_store
from app.cloud import SourceError
from app.config import load_config
from app.gateway import GatewayHandler, GatewayServer
from app.service import AppService


class P115GatewayTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-gw-")
        root = Path(self._tmp.name)
        self.config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(root / "config"),
                "STRMBANK_MEDIA_ROOT": str(root / "media"),
                "STRMBANK_LOGO_DIR": str(root / "logo"),
                "STRMBANK_GATEWAY_PORT": "6086",
            }
        )
        self.service = AppService(self.config)
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

        self.library = self.service.create_library(
            {
                "name": "115 电影",
                "source_type": "p115",
                "source_path": "/电影",
                "source_username": "",
                "source_password": "UID=1; CID=2; SEID=3; KID=4",
                "output_dir": str(self.config.media_root / "Movies"),
                "base_url": "",
                "query_string": "",
                "url_mode": "direct",
                "extensions": ".mp4,.mkv",
                "exclude_patterns": "",
                "overwrite": True,
                "delete_orphans": False,
                "enabled": True,
                "interval_minutes": 0,
            }
        )
        self.library_id = self.library["id"]
        self.server = GatewayServer(
            ("127.0.0.1", 0), GatewayHandler, self.service, self.config
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True
        )
        self.thread.start()
        self.addCleanup(self._stop_server)

    def _stop_server(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def _insert_artifact(self, source_rel: str, pickcode: str) -> None:
        output_rel = str(Path(source_rel).with_suffix(".strm"))
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO artifacts (library_id, output_dir, rel_path, source_rel, url, "
                "pickcode, generated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    self.library_id,
                    self.library["output_dir"],
                    output_rel,
                    source_rel,
                    f"http://gateway.test/p/{self.library_id}/{source_rel}",
                    pickcode,
                    "2026-01-01T00:00:00Z",
                ),
            )

    def _request(self, path: str, user_agent: str = "TestPlayer/1.0"):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_address[1], timeout=5
        )
        try:
            connection.request("GET", path, headers={"User-Agent": user_agent})
            response = connection.getresponse()
            body = response.read()
            headers = {key.lower(): value for key, value in response.getheaders()}
            return response.status, headers, body
        finally:
            connection.close()

    def test_p115_library_is_forced_to_gateway_and_hides_cookie(self) -> None:
        self.assertEqual(self.library["source_type"], "p115")
        self.assertEqual(self.library["url_mode"], "gateway")
        self.assertEqual(self.library["source_path"], "/电影")
        self.assertNotIn("source_password", self.library)
        self.assertTrue(self.library["source_password_set"])

    def test_direct_pickcode_url_redirects_to_fresh_download_link(self) -> None:
        calls = []

        def fake_resolve(library, pickcode, user_agent):
            calls.append((library, pickcode, user_agent))
            return f"https://cdn.115.test/{pickcode}?fresh=1"

        with patch(
            "app.gateway.resolve_p115_download_url", side_effect=fake_resolve
        ), patch.object(
            self.service,
            "p115_cookies",
            return_value="UID=1; CID=2; SEID=3; KID=4",
        ):
            status, headers, _ = self._request(
                "/d/abchrb6gnrw0hhh80.mkv?/Movie.mkv"
            )
        self.assertEqual(status, 302)
        self.assertEqual(
            headers["location"], "https://cdn.115.test/abchrb6gnrw0hhh80?fresh=1"
        )
        self.assertEqual(calls[0][1], "abchrb6gnrw0hhh80")
        self.assertEqual(calls[0][2], "TestPlayer/1.0")

    def test_gateway_redirects_with_freshly_resolved_url(self) -> None:
        self._insert_artifact("电影/一号.mp4", "pc-001")
        calls = []

        def fake_resolve(library, pickcode, user_agent):
            calls.append((library, pickcode, user_agent))
            return f"https://cdn.115.test/{pickcode}?fresh=1"

        with patch("app.gateway.resolve_p115_download_url", side_effect=fake_resolve):
            status, headers, _ = self._request(
                f"/p/{self.library_id}/%E7%94%B5%E5%BD%B1/%E4%B8%80%E5%8F%B7.mp4"
            )
        self.assertEqual(status, 302)
        self.assertEqual(headers["location"], "https://cdn.115.test/pc-001?fresh=1")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], "pc-001")
        self.assertEqual(calls[0][2], "TestPlayer/1.0")
        self.assertEqual(calls[0][0], {"source_password": "UID=1; CID=2; SEID=3; KID=4"})

    def test_gateway_prefers_logged_in_115_account_cookie(self) -> None:
        self._insert_artifact("电影/一号.mp4", "pc-001")
        p115_store.save_account(
            self.config.config_dir,
            {
                "version": 1,
                "cookies": "UID=99; CID=account; SEID=account; KID=account",
                "app": "android",
                "profile": {"user_id": "99", "user_name": "账号"},
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        )
        calls = []

        def fake_resolve(library, pickcode, user_agent):
            calls.append((library, pickcode, user_agent))
            return "https://cdn.115.test/account"

        with patch("app.gateway.resolve_p115_download_url", side_effect=fake_resolve):
            status, _, _ = self._request(
                f"/p/{self.library_id}/%E7%94%B5%E5%BD%B1/%E4%B8%80%E5%8F%B7.mp4"
            )
        self.assertEqual(status, 302)
        self.assertEqual(
            calls[0][0],
            {"source_password": "UID=99; CID=account; SEID=account; KID=account"},
        )

    def test_missing_pickcode_and_resolver_error(self) -> None:
        with patch("app.gateway.resolve_p115_download_url") as resolver:
            status, _, _ = self._request(f"/p/{self.library_id}/%E7%94%B5%E5%BD%B1/missing.mp4")
        self.assertEqual(status, 404)
        resolver.assert_not_called()

        self._insert_artifact("电影/bad.mp4", "pc-bad")
        with patch(
            "app.gateway.resolve_p115_download_url",
            side_effect=SourceError("cookie expired"),
        ):
            status, _, _ = self._request(f"/p/{self.library_id}/%E7%94%B5%E5%BD%B1/bad.mp4")
        self.assertEqual(status, 502)

    def test_disabled_library_returns_404(self) -> None:
        self._insert_artifact("电影/一号.mp4", "pc-001")
        with self.service.db() as conn:
            conn.execute("UPDATE libraries SET enabled = 0 WHERE id = ?", (self.library_id,))
        with patch("app.gateway.resolve_p115_download_url") as resolver:
            status, _, _ = self._request(f"/p/{self.library_id}/%E7%94%B5%E5%BD%B1/%E4%B8%80%E5%8F%B7.mp4")
        self.assertEqual(status, 404)
        resolver.assert_not_called()

    def test_standalone_media_sync_gateway_redirects(self) -> None:
        self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(self.config.media_root / "Sync"),
                "extensions": ".mp4,.mkv",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO media_sync_entries (file_id, source_rel, output_rel, "
                "kind, pickcode, sha1, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    "v-sync",
                    "电影/同步.mp4",
                    "电影/同步.strm",
                    "video",
                    "pc-sync",
                    "sha",
                    "2026-01-01T00:00:00Z",
                ),
            )
        p115_store.save_account(
            self.config.config_dir,
            {
                "version": 1,
                "cookies": "UID=99; CID=account; SEID=account; KID=account",
                "app": "android",
                "profile": {"user_id": "99", "user_name": "账号"},
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        )
        calls = []

        def fake_resolve(credentials, pickcode, user_agent):
            calls.append((credentials, pickcode, user_agent))
            return "https://cdn.115.test/sync?fresh=1"

        with patch("app.gateway.resolve_p115_download_url", side_effect=fake_resolve):
            status, headers, _ = self._request(
                "/s/%E7%94%B5%E5%BD%B1/%E5%90%8C%E6%AD%A5.mp4"
            )
        self.assertEqual(status, 302)
        self.assertEqual(headers["location"], "https://cdn.115.test/sync?fresh=1")
        self.assertEqual(calls[0][0], {"source_password": "UID=99; CID=account; SEID=account; KID=account"})
        self.assertEqual(calls[0][1], "pc-sync")


if __name__ == "__main__":
    unittest.main()
