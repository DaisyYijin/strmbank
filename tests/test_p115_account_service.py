from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import p115_store
from app.config import load_config
from app.db import init_db
from app.service import AppService, ServiceError


class P115AccountServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-p115-")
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
        self.library_payload = {
            "name": "115 电影",
            "source_type": "p115",
            "source_path": "/电影",
            "output_dir": str(self.config.media_root / "Movies"),
            "extensions": ".mp4,.mkv",
        }

    def _start_qr(self):
        return {
            "app": "android",
            "uid": "qr-uid",
            "sign": "qr-sign",
            "time": 1767225600,
            "qrcode": "https://115.com/scan/dg-qr-uid",
            "image": "data:image/svg+xml;base64,AAA",
            "expires_in": 300,
        }

    def test_qr_login_saves_account_and_is_used_by_libraries(self) -> None:
        with self.assertRaises(ServiceError) as context:
            self.service.create_library(self.library_payload)
        self.assertIn("账号登陆", str(context.exception))

        profile = {
            "user_id": "1",
            "user_name": "阿影",
            "avatar": "https://cdn.115.test/avatar.jpg",
            "vip_level": 2,
            "vip_name": "SVIP",
            "vip_expire": 1767225600,
            "vip_forever": False,
            "total_size": 1024 ** 4,
            "used_size": 1024 ** 3,
            "remaining_size": 1024 ** 4 - 1024 ** 3,
        }
        with patch(
            "app.service.p115_auth.create_qr_login", return_value=self._start_qr()
        ), patch(
            "app.service.p115_auth.poll_qr_login",
            side_effect=[
                {"status": "waiting", "message": "waiting"},
                {"status": "scanned", "message": "scanned"},
                {"status": "confirmed", "message": "confirmed"},
            ],
        ), patch(
            "app.service.p115_auth.exchange_qr_login",
            return_value={
                "cookies": "UID=1_A1; CID=cid; SEID=seid; KID=kid",
                "profile": {"user_id": "1", "user_name": "阿影"},
            },
        ), patch(
            "app.service.p115_auth.fetch_profile", return_value=profile
        ):
            started = self.service.start_p115_qr("android")
            self.assertEqual(started["app"], "android")
            self.assertEqual(started["device_label"], "115生活_安卓端")
            self.assertRegex(started["session_id"], r"^[a-f0-9]{32}$")
            session_id = started["session_id"]

            waiting = self.service.poll_p115_qr(session_id)
            self.assertEqual(waiting["status"], "waiting")
            scanned = self.service.poll_p115_qr(session_id)
            self.assertEqual(scanned["status"], "scanned")
            logged_in = self.service.poll_p115_qr(session_id)

        self.assertEqual(logged_in["status"], "logged_in")
        account = logged_in["account"]
        self.assertTrue(account["logged_in"])
        self.assertEqual(account["user_name"], "阿影")
        self.assertEqual(account["avatar"], "https://cdn.115.test/avatar.jpg")
        self.assertEqual(account["vip"]["name"], "SVIP")
        self.assertEqual(account["capacity"]["total_text"], "1.00 TB")
        self.assertEqual(account["capacity"]["used_text"], "1.00 GB")
        self.assertEqual(account["profile_version"], 2)
        self.assertNotIn("cookies", account)
        self.assertNotIn("UID=1_A1", json.dumps(account))
        credential_file = p115_store.account_path(self.config.config_dir)
        self.assertTrue(credential_file.is_file())
        self.assertEqual(
            p115_store.load_account(self.config.config_dir)["cookies"],
            "UID=1_A1; CID=cid; SEID=seid; KID=kid",
        )

        self.assertEqual(
            self.service.p115_cookies(), "UID=1_A1; CID=cid; SEID=seid; KID=kid"
        )
        library = self.service.create_library(self.library_payload)
        self.assertEqual(library["source_type"], "p115")
        self.assertEqual(library["url_mode"], "gateway")
        self.assertFalse(library["source_password_set"])

        with patch(
            "app.service.p115_auth.check_login", return_value=True
        ), patch(
            "app.service.p115_auth.fetch_profile",
            return_value={**profile, "user_name": "新昵称", "total_size": 2 * 1024 ** 4},
        ):
            refreshed = self.service.refresh_p115_account()
        self.assertEqual(refreshed["user_name"], "新昵称")
        self.assertEqual(refreshed["capacity"]["total_text"], "2.00 TB")

        with patch(
            "app.service.p115_auth.check_login", return_value=False
        ):
            with self.assertRaises(ServiceError) as expired_context:
                self.service.refresh_p115_account()
        self.assertEqual(expired_context.exception.code, "p115_session_expired")

        logged_out = self.service.logout_p115_account()
        self.assertFalse(logged_out["logged_in"])
        self.assertEqual(self.service.p115_cookies(), "")
        self.assertFalse(credential_file.exists())
        with self.service.db() as conn:
            row = conn.execute(
                "SELECT source_password FROM libraries WHERE id = ?", (library["id"],)
            ).fetchone()
        self.assertEqual(row["source_password"], "")

    def test_qr_status_can_expire_and_invalid_requests_are_rejected(self) -> None:
        self.assertEqual(self.service.p115_account_state()["logged_in"], False)
        for devices in self.service.p115_account_state()["devices"]:
            self.assertIn("key", devices)
            self.assertIn("label", devices)
        with self.assertRaises(ServiceError):
            self.service.start_p115_qr("not-a-device")
        with self.assertRaises(ServiceError):
            self.service.poll_p115_qr("not-a-session")

        with patch(
            "app.service.p115_auth.create_qr_login", return_value=self._start_qr()
        ), patch("app.service.time.time", side_effect=[1000.0, 1500.0]):
            started = self.service.start_p115_qr("android")
            expired = self.service.poll_p115_qr(started["session_id"])
        self.assertEqual(expired["status"], "expired")

    def test_logout_without_account_is_harmless(self) -> None:
        state = self.service.logout_p115_account()
        self.assertFalse(state["logged_in"])
        self.assertEqual(self.service.p115_cookies(), "")

    def _seed_account(self) -> None:
        p115_store.save_account(
            self.config.config_dir,
            {
                "version": 1,
                "cookies": "UID=1_A1; CID=cid; SEID=seid; KID=kid",
                "app": "android",
                "profile": {"user_id": "1", "user_name": "阿影", "profile_version": 2},
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        )

    def test_old_profile_version_is_preserved_for_auto_refresh(self) -> None:
        p115_store.save_account(
            self.config.config_dir,
            {
                "version": 1,
                "cookies": "UID=1_A1; CID=cid; SEID=seid; KID=kid",
                "app": "android",
                "profile": {"user_id": "1", "user_name": "旧资料", "vip_name": "普通用户"},
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        )
        state = self.service.p115_account_state()
        self.assertEqual(state["profile_version"], 0)

    def test_device_listing_and_logout(self) -> None:
        self._seed_account()
        devices = [
            {
                "ssoent": "F1",
                "device_type": "115生活_安卓端",
                "name": "旧手机",
                "is_current": False,
            },
            {
                "ssoent": "P7",
                "device_type": "115生活_鸿蒙电脑端",
                "name": "当前电脑",
                "is_current": True,
            },
        ]
        with patch(
            "app.service.p115_auth.list_login_devices", return_value=devices
        ) as listing:
            result = self.service.list_p115_devices()
        listing.assert_called_once_with(
            "UID=1_A1; CID=cid; SEID=seid; KID=kid", "android"
        )
        self.assertEqual(result, devices)

        with patch(
            "app.service.p115_auth.list_login_devices", return_value=devices
        ), patch("app.service.p115_auth.logout_login_device") as logout:
            state = self.service.logout_p115_device("F1")
        logout.assert_called_once_with(
            "UID=1_A1; CID=cid; SEID=seid; KID=kid", "F1"
        )
        self.assertTrue(state["logged_in"])
        self.assertTrue(p115_store.account_path(self.config.config_dir).exists())

        with patch(
            "app.service.p115_auth.list_login_devices", return_value=devices
        ), patch("app.service.p115_auth.logout_login_device") as logout:
            state = self.service.logout_p115_device("P7")
        logout.assert_called_once_with(
            "UID=1_A1; CID=cid; SEID=seid; KID=kid", "P7"
        )
        self.assertFalse(state["logged_in"])
        self.assertFalse(p115_store.account_path(self.config.config_dir).exists())

    def test_unexpected_qr_error_is_reported_with_context(self) -> None:
        with patch(
            "app.service.p115_auth.create_qr_login",
            side_effect=PermissionError("cache home is not writable"),
        ):
            with self.assertRaises(ServiceError) as context:
                self.service.start_p115_qr("android")
        self.assertEqual(context.exception.status, 502)
        self.assertIn("cache home is not writable", context.exception.message)

    def test_legacy_database_account_is_migrated_out_of_admin_database(self) -> None:
        with tempfile.TemporaryDirectory(prefix="strmbank-legacy-p115-") as tmp:
            root = Path(tmp)
            config = load_config(
                {
                    "STRMBANK_CONFIG_DIR": str(root / "config"),
                    "STRMBANK_MEDIA_ROOT": str(root / "media"),
                    "STRMBANK_LOGO_DIR": str(root / "logo"),
                }
            )
            init_db(config.db_path)
            import sqlite3

            conn = sqlite3.connect(config.db_path)
            conn.execute(
                "CREATE TABLE p115_account (id INTEGER PRIMARY KEY CHECK (id = 1), "
                "cookies TEXT NOT NULL, app TEXT NOT NULL DEFAULT '', "
                "user_id TEXT NOT NULL DEFAULT '', user_name TEXT NOT NULL DEFAULT '', "
                "avatar TEXT NOT NULL DEFAULT '', vip_level INTEGER NOT NULL DEFAULT 0, "
                "vip_name TEXT NOT NULL DEFAULT '', vip_expire INTEGER NOT NULL DEFAULT 0, "
                "vip_forever INTEGER NOT NULL DEFAULT 0, total_size INTEGER NOT NULL DEFAULT 0, "
                "used_size INTEGER NOT NULL DEFAULT 0, remaining_size INTEGER NOT NULL DEFAULT 0, "
                "profile_json TEXT NOT NULL DEFAULT '{}', created_at TEXT NOT NULL, "
                "updated_at TEXT NOT NULL)"
            )
            conn.execute(
                "INSERT INTO p115_account (id, cookies, app, user_id, user_name, avatar, "
                "vip_level, vip_name, vip_expire, vip_forever, total_size, used_size, "
                "remaining_size, profile_json, created_at, updated_at) "
                "VALUES (1, ?, 'android', '7', '旧账号', 'https://cdn.115.test/old.jpg', 1, "
                "'VIP', 0, 0, 100, 40, 60, '{}', '2026-01-01T00:00:00Z', "
                "'2026-01-01T00:00:00Z')",
                ("UID=7_A1; CID=old; SEID=old; KID=old",),
            )
            conn.commit()
            conn.close()

            service = AppService(config)
            try:
                state = service.p115_account_state()
                self.assertTrue(state["logged_in"])
                self.assertEqual(state["user_name"], "旧账号")
                self.assertEqual(state["capacity"]["total"], 100)
                self.assertTrue(p115_store.account_path(config.config_dir).is_file())
                with service.db() as db:
                    leftover = db.execute(
                        "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                        "AND name = 'p115_account'"
                    ).fetchone()
                self.assertIsNone(leftover)
            finally:
                service.close()


if __name__ == "__main__":
    unittest.main()
