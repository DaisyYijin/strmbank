import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from app.config import load_config
from app.service import AppService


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
                return_value={"sources": []},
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
                return_value={"sources": []},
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
