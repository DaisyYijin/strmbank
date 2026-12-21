from __future__ import annotations

import tempfile
import unittest
import sqlite3
from pathlib import Path
from unittest.mock import patch

from app.config import load_config
from app.service import AppService, ServiceError, _set_meta
from app.web import auto_gateway_url


class FakeOpener:
    def __init__(self, body: bytes = b'{"images": {}}', status: int = 200):
        self.request = None
        self.body = body
        self.status = status

    def open(self, request, timeout=0):
        self.request = request
        body = self.body
        status = self.status

        class Response:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, limit=-1):
                return body

        response = Response()
        response.status = status
        return response


class SettingsServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-settings-")
        root = Path(self._tmp.name)
        self.config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(root / "config"),
                "STRMBANK_MEDIA_ROOT": str(root / "media"),
                "STRMBANK_LOGO_DIR": str(root / "logo"),
                "STRMBANK_ADMIN_USERNAME": "admin",
                "STRMBANK_ADMIN_PASSWORD": "Passw0rd123",
            }
        )
        self.service = AppService(self.config)
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

    def test_settings_store_tmdb_proxy_and_strm_domain(self) -> None:
        result = self.service.update_settings(
            {
                "tmdb_api_key": "tmdb-test-key",
                "tmdb_base_url": "https://tmdb.example.com/3",
                "tmdb_image_url": "https://images.example.com",
                "tmdb_language": "ja-JP",
                "project_proxy": "http://127.0.0.1:7890",
                "gateway_public_url": "https://strm.example.com",
                "strm_format": "pick_code",
                "strm_keep_ext": "false",
                "strm_exist": "skip",
                "emby_url": "http://emby.local:8096",
                "emby_api_key": "emby-key",
            }
        )
        self.assertEqual(result["tmdb_api_key"], "tmdb-test-key")
        self.assertEqual(result["tmdb_base_url"], "https://tmdb.example.com")
        self.assertEqual(result["tmdb_image_url"], "https://images.example.com")
        self.assertEqual(result["tmdb_language"], "ja-JP")
        self.assertEqual(result["project_proxy"], "http://127.0.0.1:7890")
        self.assertEqual(result["gateway_public_url"], "https://strm.example.com")
        self.assertEqual(result["strm_format"], "pick_code")
        self.assertEqual(result["strm_keep_ext"], "false")
        self.assertEqual(result["strm_exist"], "skip")
        self.assertEqual(result["emby_url"], "http://emby.local:8096")
        self.assertEqual(result["emby_api_key"], "emby-key")
        self.service.remember_gateway_url("http://127.0.0.1:6086")
        self.assertEqual(
            self.service.get_settings()["gateway_public_url"],
            "https://strm.example.com",
        )

        partial = self.service.update_settings({"site_name": "测试影栈"})
        self.assertEqual(partial["tmdb_api_key"], "tmdb-test-key")
        self.assertEqual(partial["tmdb_language"], "ja-JP")
        self.assertEqual(partial["strm_format"], "pick_code")
        self.assertEqual(partial["project_proxy"], "http://127.0.0.1:7890")
        with self.assertRaises(ServiceError):
            self.service.update_settings({"project_proxy": "not-a-url"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"gateway_public_url": "not-a-url"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"tmdb_base_url": "not-a-url"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"tmdb_image_url": "not-a-url"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"tmdb_language": "bad language!"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"strm_format": "legacy"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"strm_keep_ext": "maybe"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"strm_exist": "delete"})
        with self.assertRaises(ServiceError):
            self.service.update_settings({"emby_url": "not-a-url"})

    def test_default_media_directory_is_media_root(self) -> None:
        settings = self.service.get_settings()
        self.assertEqual(settings["tmdb_base_url"], "https://api.themoviedb.org")
        self.assertEqual(settings["tmdb_image_url"], "https://image.tmdb.org")
        self.assertEqual(
            self.service.get_sync_config()["output_dir"],
            str(self.config.media_root.resolve()),
        )

    def test_metatube_settings_store_and_validate(self) -> None:
        defaults = self.service.get_settings()
        self.assertFalse(defaults["metatube_enabled"])
        self.assertEqual(defaults["metatube_server"], "")
        saved = self.service.update_settings(
            {
                "metatube_enabled": "true",
                "metatube_server": "http://metatube.local:8080/v1",
                "metatube_token": "meta-token",
            }
        )
        self.assertTrue(saved["metatube_enabled"])
        self.assertEqual(saved["metatube_server"], "http://metatube.local:8080")
        self.assertEqual(saved["metatube_token"], "meta-token")
        disabled_without_server = self.service.update_settings({"metatube_server": ""})
        self.assertFalse(disabled_without_server["metatube_enabled"])
        self.service.update_settings(
            {"metatube_enabled": "true", "metatube_server": "http://metatube.local:8080"}
        )
        with self.assertRaises(ServiceError):
            self.service.update_settings({"metatube_server": "not-a-url"})
        with self.assertRaises(ServiceError):
            self.service.update_settings(
                {"metatube_enabled": "true", "metatube_server": ""}
            )
        disabled = self.service.update_settings({"metatube_enabled": "false"})
        self.assertFalse(disabled["metatube_enabled"])
        self.assertEqual(disabled["metatube_server"], "http://metatube.local:8080")

    def test_auto_gateway_infers_mapped_host_port(self) -> None:
        self.assertEqual(
            auto_gateway_url(
                "103.115.42.98:16060", 6060, 6086, "http"
            ),
            "http://103.115.42.98:16086",
        )
        self.assertEqual(
            auto_gateway_url(
                "103.115.42.98:16060",
                6060,
                6086,
                "http",
                infer_mapped_port=False,
            ),
            "http://103.115.42.98:6086",
        )

    def test_remember_gateway_updates_legacy_auto_value_only(self) -> None:
        with self.service.db() as conn:
            _set_meta(conn, "gateway_public_url", "http://103.115.42.98:6086")
            conn.execute(
                "DELETE FROM meta WHERE key = 'gateway_public_url_source'"
            )
        self.service.remember_gateway_url(
            "http://103.115.42.98:16086",
            "http://103.115.42.98:6086",
        )
        self.assertEqual(
            self.service.get_settings()["gateway_public_url"],
            "http://103.115.42.98:16086",
        )
        self.service.update_settings(
            {"gateway_public_url": "https://strm.example.com"}
        )
        self.service.remember_gateway_url(
            "http://103.115.42.98:16086",
            "http://103.115.42.98:6086",
        )
        self.assertEqual(
            self.service.get_settings()["gateway_public_url"],
            "https://strm.example.com",
        )

    def test_unused_default_sync_output_migrates_to_media_root(self) -> None:
        media_root = self.config.media_root.resolve()
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO media_sync_config (id, source_path, output_dir, "
                "extensions, image_extensions, data_extensions, updated_at) "
                "VALUES (1, '/电影', ?, '.mp4', '', '', '2026-01-01T00:00:00Z')",
                (str(media_root / "Sync"),),
            )
        self.service._migrate_default_sync_output()
        self.assertEqual(
            self.service.get_sync_config()["output_dir"], str(media_root)
        )

    def test_admin_credentials_change_username_and_password(self) -> None:
        session = self.service.create_session()
        username = self.service.update_admin_credentials(
            "Passw0rd123", "manager", ""
        )
        self.assertEqual(username, "manager")
        self.assertIsNone(self.service.get_session(session["token"]))
        with self.assertRaises(ServiceError):
            self.service.login("admin", "Passw0rd123", "192.0.2.1")
        self.assertEqual(
            self.service.login("manager", "Passw0rd123", "192.0.2.1")["username"],
            "manager",
        )

        self.service.update_admin_credentials(
            "Passw0rd123", "manager", "NewPassw0rd456"
        )
        with self.assertRaises(ServiceError):
            self.service.login("manager", "Passw0rd123", "192.0.2.2")
        self.assertEqual(
            self.service.login("manager", "NewPassw0rd456", "192.0.2.2")["username"],
            "manager",
        )
        with self.assertRaises(ServiceError):
            self.service.update_admin_credentials("wrong", "manager", "")
        with self.assertRaises(ServiceError):
            self.service.update_admin_credentials("NewPassw0rd456", "x", "")

    def test_tmdb_connection_uses_key_and_proxy(self) -> None:
        fake_opener = FakeOpener()
        with patch(
            "app.service.urllib.request.build_opener",
            return_value=fake_opener,
        ):
            result = self.service.test_tmdb_connection(
                {
                    "tmdb_api_key": "tmdb-test-key",
                    "tmdb_base_url": "https://tmdb.example.com/3",
                    "tmdb_language": "ja-JP",
                    "project_proxy": "http://127.0.0.1:7890",
                }
            )
        self.assertTrue(result["ok"])
        self.assertTrue(
            fake_opener.request.full_url.startswith(
                "https://tmdb.example.com/3/configuration?"
            )
        )
        self.assertIn("api_key=tmdb-test-key", fake_opener.request.full_url)
        self.assertEqual(fake_opener.request.get_header("Accept-language"), "ja-JP")
        with self.assertRaises(ServiceError):
            self.service.test_tmdb_connection({"tmdb_api_key": ""})

    def test_project_proxy_connection(self) -> None:
        fake_opener = FakeOpener()
        with patch(
            "app.service.urllib.request.build_opener",
            return_value=fake_opener,
        ):
            result = self.service.test_project_proxy(
                {"project_proxy": "http://127.0.0.1:7890"}
            )
        self.assertTrue(result["ok"])
        self.assertIn("/configuration", fake_opener.request.full_url)
        with self.assertRaises(ServiceError):
            self.service.test_project_proxy({"project_proxy": ""})

    def test_emby_connection(self) -> None:
        fake_opener = FakeOpener(b'{"ServerName": "Home Emby"}')
        with patch(
            "app.service.urllib.request.build_opener",
            return_value=fake_opener,
        ):
            result = self.service.test_emby_connection(
                {
                    "emby_url": "http://emby.local:8096",
                    "emby_api_key": "emby-key",
                }
            )
        self.assertTrue(result["ok"])
        self.assertIn("Home Emby", result["message"])
        self.assertTrue(
            fake_opener.request.full_url.endswith("/System/Info")
        )
        with self.assertRaises(ServiceError):
            self.service.test_emby_connection({"emby_url": ""})

    def test_database_and_logs_use_separate_directories_and_migrate_legacy_db(self) -> None:
        with tempfile.TemporaryDirectory(prefix="strmbank-paths-") as tmp:
            root = Path(tmp)
            config_dir = root / "config"
            config_dir.mkdir(parents=True)
            legacy = config_dir / "strmbank.db"
            conn = sqlite3.connect(legacy)
            conn.execute("CREATE TABLE legacy_marker (value TEXT)")
            conn.execute("INSERT INTO legacy_marker VALUES ('kept')")
            conn.commit()
            conn.close()
            config = load_config(
                {
                    "STRMBANK_CONFIG_DIR": str(config_dir),
                    "STRMBANK_MEDIA_ROOT": str(root / "media"),
                    "STRMBANK_ADMIN_USERNAME": "admin",
                    "STRMBANK_ADMIN_PASSWORD": "Passw0rd123",
                }
            )
            self.assertEqual(config.db_path, root / "database" / "strmbank.db")
            self.assertEqual(config.logs_dir, root / "logs")
            self.assertNotEqual(config.db_path.parent, config.config_dir)
            self.assertNotEqual(config.logs_dir, config.config_dir)
            service = AppService(config)
            self.addCleanup(service.close)
            self.assertTrue(config.db_path.exists())
            self.assertFalse(legacy.exists())
            with service.db() as migrated:
                row = migrated.execute("SELECT value FROM legacy_marker").fetchone()
            self.assertEqual(row["value"], "kept")
            self.assertTrue(config.logs_dir.is_dir())

    def test_emby_media_info_and_missing_completion(self) -> None:
        self.service.update_settings(
            {"emby_url": "http://emby.local:8096", "emby_api_key": "emby-key"}
        )
        overview = {
            "server": {"name": "Home Emby", "version": "4.8.0"},
            "counts": {"movies": 2, "series": 1, "episodes": 8},
            "libraries": [],
            "total_items": 2,
            "scanned_items": 2,
            "scan_limited": False,
            "complete_items": 1,
            "missing_total": 1,
            "missing_items": [
                {"id": "missing-1", "name": "缺信息剧集", "type": "Series", "missing": ["海报"]}
            ],
        }
        with patch("app.service.emby.inspect_media", return_value=overview):
            info = self.service.get_emby_media_info()
        self.assertTrue(info["configured"])
        self.assertEqual(info["missing_total"], 1)
        with (
            patch("app.service.emby.inspect_media", return_value=overview),
            patch("app.service.emby.refresh_item_metadata", return_value={}) as refresh,
        ):
            result = self.service.complete_emby_media({"action": "fill_missing"})
        self.assertEqual(result["submitted"], 1)
        self.assertEqual(result["failed"], 0)
        refresh.assert_called_once_with(
            "http://emby.local:8096", "emby-key", "missing-1"
        )
        with patch("app.service.emby.refresh_libraries", return_value={}) as refresh_all:
            libraries = self.service.complete_emby_media({"action": "refresh_libraries"})
        self.assertTrue(libraries["ok"])
        refresh_all.assert_called_once_with("http://emby.local:8096", "emby-key")


if __name__ == "__main__":
    unittest.main()
