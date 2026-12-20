import tempfile
import threading
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.config import load_config
from app import service as service_module
from app.service import AppService, ServiceError


class SourceHealthConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-source-health-")
        root = Path(self._tmp.name)
        self.service = AppService(
            load_config(
                {
                    "STRMBANK_CONFIG_DIR": str(root / "config"),
                    "STRMBANK_MEDIA_ROOT": str(root / "media"),
                    "STRMBANK_LOGO_DIR": str(root / "logo"),
                }
            )
        )
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

    def test_defaults_are_disabled_for_every_source(self) -> None:
        data = self.service.get_source_health()
        sources = data["sources"]
        self.assertEqual(
            list(sources),
            ["观影", "不太灵影视", "RE0", "颠影", "盘搜", "TG 频道"],
        )
        for name, state in sources.items():
            self.assertFalse(state["enabled"], name)
            self.assertEqual(state["cron"], "0 4 * * *")
            self.assertIsNone(state["last_ok"])
            self.assertEqual(state["last_status"], "")
            self.assertEqual(state["last_run_at"], "")
            self.assertGreater(len(state["cron_next_runs"]), 0)

    def test_update_enables_and_normalizes_cron(self) -> None:
        result = self.service.update_source_health(
            {"source": "RE0", "enabled": True, "cron": "*/30  *  * * *"}
        )
        state = result["sources"]["RE0"]
        self.assertTrue(state["enabled"])
        self.assertEqual(state["cron"], "*/30 * * * *")
        self.assertTrue(state["last_run_at"])
        self.assertEqual(len(state["cron_next_runs"]), 5)

    def test_update_cron_only_keeps_enabled(self) -> None:
        self.service.update_source_health(
            {"source": "TG 频道", "enabled": True, "cron": "0 4 * * *"}
        )
        result = self.service.update_source_health(
            {"source": "TG 频道", "cron": "0 5 * * *"}
        )
        self.assertTrue(result["sources"]["TG 频道"]["enabled"])
        self.assertEqual(result["sources"]["TG 频道"]["cron"], "0 5 * * *")

    def test_config_change_resets_last_run(self) -> None:
        self.service.update_source_health(
            {"source": "RE0", "enabled": True, "cron": "0 4 * * *"}
        )
        stored = self.service._load_source_health()
        stored["RE0"]["last_run_at"] = "2020-01-01T00:00:00+00:00"
        stored["RE0"]["last_ok"] = False
        stored["RE0"]["failure_notified"] = True
        self.service._save_source_health(stored)
        result = self.service.update_source_health(
            {"source": "RE0", "enabled": True, "cron": "0 5 * * *"}
        )
        state = result["sources"]["RE0"]
        self.assertNotEqual(state["last_run_at"], "2020-01-01T00:00:00+00:00")
        stored_after = self.service._load_source_health()["RE0"]
        self.assertTrue(stored_after["failure_notified"])

    def test_invalid_source_or_cron_is_rejected(self) -> None:
        with self.assertRaises(ServiceError):
            self.service.update_source_health({"source": "不存在"})
        with self.assertRaises(ServiceError):
            self.service.update_source_health(
                {"source": "RE0", "cron": "not a cron"}
            )
        with self.assertRaises(ServiceError):
            self.service.update_source_health(
                {"source": "RE0", "enabled": True, "cron": ""}
            )

    def test_source_locks_are_shared_with_checkins(self) -> None:
        self.assertIs(
            self.service._checkin_locks["re0"],
            self.service._source_operation_locks["RE0"],
        )
        self.assertIs(
            self.service._checkin_locks["dian"],
            self.service._source_operation_locks["颠影"],
        )

    def test_manual_login_success_updates_source_health(self) -> None:
        self.service.update_source_health(
            {"source": "RE0", "enabled": True, "cron": "0 4 * * *"}
        )
        stored = self.service._load_source_health()
        stored["RE0"].update(
            {
                "last_ok": False,
                "last_status": "error",
                "last_message": "登录失败",
                "failure_notified": True,
            }
        )
        self.service._save_source_health(stored)
        with patch.object(
            self.service,
            "_test_subscription_provider_impl",
            return_value={"ok": True, "message": "RE0 登录通过"},
        ):
            result = self.service.test_subscription_provider({"name": "RE0"})
        self.assertTrue(result["ok"])
        state = self.service.get_source_health()["sources"]["RE0"]
        self.assertTrue(state["last_ok"])
        self.assertEqual(state["last_status"], "ok")
        self.assertEqual(state["last_message"], "手动登录验证通过")
        stored_after = self.service._load_source_health()["RE0"]
        self.assertFalse(stored_after["failure_notified"])
        self.assertTrue(stored_after["enabled"])
        self.assertEqual(stored_after["cron"], "0 4 * * *")

    def test_manual_login_failure_keeps_source_health(self) -> None:
        self.service.update_source_health(
            {"source": "RE0", "enabled": True, "cron": "0 4 * * *"}
        )
        stored = self.service._load_source_health()
        stored["RE0"].update(
            {
                "last_ok": False,
                "last_status": "error",
                "last_message": "原异常",
                "failure_notified": True,
                "last_run_at": "2020-01-01T00:00:00+00:00",
            }
        )
        self.service._save_source_health(stored)
        with patch.object(
            self.service,
            "_test_subscription_provider_impl",
            return_value={"ok": False, "message": "仍然失败"},
        ):
            result = self.service.test_subscription_provider({"name": "RE0"})
        self.assertFalse(result["ok"])
        state = self.service._load_source_health()["RE0"]
        self.assertEqual(state["last_message"], "原异常")
        self.assertEqual(state["last_run_at"], "2020-01-01T00:00:00+00:00")
        self.assertTrue(state["failure_notified"])

    def test_manual_success_preserves_health_config(self) -> None:
        self.service.update_source_health(
            {"source": "TG 频道", "enabled": True, "cron": "*/15 * * * *"}
        )
        self.service._note_source_health_manual_success("TG 频道")
        state = self.service._load_source_health()["TG 频道"]
        self.assertTrue(state["enabled"])
        self.assertEqual(state["cron"], "*/15 * * * *")
        self.assertTrue(state["last_ok"])

    def _enable_health(self, name: str, cron: str = "0 4 * * *") -> None:
        self.service.update_source_health(
            {"source": name, "enabled": True, "cron": cron}
        )

    def _enable_provider(self, name: str) -> None:
        self.service.update_subscription_settings(
            {"providers": {name: {"enabled": True}}}
        )

    def test_probe_reuses_source_tests_for_four_sources(self) -> None:
        for name in ("盘搜", "TG 频道", "RE0", "颠影"):
            with patch.object(
                self.service,
                "_test_subscription_provider_impl",
                return_value={"ok": True, "message": "ok"},
            ) as tested:
                result = self.service._probe_source_health(name, {"enabled": True})
            self.assertEqual(result["status"], "ok")
            tested.assert_called_once_with({"name": name})

    def test_probe_maps_login_required_to_warning(self) -> None:
        with patch.object(
            self.service,
            "_test_subscription_provider_impl",
            return_value={"ok": False, "message": "需要人机验证"},
        ):
            result = self.service._probe_source_health("RE0", {"enabled": True})
        self.assertEqual(result["status"], "warning")
        with patch.object(
            self.service,
            "_test_subscription_provider_impl",
            return_value={"ok": False, "message": "连接失败"},
        ):
            result = self.service._probe_source_health("盘搜", {"enabled": True})
        self.assertEqual(result["status"], "error")

    def test_probe_guanying_uses_saved_session_only(self) -> None:
        with (
            patch.object(self.service, "_guanying_browser_config", return_value={}),
        ):
            result = self.service._probe_source_health("观影", {"enabled": True})
        self.assertEqual(result["status"], "warning")
        with (
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service, "_load_guanying_browser_session", return_value={}
            ),
        ):
            result = self.service._probe_source_health("观影", {"enabled": True})
        self.assertEqual(result["status"], "warning")
        with (
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service,
                "_load_guanying_browser_session",
                return_value={"cookies": []},
            ),
            patch(
                "app.service.guanying_browser_lookup",
                return_value={"ok": True, "found": False},
            ) as lookup,
            patch.object(self.service, "_mark_provider_logged_in") as mark,
        ):
            result = self.service._probe_source_health(
                "观影", {"enabled": True, "base_url": "https://gy.example"}
            )
        self.assertEqual(result["status"], "ok")
        lookup.assert_called_once()
        mark.assert_called_once_with("观影")

    def test_probe_guanying_session_expired_is_warning(self) -> None:
        with (
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service,
                "_load_guanying_browser_session",
                return_value={"cookies": []},
            ),
            patch(
                "app.service.guanying_browser_lookup",
                return_value={"ok": False, "session_expired": True},
            ),
        ):
            result = self.service._probe_source_health("观影", {"enabled": True})
        self.assertEqual(result["status"], "warning")

    def test_probe_mukaku_requires_token_and_maps_errors(self) -> None:
        with patch.object(self.service, "_test_subscription_provider_impl") as tested:
            result = self.service._probe_source_health("不太灵影视", {"enabled": True})
        self.assertEqual(result["status"], "warning")
        tested.assert_not_called()
        with (
            patch(
                "app.service.search_source",
                return_value={"status": "ok", "message": "ok", "items": []},
            ) as searched,
            patch.object(self.service, "_mark_provider_logged_in") as mark,
        ):
            result = self.service._probe_source_health(
                "不太灵影视", {"enabled": True, "token": "tok"}
            )
        self.assertEqual(result["status"], "ok")
        searched.assert_called_once()
        mark.assert_called_once_with("不太灵影视")
        with patch(
            "app.service.search_source",
            return_value={"status": "error", "message": "Token 已失效", "items": []},
        ):
            result = self.service._probe_source_health(
                "不太灵影视", {"enabled": True, "token": "tok"}
            )
        self.assertEqual(result["status"], "warning")

    def test_source_health_due_and_catch_up(self) -> None:
        name = "RE0"
        self._enable_health(name)
        self._enable_provider(name)
        local_tz = datetime.now().astimezone().tzinfo
        stored = self.service._load_source_health()
        stored[name]["last_run_at"] = (
            datetime(2026, 12, 20, 3, 0, tzinfo=local_tz)
            .astimezone(timezone.utc)
            .isoformat()
        )
        self.service._save_source_health(stored)
        before = datetime(2026, 12, 20, 3, 59, tzinfo=local_tz)
        after = datetime(2026, 12, 20, 4, 1, tzinfo=local_tz)
        self.assertNotIn(name, self.service._source_health_due(before))
        self.assertIn(name, self.service._source_health_due(after))
        old = self.service._source_health_due(
            datetime(2026, 12, 22, 5, 0, tzinfo=local_tz)
        )
        self.assertIn(name, old)

    def test_source_health_disabled_or_source_disabled_is_not_due(self) -> None:
        local_tz = datetime.now().astimezone().tzinfo
        now = datetime(2026, 12, 20, 4, 1, tzinfo=local_tz)
        self.service.update_subscription_settings(
            {"providers": {"RE0": {"enabled": False}}}
        )
        self._enable_health("RE0")
        self.assertNotIn("RE0", self.service._source_health_due(now))
        stored = self.service._load_source_health()
        stored["RE0"]["last_run_at"] = (
            datetime(2026, 12, 20, 3, 0, tzinfo=local_tz)
            .astimezone(timezone.utc)
            .isoformat()
        )
        self.service._save_source_health(stored)
        self._enable_provider("RE0")
        self.service.update_subscription_settings(
            {"providers": {"RE0": {"enabled": True}}}
        )
        self.assertIn("RE0", self.service._source_health_due(now))

    def test_source_health_run_notifies_once_and_recovers(self) -> None:
        self._enable_health("RE0")
        self._enable_provider("RE0")
        stored = self.service._load_source_health()
        stored["RE0"]["last_ok"] = None
        self.service._save_source_health(stored)
        with (
            patch.object(
                self.service,
                "_probe_source_health",
                return_value={"ok": False, "status": "error", "message": "站点失败"},
            ),
            patch.object(self.service, "notify_event") as notify,
            patch.object(self.service, "add_log"),
        ):
            self.service._run_source_health_check("RE0")
            state = self.service._load_source_health()["RE0"]
            self.assertFalse(state["last_ok"])
            self.assertEqual(state["last_status"], "error")
            self.assertTrue(state["failure_notified"])
            notify.assert_called_once()
            self.service._run_source_health_check("RE0")
            self.assertEqual(notify.call_count, 1)
        with (
            patch.object(
                self.service,
                "_probe_source_health",
                return_value={"ok": True, "status": "ok", "message": "正常"},
            ),
            patch.object(self.service, "notify_event") as notify,
            patch.object(self.service, "add_log"),
        ):
            self.service._run_source_health_check("RE0")
        state = self.service._load_source_health()["RE0"]
        self.assertTrue(state["last_ok"])
        self.assertFalse(state["failure_notified"])
        notify.assert_not_called()

    def test_source_health_tick_starts_one_worker(self) -> None:
        class ImmediateThread:
            def __init__(self, target=None, **kwargs):
                self.target = target

            def start(self):
                self.target()

        with (
            patch.object(
                self.service, "_source_health_due", return_value=["RE0"]
            ),
            patch(
                "app.service.threading.Thread", side_effect=ImmediateThread
            ) as thread,
            patch.object(
                self.service, "_run_source_health_check"
            ) as run,
        ):
            self.service._source_health_tick()
        thread.assert_called_once()
        run.assert_called_once_with("RE0")

    def test_source_health_first_run_is_not_immediate(self) -> None:
        self._enable_health("RE0")
        self._enable_provider("RE0")
        stored = self.service._load_source_health()
        stored["RE0"]["last_run_at"] = ""
        self.service._save_source_health(stored)
        local_tz = datetime.now().astimezone().tzinfo
        due = self.service._source_health_due(
            datetime(2026, 12, 20, 4, 1, tzinfo=local_tz)
        )
        self.assertNotIn("RE0", due)
        self.assertTrue(self.service._load_source_health()["RE0"]["last_run_at"])

    def test_manual_source_test_serializes_same_source(self) -> None:
        active = 0
        max_active = 0
        lock = threading.Lock()

        def fake_test(payload):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return {"ok": True, "message": "ok"}

        threads = []
        with patch.object(
            self.service, "_test_subscription_provider_impl", side_effect=fake_test
        ):
            for _ in range(2):
                thread = threading.Thread(
                    target=self.service.test_subscription_provider,
                    args=({"name": "RE0"},),
                )
                threads.append(thread)
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(max_active, 1)

    def test_captcha_login_success_clears_health_failure(self) -> None:
        self._enable_health("不太灵影视")
        stored = self.service._load_source_health()
        stored["不太灵影视"].update(
            {
                "last_ok": False,
                "last_status": "warning",
                "last_message": "需要验证码",
                "failure_notified": True,
            }
        )
        self.service._save_source_health(stored)
        with self.service._subscription_captcha_lock:
            self.service._subscription_captcha_sessions["captcha-test"] = {
                "mode": "mukaku",
                "created_at": time.time(),
            }
        with patch.object(
            self.service,
            "_verify_guanying_captcha_impl",
            return_value={"ok": True, "message": "登录通过"},
        ):
            result = self.service.verify_guanying_captcha(
                {"captcha_id": "captcha-test"}
            )
        self.assertTrue(result["ok"])
        state = self.service.get_source_health()["sources"]["不太灵影视"]
        self.assertTrue(state["last_ok"])
        self.assertEqual(state["last_status"], "ok")

    def test_captcha_start_success_clears_health_failure(self) -> None:
        self._enable_health("观影")
        stored = self.service._load_source_health()
        stored["观影"].update(
            {
                "last_ok": False,
                "last_status": "warning",
                "last_message": "需要登录",
                "failure_notified": True,
            }
        )
        self.service._save_source_health(stored)
        with patch.object(
            self.service,
            "_start_guanying_captcha_impl",
            return_value={"ok": True, "message": "登录通过"},
        ):
            result = self.service.start_guanying_captcha({})
        self.assertTrue(result["ok"])
        state = self.service.get_source_health()["sources"]["观影"]
        self.assertTrue(state["last_ok"])
        self.assertEqual(state["last_status"], "ok")

    def test_subscription_settings_writes_are_serialized(self) -> None:
        active = 0
        max_active = 0
        lock = threading.Lock()
        original = service_module._set_meta

        def slow_set_meta(conn, key, value):
            nonlocal active, max_active
            if key == "subscription_provider_settings":
                with lock:
                    active += 1
                    max_active = max(max_active, active)
                time.sleep(0.05)
                original(conn, key, value)
                with lock:
                    active -= 1
            else:
                original(conn, key, value)

        threads = [
            threading.Thread(
                target=self.service._mark_provider_logged_in, args=("RE0",)
            )
            for _ in range(2)
        ]
        with patch.object(service_module, "_set_meta", side_effect=slow_set_meta):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(max_active, 1)

    def test_auto_unlock_path_uses_source_lock(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "RE0": {
                        "enabled": True,
                        "base_url": "https://re0.example",
                        "username": "u",
                        "password": "p",
                    }
                }
            }
        )
        active = 0
        max_active = 0
        lock = threading.Lock()

        def slow_unlock(*args, **kwargs):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return {"ok": True, "url": "https://example.com"}

        with (
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch("app.service.re0_browser_unlock", side_effect=slow_unlock),
        ):
            threads = [
                threading.Thread(
                    target=self.service._unlock_item_from_source,
                    args=("RE0", {"url": "https://example.com"}),
                )
                for _ in range(2)
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(max_active, 1)

    def test_captcha_start_serializes_same_source(self) -> None:
        active = 0
        max_active = 0
        lock = threading.Lock()

        def slow_start(payload):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return {"ok": False, "need_captcha": True}

        threads = [
            threading.Thread(
                target=self.service.start_guanying_captcha, args=({},)
            )
            for _ in range(2)
        ]
        with patch.object(
            self.service, "_start_guanying_captcha_impl", side_effect=slow_start
        ):
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(max_active, 1)

    def test_probe_treats_http_401_and_403_as_warning(self) -> None:
        for code in ("401", "403"):
            with patch(
                "app.service.search_source",
                return_value={
                    "status": "error",
                    "message": f"不太灵影视搜索返回 HTTP {code}",
                },
            ):
                result = self.service._probe_source_health(
                    "不太灵影视", {"enabled": True, "token": "tok"}
                )
            self.assertEqual(result["status"], "warning")

    def test_source_health_tick_runs_one_source_per_tick(self) -> None:
        class ImmediateThread:
            def __init__(self, target=None, **kwargs):
                self.target = target

            def start(self):
                self.target()

        self._enable_health("RE0")
        self._enable_health("颠影")
        stored = self.service._load_source_health()
        stored["RE0"]["last_run_at"] = ""
        stored["颠影"]["last_run_at"] = ""
        self.service._save_source_health(stored)
        with (
            patch.object(
                self.service,
                "_source_health_due",
                return_value=["RE0", "颠影"],
            ),
            patch(
                "app.service.threading.Thread", side_effect=ImmediateThread
            ),
            patch.object(
                self.service, "_run_source_health_check"
            ) as run,
        ):
            self.service._source_health_tick()
        run.assert_called_once_with("RE0")
        stored = self.service._load_source_health()
        self.assertTrue(stored["RE0"]["last_run_at"])
        self.assertEqual(stored["颠影"]["last_run_at"], "")
