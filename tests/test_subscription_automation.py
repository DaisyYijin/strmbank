import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.config import load_config
from app.service import AppService, ServiceError


class SubscriptionAutomationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-subscription-")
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
        self.local_tz = datetime.now().astimezone().tzinfo
        self.today = datetime.now().astimezone().date()

    def _automation(self, **updates) -> dict:
        self.service.update_subscription_automation_settings(updates)
        return self.service.get_subscription_automation_settings()

    def _add(self, media_type: str, tmdb_id: str, title: str) -> dict:
        self.service.add_subscription(
            {
                "media_type": media_type,
                "tmdb_id": tmdb_id,
                "title": title,
                "year": "2026",
                "overview": "测试简介",
            }
        )
        items = self.service.get_subscriptions()["items"]
        return next(item for item in items if item["id"] == f"{media_type}-{tmdb_id}")

    def _local_midnight(self, day) -> datetime:
        return datetime.combine(day, datetime.min.time(), tzinfo=self.local_tz).astimezone(
            timezone.utc
        )

    def test_round_limits_due_subscriptions_and_stores_state(self) -> None:
        first = self._add("movie", "101", "第一部")
        self._add("movie", "102", "第二部")
        automation = self._automation(
            check={"enabled": True},
            limits={"max_subscriptions": 1, "resource_delay_seconds": 0},
        )
        now = datetime.now(timezone.utc)
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={
                    "sources": [
                        {"name": "盘搜", "enabled": True, "status": "empty", "items": []}
                    ]
                },
            ) as detail,
        ):
            self.service._subscription_check_round(automation)
        self.assertEqual(detail.call_count, 1)
        stored = self.service.get_subscriptions()["items"]
        checked = [
            item
            for item in stored
            if item.get("last_check_at")
        ]
        self.assertEqual(len(checked), 1)
        self.assertEqual(checked[0]["id"], first["id"])
        self.assertEqual(checked[0]["last_check_result"], "empty")
        self.assertEqual(checked[0]["last_check_message"], "没有找到资源")
        self.assertTrue(checked[0]["last_check_at"])
        states = self.service._load_subscription_states()
        self.assertIn(first["id"], states)
        self.assertTrue(states[first["id"]]["next_check_at"])
        self.assertGreaterEqual(
            datetime.fromisoformat(states[first["id"]]["next_check_at"]), now
        )

    def test_tv_after_air_gate_waits_three_hours(self) -> None:
        local_now = datetime.now().astimezone().replace(
            hour=1, minute=0, second=0, microsecond=0
        )
        now = local_now.astimezone(timezone.utc)
        detail = {"last_episode_to_air": {"air_date": local_now.date().isoformat()}}
        automation = self._automation(check={"after_air_hours": 3})
        gate = self.service._subscription_start_gate(
            {"media_type": "tv"}, detail, automation, now
        )
        expected = self._local_midnight(local_now.date()) + timedelta(hours=3)
        self.assertEqual(gate, expected)
        subscription = {
            "id": "tv-1",
            "media_type": "tv",
            "tmdb_id": "1",
            "title": "测试剧",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value=detail),
            patch.object(self.service, "get_subscription_detail") as source_search,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, now, 10
            )
        self.assertEqual(used, 0)
        self.assertEqual(state["last_result"], "waiting")
        self.assertEqual(state["next_check_at"], expected.isoformat())
        source_search.assert_not_called()

    def test_movie_start_modes(self) -> None:
        digital = self.today + timedelta(days=5)
        theatrical = self.today - timedelta(days=10)
        detail = {
            "release_date": theatrical.isoformat(),
            "release_dates": {
                "results": [
                    {
                        "release_dates": [
                            {"type": 3, "release_date": theatrical.isoformat()},
                            {"type": 4, "release_date": digital.isoformat() + "T00:00:00.000Z"},
                        ]
                    }
                ]
            },
        }
        now = datetime.now(timezone.utc)
        for mode, expected_day in (
            ("digital", digital),
            ("theater45", theatrical + timedelta(days=45)),
        ):
            automation = self._automation(check={"movie_start": mode})
            gate = self.service._subscription_start_gate(
                {"media_type": "movie"}, detail, automation, now
            )
            self.assertEqual(gate, self._local_midnight(expected_day))
        automation = self._automation(check={"movie_start": "now"})
        self.assertIsNone(
            self.service._subscription_start_gate(
                {"media_type": "movie"}, detail, automation, now
            )
        )

    def test_new_resources_notify_once(self) -> None:
        subscription = self._add("movie", "201", "测试电影")
        automation = self._automation(
            check={"enabled": True},
            filters={"exclude_words": "CAM"},
            notify={"events": ["new_resources"]},
            limits={"resource_delay_seconds": 0},
        )
        sources = [
            {
                "name": "盘搜",
                "enabled": True,
                "status": "ok",
                "items": [
                    {
                        "title": "测试电影 4K 中字",
                        "url": "https://115.com/s/demo",
                        "source": "盘搜",
                        "type": "115",
                        "size": "20 GB",
                    },
                    {
                        "title": "测试电影 CAM",
                        "url": "https://115.com/s/bad",
                        "source": "盘搜",
                        "type": "115",
                        "size": "2 GB",
                    },
                ]
            }
        ]
        now = datetime.now(timezone.utc)
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": sources},
            ),
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, now, 10
            )
            self.assertEqual(used, 1)
            self.assertEqual(state["last_result"], "ok")
            self.assertEqual(state["seen_urls"], ["https://115.com/s/demo"])
            self.assertEqual(notify.call_count, 1)
            self.assertIn("订阅有新资源", notify.call_args.args[0])
            self.assertIn("测试电影 4K 中字", notify.call_args.args[1])
            self.service._check_subscription_once(
                subscription, state, automation, now + timedelta(hours=1), 10
            )
            self.assertEqual(notify.call_count, 1)

    def test_long_not_found_notifies_once(self) -> None:
        subscription = self._add("tv", "301", "测试剧集")
        automation = self._automation(
            check={"enabled": True},
            notify={"events": ["long_not_found"]},
            limits={"resource_delay_seconds": 0},
        )
        now = datetime.now(timezone.utc)
        state = {"missing_since": (now - timedelta(days=8)).isoformat()}
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={
                    "sources": [
                        {"name": "盘搜", "enabled": True, "status": "empty", "items": []}
                    ]
                },
            ),
            patch.object(self.service, "notify_event") as notify,
        ):
            updated, used = self.service._check_subscription_once(
                subscription, state, automation, now, 10
            )
            self.assertEqual(used, 0)
            self.assertEqual(updated["last_result"], "empty")
            self.assertTrue(updated["notified_missing"])
            self.assertEqual(notify.call_count, 1)
            self.assertIn("长期找不到", notify.call_args.args[0])
            self.service._check_subscription_once(
                subscription, updated, automation, now + timedelta(hours=1), 10
            )
            self.assertEqual(notify.call_count, 1)

    def test_new_old_intervals_and_custom(self) -> None:
        now = datetime.now(timezone.utc)
        subscription = {"media_type": "tv", "tmdb_id": "1"}
        recent = {"last_episode_to_air": {"air_date": self.today.isoformat()}}
        older = {
            "last_episode_to_air": {
                "air_date": (self.today - timedelta(days=10)).isoformat()
            }
        }
        automation = self._automation()
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, recent, automation, now
            ),
            60,
        )
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, older, automation, now
            ),
            720,
        )
        custom = self._automation(
            check={
                "cadence": "custom",
                "new_interval_minutes": 15,
                "old_interval_minutes": 120,
            }
        )
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, recent, custom, now
            ),
            15,
        )
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, older, custom, now
            ),
            120,
        )
        movie = {"media_type": "movie", "tmdb_id": "1"}
        movie_recent = {"release_date": self.today.isoformat()}
        self.assertEqual(
            self.service._subscription_interval_minutes(
                movie, movie_recent, automation, now
            ),
            60,
        )
        movie_old = {
            "release_date": (self.today - timedelta(days=60)).isoformat()
        }
        self.assertEqual(
            self.service._subscription_interval_minutes(
                movie, movie_old, automation, now
            ),
            720,
        )

    def test_round_skips_subscription_not_due(self) -> None:
        subscription = self._add("movie", "631", "未到期电影")
        automation = self._automation(
            check={"enabled": True}, limits={"resource_delay_seconds": 0}
        )
        self.service._save_subscription_state(
            subscription["id"],
            {"next_check_at": (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()},
        )
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(self.service, "get_subscription_detail") as detail,
        ):
            self.service._subscription_check_round(automation)
        detail.assert_not_called()

    def test_round_ignores_seen_resources_for_budget(self) -> None:
        first = self._add("movie", "611", "已见电影")
        second = self._add("movie", "612", "新资源电影")
        automation = self._automation(
            check={"enabled": True},
            notify={"events": ["new_resources"]},
            limits={"max_resources": 1, "resource_delay_seconds": 0},
        )
        self.service._save_subscription_state(
            first["id"], {"seen_urls": ["https://115.com/s/seen"]}
        )

        def fake_detail(payload):
            item = (
                {
                    "title": "已见 4K",
                    "url": "https://115.com/s/seen",
                    "source": "盘搜",
                    "type": "115",
                }
                if payload.get("id") == first["id"]
                else {
                    "title": "新 4K",
                    "url": "https://115.com/s/new",
                    "source": "盘搜",
                    "type": "115",
                }
            )
            return {"sources": [{"name": "盘搜", "status": "ok", "items": [item]}]}

        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service, "get_subscription_detail", side_effect=fake_detail
            ) as detail,
            patch.object(self.service, "notify_event") as notify,
        ):
            self.service._subscription_check_round(automation)
        self.assertEqual(detail.call_count, 2)
        self.assertEqual(notify.call_count, 1)
        self.assertIn("新资源电影", notify.call_args.args[0])
        states = self.service._load_subscription_states()
        self.assertIn("https://115.com/s/seen", states[first["id"]]["seen_urls"])
        self.assertIn("https://115.com/s/new", states[second["id"]]["seen_urls"])

    def test_budget_dedupes_before_taking_new_resources(self) -> None:
        subscription = self._add("movie", "601", "预算电影")
        automation = self._automation(
            check={"enabled": True},
            notify={"events": ["new_resources"]},
            filters={"exclude_words": ""},
            limits={"resource_delay_seconds": 0},
        )
        sources = [
            {
                "name": "盘搜",
                "status": "ok",
                "items": [
                    {
                        "title": f"资源 {index}",
                        "url": f"u{index}",
                        "source": "盘搜",
                        "type": "115",
                    }
                    for index in (1, 2, 3)
                ],
            }
        ]
        now = datetime.now(timezone.utc)
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": sources},
            ),
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, now, 2
            )
            self.assertEqual(used, 2)
            self.assertEqual(state["seen_urls"], ["u1", "u2"])
            state, used = self.service._check_subscription_once(
                subscription, state, automation, now + timedelta(hours=1), 2
            )
            self.assertEqual(used, 1)
            self.assertEqual(set(state["seen_urls"]), {"u1", "u2", "u3"})
            self.assertEqual(notify.call_count, 2)

    def test_round_records_error_and_retries_later(self) -> None:
        subscription = self._add("movie", "651", "出错电影")
        automation = self._automation(
            check={"enabled": True}, limits={"resource_delay_seconds": 0}
        )
        now = datetime.now(timezone.utc)
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                side_effect=RuntimeError("来源异常"),
            ),
        ):
            self.service._subscription_check_round(automation)
        state = self.service._load_subscription_states()[subscription["id"]]
        self.assertEqual(state["last_result"], "error")
        self.assertIn("来源异常", state["last_message"])
        next_check = datetime.fromisoformat(state["next_check_at"])
        self.assertGreaterEqual(next_check, now + timedelta(minutes=59))

    def test_round_does_not_overlap(self) -> None:
        self._add("movie", "641", "重叠电影")
        automation = self._automation(
            check={"enabled": True}, limits={"resource_delay_seconds": 0}
        )
        self.service._subscription_check_lock.acquire()
        try:
            with patch.object(self.service, "get_subscription_detail") as detail:
                self.service._subscription_check_round(automation)
            detail.assert_not_called()
        finally:
            self.service._subscription_check_lock.release()

    def test_round_sleeps_between_subscriptions(self) -> None:
        self._add("movie", "671", "间隔一")
        self._add("movie", "672", "间隔二")
        automation = self._automation(
            check={"enabled": True}, limits={"resource_delay_seconds": 3}
        )
        empty = [{"name": "盘搜", "status": "empty", "items": []}]
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": empty},
            ),
            patch("app.service.time.sleep") as sleep,
        ):
            self.service._subscription_check_round(automation)
        sleep.assert_called_once_with(3)

    def test_new_resources_suppressed_when_event_unchecked(self) -> None:
        subscription = self._add("movie", "681", "不推送电影")
        automation = self._automation(
            check={"enabled": True},
            notify={"events": []},
            filters={"exclude_words": ""},
            limits={"resource_delay_seconds": 0},
        )
        sources = [
            {
                "name": "盘搜",
                "status": "ok",
                "items": [
                    {
                        "title": "资源 4K",
                        "url": "https://115.com/s/x",
                        "source": "盘搜",
                        "type": "115",
                    }
                ],
            }
        ]
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": sources},
            ),
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        self.assertEqual(used, 1)
        self.assertEqual(state["last_result"], "ok")
        self.assertEqual(state["seen_urls"], ["https://115.com/s/x"])
        notify.assert_not_called()

    def test_long_not_found_requires_an_actual_source_search(self) -> None:
        subscription = self._add("movie", "691", "没有来源电影")
        automation = self._automation(
            check={"enabled": True},
            notify={"events": ["long_not_found"]},
            limits={"resource_delay_seconds": 0},
        )
        now = datetime.now(timezone.utc)
        original_missing = (now - timedelta(days=8)).isoformat()
        for status in ("disabled", "error"):
            state = {"missing_since": original_missing}
            with (
                patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
                patch.object(
                    self.service,
                    "get_subscription_detail",
                    return_value={
                        "sources": [{"name": "盘搜", "status": status, "items": []}]
                    },
                ),
                patch.object(self.service, "notify_event") as notify,
            ):
                updated, used = self.service._check_subscription_once(
                    subscription, state, automation, now, 10
                )
            self.assertEqual(used, 0)
            self.assertEqual(updated["last_result"], "error")
            self.assertEqual(updated["missing_since"], original_missing)
            self.assertFalse(updated.get("notified_missing"))
            notify.assert_not_called()

    def test_theater45_movie_uses_new_interval(self) -> None:
        now = datetime.now(timezone.utc)
        subscription = {"media_type": "movie", "tmdb_id": "1"}
        automation = self._automation(check={"movie_start": "theater45"})
        detail = {"release_date": (self.today - timedelta(days=45)).isoformat()}
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, detail, automation, now
            ),
            60,
        )
        automation = self._automation(check={"movie_start": "now"})
        detail = {
            "release_date": (self.today - timedelta(days=60)).isoformat(),
            "release_dates": {
                "results": [
                    {
                        "release_dates": [
                            {
                                "type": 4,
                                "release_date": (self.today - timedelta(days=5)).isoformat(),
                            }
                        ]
                    }
                ]
            },
        }
        self.assertEqual(
            self.service._subscription_interval_minutes(
                subscription, detail, automation, now
            ),
            60,
        )

    def test_tick_does_nothing_when_disabled(self) -> None:
        with patch("app.service.threading.Thread") as thread:
            self.service._subscription_check_tick()
        thread.assert_not_called()
        self._automation(check={"enabled": True})
        with patch("app.service.threading.Thread") as thread:
            self.service._subscription_check_tick()
        thread.assert_called_once()

    def test_new_subscription_notifies_once(self) -> None:
        self._automation(notify={"events": ["new_subscription"]})
        payload = {
            "media_type": "movie",
            "tmdb_id": "401",
            "title": "新订阅电影",
            "year": "2026",
        }
        with patch.object(self.service, "notify_event") as notify:
            self.service.add_subscription(payload)
            self.service.add_subscription(payload)
        self.assertEqual(notify.call_count, 1)
        self.assertIn("新订阅", notify.call_args.args[0])
        self.assertIn("新订阅电影", notify.call_args.args[0])

    def test_manual_transfer_marks_subscription_seen(self) -> None:
        subscription = self._add("movie", "701", "手动转存已见")
        magnet = "magnet:?xt=urn:btih:ABCDEF1234567890ABCDEF1234567890ABCDEF12&dn=demo"
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "submit_transfer_link", return_value="已提交"),
        ):
            self.service.submit_subscription_resource(
                {
                    "url": magnet,
                    "title": "手动转存资源",
                    "subscription_id": subscription["id"],
                }
            )
        states = self.service._load_subscription_states()
        self.assertIn(magnet, states[subscription["id"]]["seen_urls"])

    def _enable_re0(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "RE0": {
                        "enabled": True,
                        "base_url": "https://re0.me",
                        "username": "user",
                        "password": "pass",
                    }
                }
            }
        )

    def test_unlock_requires_115_login(self) -> None:
        self._enable_re0()
        with (
            patch.object(self.service, "p115_cookies", return_value=""),
            patch("app.service.re0_browser_unlock") as unlock,
        ):
            with self.assertRaises(ServiceError):
                self.service.unlock_subscription_resource(
                    {
                        "source": "RE0",
                        "url": "https://re0.me/resource/115/demo",
                        "title": "测试",
                    }
                )
        unlock.assert_not_called()

    def test_unlock_re0_submits_and_marks_seen(self) -> None:
        subscription = self._add("movie", "711", "解锁电影")
        self._enable_re0()
        browser = {
            "ok": True,
            "url": "https://115.com/s/demo",
            "storage_state": {"cookies": []},
        }
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service, "_load_named_browser_session", return_value={}
            ),
            patch.object(self.service, "_save_named_browser_session"),
            patch("app.service.re0_browser_unlock", return_value=browser) as unlock,
            patch.object(self.service, "submit_transfer_link", return_value="已提交") as submit,
        ):
            result = self.service.unlock_subscription_resource(
                {
                    "subscription_id": subscription["id"],
                    "source": "RE0",
                    "url": "https://re0.me/resource/115/demo",
                    "title": "解锁电影 · 待解锁（4 积分）",
                    "unlock_points": 4,
                }
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["url"], "https://115.com/s/demo")
        self.assertEqual(unlock.call_args.args[3], "https://re0.me/resource/115/demo")
        self.assertEqual(submit.call_args.args[0]["kind"], "115_share")
        self.assertEqual(submit.call_args.args[0]["share_code"], "demo")
        states = self.service._load_subscription_states()
        seen = states[subscription["id"]]["seen_urls"]
        self.assertIn("https://re0.me/resource/115/demo", seen)
        self.assertIn("https://115.com/s/demo", seen)

    def test_unlock_failure_does_not_submit(self) -> None:
        subscription = self._add("movie", "721", "解锁失败电影")
        self._enable_re0()
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service, "_load_named_browser_session", return_value={}
            ),
            patch(
                "app.service.re0_browser_unlock",
                return_value={"ok": False, "message": "积分不足"},
            ),
            patch.object(self.service, "submit_transfer_link") as submit,
        ):
            with self.assertRaises(ServiceError):
                self.service.unlock_subscription_resource(
                    {
                        "subscription_id": subscription["id"],
                        "source": "RE0",
                        "url": "https://re0.me/resource/115/demo",
                        "title": "解锁失败电影",
                    }
                )
        submit.assert_not_called()

    def test_unlock_transfer_failure_marks_original_seen(self) -> None:
        subscription = self._add("movie", "731", "解锁后转存失败")
        self._enable_re0()
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service, "_load_named_browser_session", return_value={}
            ),
            patch(
                "app.service.re0_browser_unlock",
                return_value={
                    "ok": True,
                    "url": "https://115.com/s/demo",
                    "storage_state": {"cookies": []},
                },
            ),
            patch.object(
                self.service,
                "submit_transfer_link",
                side_effect=ServiceError("115 失败", 409, "p115_failed"),
            ),
        ):
            with self.assertRaises(ServiceError) as raised:
                self.service.unlock_subscription_resource(
                    {
                        "subscription_id": subscription["id"],
                        "source": "RE0",
                        "url": "https://re0.me/resource/115/demo",
                        "title": "解锁后转存失败",
                    }
                )
        self.assertIn("解锁成功，但提交 115 失败", raised.exception.message)
        states = self.service._load_subscription_states()
        seen = states[subscription["id"]]["seen_urls"]
        self.assertIn("https://re0.me/resource/115/demo", seen)
        self.assertNotIn("https://115.com/s/demo", seen)

    def test_unlock_dian_passes_key_and_share_id(self) -> None:
        subscription = self._add("movie", "741", "癫影解锁")
        self.service.update_subscription_settings(
            {
                "providers": {
                    "颠影": {
                        "enabled": True,
                        "base_url": "https://m.dian115.com",
                        "email": "user@example.com",
                        "password": "pass",
                    }
                }
            }
        )
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_guanying_browser_config",
                return_value={"executable_path": "/opt/chrome"},
            ),
            patch.object(
                self.service, "_load_named_browser_session", return_value={}
            ),
            patch.object(self.service, "_save_named_browser_session"),
            patch(
                "app.service.dian_browser_unlock",
                return_value={
                    "ok": True,
                    "url": "https://115.com/s/demo",
                    "storage_state": {"cookies": []},
                },
            ) as unlock,
            patch.object(self.service, "submit_transfer_link", return_value="已提交"),
        ):
            self.service.unlock_subscription_resource(
                {
                    "subscription_id": subscription["id"],
                    "source": "颠影",
                    "url": "https://m.dian115.com/r/key",
                    "unlock_key": "key",
                    "unlock_id": 9,
                    "title": "癫影解锁",
                }
            )
        self.assertEqual(unlock.call_args.args[3], "key")
        self.assertEqual(unlock.call_args.args[4], 9)

    def _auto_sources(self, item: dict) -> list[dict]:
        return [{"name": item.get("source") or "盘搜", "status": "ok", "items": [item]}]

    def test_auto_transfer_off_keeps_phase_one_behavior(self) -> None:
        subscription = self._add("movie", "751", "自动转存关闭")
        automation = self._automation(check={"enabled": True})
        sources = self._auto_sources(
            {
                "title": "直接资源 4K",
                "url": "https://115.com/s/direct",
                "source": "盘搜",
                "type": "115",
            }
        )
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": sources},
            ),
            patch.object(self.service, "submit_transfer_link") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        submit.assert_not_called()
        self.assertEqual(used, 1)
        self.assertEqual(state["seen_urls"], ["https://115.com/s/direct"])
        self.assertEqual(notify.call_count, 1)
        self.assertIn("订阅有新资源", notify.call_args.args[0])

    def test_auto_transfer_submits_direct_item(self) -> None:
        subscription = self._add("movie", "761", "自动转存")
        automation = self._automation(
            check={"enabled": True}, transfer={"auto_transfer": True}
        )
        sources = self._auto_sources(
            {
                "title": "直接资源 4K",
                "url": "https://115.com/s/direct",
                "source": "盘搜",
                "type": "115",
            }
        )
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": sources},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "submit_transfer_link", return_value="已提交") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        self.assertEqual(used, 1)
        self.assertEqual(state["seen_urls"], ["https://115.com/s/direct"])
        self.assertEqual(submit.call_args.args[0]["share_code"], "direct")
        self.assertEqual(notify.call_count, 1)
        self.assertIn("已提交资源", notify.call_args.args[0])

    def test_auto_unlock_respects_points_limit(self) -> None:
        subscription = self._add("movie", "771", "积分上限")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True},
            transfer={
                "auto_transfer": True,
                "auto_unlock": True,
                "max_unlock_points": 2,
            },
        )
        item = {
            "title": "锁定 4K · 待解锁（4 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 4,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "_unlock_item_from_source") as unlock,
            patch.object(self.service, "submit_transfer_link") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_not_called()
        submit.assert_not_called()
        self.assertEqual(used, 1)
        self.assertIn("https://re0.me/resource/115/demo", state["seen_urls"])
        self.assertEqual(notify.call_count, 1)
        self.assertIn("未自动转存", notify.call_args.args[1])

    def test_auto_unlock_skips_when_disabled(self) -> None:
        subscription = self._add("movie", "781", "自动解锁关闭")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True}, transfer={"auto_transfer": True}
        )
        item = {
            "title": "锁定 4K · 待解锁（0 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 0,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "_unlock_item_from_source") as unlock,
            patch.object(self.service, "submit_transfer_link") as submit,
        ):
            self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_not_called()
        submit.assert_not_called()

    def test_auto_unlock_allows_free_lock_when_max_zero(self) -> None:
        subscription = self._add("movie", "786", "免费自动解锁")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True},
            transfer={
                "auto_transfer": True,
                "auto_unlock": True,
                "max_unlock_points": 0,
            },
        )
        item = {
            "title": "锁定 4K · 待解锁（0 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 0,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_unlock_item_from_source",
                return_value={
                    "ok": True,
                    "url": "https://115.com/s/free",
                    "message": "ok",
                },
            ) as unlock,
            patch.object(self.service, "submit_transfer_link", return_value="已提交") as submit,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_called_once()
        self.assertEqual(submit.call_args.args[0]["share_code"], "free")
        self.assertEqual(used, 1)
        self.assertIn("https://115.com/s/free", state["seen_urls"])

    def test_auto_unlock_requires_auto_transfer(self) -> None:
        subscription = self._add("movie", "788", "只开自动解锁")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True},
            transfer={
                "auto_transfer": False,
                "auto_unlock": True,
                "max_unlock_points": 10,
            },
        )
        item = {
            "title": "锁定 4K · 待解锁（4 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 4,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "_unlock_item_from_source") as unlock,
            patch.object(self.service, "submit_transfer_link") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_not_called()
        submit.assert_not_called()
        self.assertEqual(used, 1)
        self.assertIn("https://re0.me/resource/115/demo", state["seen_urls"])
        self.assertEqual(notify.call_count, 1)
        self.assertIn("订阅有新资源", notify.call_args.args[0])

    def test_auto_unlock_unlocks_and_submits(self) -> None:
        subscription = self._add("movie", "791", "自动解锁提交")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True},
            transfer={
                "auto_transfer": True,
                "auto_unlock": True,
                "max_unlock_points": 10,
            },
        )
        item = {
            "title": "锁定 4K · 待解锁（4 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 4,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_unlock_item_from_source",
                return_value={
                    "ok": True,
                    "url": "https://115.com/s/unlocked",
                    "message": "ok",
                },
            ) as unlock,
            patch.object(self.service, "submit_transfer_link", return_value="已提交") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_called_once()
        self.assertEqual(submit.call_args.args[0]["share_code"], "unlocked")
        self.assertEqual(used, 1)
        self.assertIn("https://re0.me/resource/115/demo", state["seen_urls"])
        self.assertIn("https://115.com/s/unlocked", state["seen_urls"])
        self.assertEqual(notify.call_count, 1)
        self.assertIn("已提交资源", notify.call_args.args[0])

    def test_auto_transfer_requires_115_login(self) -> None:
        subscription = self._add("movie", "801", "115 未登录")
        automation = self._automation(
            check={"enabled": True},
            transfer={"auto_transfer": True, "auto_unlock": True, "max_unlock_points": 10},
        )
        item = {
            "title": "锁定 4K · 待解锁（4 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 4,
            "unlock_key": "demo",
        }
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value=""),
            patch.object(self.service, "_unlock_item_from_source") as unlock,
            patch.object(self.service, "submit_transfer_link") as submit,
            patch.object(self.service, "notify_event") as notify,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, datetime.now(timezone.utc), 10
            )
        unlock.assert_not_called()
        submit.assert_not_called()
        self.assertEqual(used, 1)
        self.assertIn("https://re0.me/resource/115/demo", state["seen_urls"])
        self.assertEqual(notify.call_count, 1)
        self.assertIn("订阅有新资源", notify.call_args.args[0])

    def test_auto_unlock_failure_is_processed_once(self) -> None:
        subscription = self._add("movie", "811", "解锁失败")
        self._enable_re0()
        automation = self._automation(
            check={"enabled": True},
            transfer={
                "auto_transfer": True,
                "auto_unlock": True,
                "max_unlock_points": 10,
            },
        )
        item = {
            "title": "锁定 4K · 待解锁（4 积分）",
            "url": "https://re0.me/resource/115/demo",
            "source": "RE0",
            "type": "115",
            "needs_unlock": True,
            "unlock_points": 4,
            "unlock_key": "demo",
        }
        now = datetime.now(timezone.utc)
        with (
            patch.object(self.service, "_subscription_tmdb_detail", return_value={}),
            patch.object(
                self.service,
                "get_subscription_detail",
                return_value={"sources": self._auto_sources(item)},
            ),
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(
                self.service,
                "_unlock_item_from_source",
                return_value={"ok": False, "message": "积分不足"},
            ) as unlock,
            patch.object(self.service, "submit_transfer_link") as submit,
        ):
            state, used = self.service._check_subscription_once(
                subscription, {}, automation, now, 10
            )
            self.service._check_subscription_once(
                subscription, state, automation, now + timedelta(hours=1), 10
            )
        self.assertEqual(unlock.call_count, 1)
        submit.assert_not_called()


    def test_manual_transfer_notifies_subscription_event(self) -> None:
        self._add("movie", "501", "手动转存电影")
        self._automation(notify={"events": ["manual_transfer"]})
        magnet = "magnet:?xt=urn:btih:ABCDEF1234567890ABCDEF1234567890ABCDEF12&dn=demo"
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "submit_transfer_link", return_value="已提交"),
            patch.object(self.service, "notify_event") as notify,
        ):
            self.service.submit_subscription_resource(
                {
                    "url": magnet,
                    "title": "手动转存资源",
                    "subscription_id": "movie-501",
                }
            )
            self.assertEqual(notify.call_count, 1)
            self.assertIn("已提交资源", notify.call_args.args[0])
            self.service.submit_subscription_resource(
                {"url": magnet, "title": "没有订阅上下文"}
            )
            self.assertEqual(notify.call_count, 1)


if __name__ == "__main__":
    unittest.main()
