from __future__ import annotations

import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from app import cloud, organizer, transfer
from app.config import load_config
from app.service import AppService, ServiceError


class TransferParsingTests(unittest.TestCase):
    def test_parse_magnet_115_and_aliyun_links(self) -> None:
        magnet = transfer.parse_transfer_message(
            "magnet:?xt=urn:btih:ABC123DEF456&dn=test.mkv"
        )
        self.assertEqual(magnet["kind"], "magnet")
        self.assertEqual(magnet["info_hash"], "ABC123DEF456")

        share = transfer.parse_transfer_message(
            "https://115.com/s/swabc123?password=xy9z 提取码: xy9z"
        )
        self.assertEqual(share["kind"], "115_share")
        self.assertEqual(share["share_code"], "swabc123")
        self.assertEqual(share["receive_code"], "xy9z")

        aliyun = transfer.parse_transfer_message(
            "https://www.alipan.com/s/AbCdEf12345 提取码：ab12"
        )
        self.assertEqual(aliyun["kind"], "aliyun_share")
        self.assertEqual(aliyun["share_code"], "AbCdEf12345")
        self.assertEqual(aliyun["receive_code"], "ab12")

        self.assertEqual(
            transfer.parse_transfer_message("https://example.com/movie.mkv")["kind"],
            "url",
        )
        self.assertIsNone(transfer.parse_transfer_message("帮助"))


class FakeP115ShareClient:
    def __init__(self) -> None:
        self.received = None

    def share_snap(self, payload):
        return {"state": True, "data": {"list": [{"file_id": "11"}, {"fid": "22"}]}}

    def share_receive(self, payload):
        self.received = payload
        return {"state": True}

    def clouddownload_task_add_url(self, payload):
        return {"state": True, "data": {"task_id": "task-1"}}

    def clouddownload_task_list(self, payload):
        return {
            "state": True,
            "data": {"list": [{"task_id": "task-1", "status": "completed"}]},
        }


class TransferBackendTests(unittest.TestCase):
    def test_115_share_receive_payload(self) -> None:
        client = FakeP115ShareClient()
        with (
            patch.object(transfer.cloud, "_new_p115_client", return_value=client),
            patch.object(transfer.cloud, "_p115_resolve_cid_web", return_value=88),
        ):
            result = transfer.transfer_115_share(
                "cookie",
                {"share_code": "swabc", "receive_code": "xy9z"},
                "/影视整理/等待整理",
            )
        self.assertEqual(result["files"], 2)
        self.assertEqual(client.received["file_id"], "11,22")
        self.assertEqual(client.received["cid"], 88)

    def test_cloud_task_create_and_poll_completed(self) -> None:
        client = FakeP115ShareClient()
        with (
            patch.object(transfer.cloud, "_new_p115_client", return_value=client),
            patch.object(transfer.cloud, "_p115_resolve_cid_web", return_value=88),
        ):
            created = transfer.create_cloud_task(
                "cookie", "magnet:?xt=urn:btih:ABC", "/影视整理/等待整理", "ABC"
            )
            polled = transfer.poll_cloud_task("cookie", created["task_id"], "ABC")
        self.assertEqual(created["task_id"], "task-1")
        self.assertEqual(polled["status"], "completed")

    def test_cloud_task_poll_recognizes_115_numeric_completed_status(self) -> None:
        class Client:
            def clouddownload_task_list(self, payload):
                return {
                    "state": True,
                    "data": {
                        "list": [
                            {"task_id": "task-1", "info_hash": "ABC", "status": 2, "percentDone": "100%"}
                        ]
                    },
                }

        with patch.object(transfer.cloud, "_new_p115_client", return_value=Client()):
            done = transfer.poll_cloud_task("cookie", "task-1", "ABC")
        self.assertEqual(done["status"], "completed")

        class RunningClient:
            def clouddownload_task_list(self, payload):
                return {
                    "state": True,
                    "data": {"list": [{"task_id": "task-1", "status": "1", "percentDone": "46.5"}]},
                }

        with patch.object(transfer.cloud, "_new_p115_client", return_value=RunningClient()):
            running = transfer.poll_cloud_task("cookie", "task-1", "")
        self.assertEqual(running["status"], "running")

    def test_web_lixian_history_poll_recognizes_completed_magnet(self) -> None:
        class Response:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, size=-1):
                return json.dumps(
                    {
                        "state": True,
                        "tasks": [
                            {
                                "info_hash": "ABC",
                                "status": "2",
                                "percentDone": "100%",
                                "name": "示例磁力任务",
                            }
                        ],
                    }
                ).encode("utf-8")

        class Opener:
            def open(self, request, timeout=15):
                return Response()

        with patch.object(transfer.urllib.request, "build_opener", return_value=Opener()):
            result = transfer._poll_web_lixian("UID=demo; CID=demo", "task-1", "ABC")
        self.assertEqual(result["status"], "completed")


class TransferServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-transfer-")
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

    def test_subscription_automation_settings_validate_and_save(self) -> None:
        initial = self.service.get_subscription_automation_settings()
        self.assertFalse(initial["check"]["enabled"])
        self.assertEqual(initial["check"]["cron"], "0 * * * *")
        self.assertTrue(initial["filters"]["use_wash"])
        self.assertIn("中文字幕", initial["filters"]["custom_priority"])
        self.assertNotIn("priority", initial["filters"])
        self.assertEqual(
            initial["notify"]["events"],
            ["new_resources", "new_subscription", "manual_transfer", "long_not_found"],
        )
        self.assertEqual(
            initial["transfer"],
            {"auto_transfer": False, "auto_unlock": False, "max_unlock_points": 0},
        )
        updated = self.service.update_subscription_automation_settings(
            {
                "check": {
                    "enabled": True,
                    "cron": "*/30 * * * *",
                },
                "filters": {
                    "use_wash": True,
                    "top_n": 3,
                    "chinese_subs": True,
                    "min_size_gb": 2,
                    "max_size_gb": 50,
                    "exclude_words": "CAM",
                },
                "notify": {"events": ["new_resources", "new_resources", "long_not_found"]},
                "transfer": {
                    "auto_transfer": True,
                    "auto_unlock": True,
                    "max_unlock_points": 8,
                },
            }
        )
        self.assertTrue(updated["check"]["enabled"])
        self.assertEqual(updated["check"]["cron"], "*/30 * * * *")
        self.assertEqual(updated["filters"]["top_n"], 3)
        self.assertFalse(updated["filters"]["chinese_subs"])
        self.assertEqual(updated["filters"]["min_size_gb"], 2)
        self.assertEqual(updated["filters"]["max_size_gb"], 50)
        self.assertTrue(updated["filters"]["use_wash"])
        self.assertNotIn("priority", updated["filters"])
        self.assertEqual(updated["notify"]["events"], ["new_resources", "long_not_found"])
        self.assertEqual(
            updated["transfer"],
            {"auto_transfer": True, "auto_unlock": True, "max_unlock_points": 8},
        )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"check": {"cron": "bogus"}}
            )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"check": {"enabled": True, "cron": ""}}
            )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"filters": {"min_size_gb": 10, "max_size_gb": 5}}
            )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"notify": {"events": ["bogus_event"]}}
            )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"transfer": {"max_unlock_points": -1}}
            )
        with self.assertRaises(ServiceError):
            self.service.update_subscription_automation_settings(
                {"transfer": {"auto_transfer": "yes"}}
            )
        current = self.service.get_subscription_automation_settings()
        self.assertTrue(current["check"]["enabled"])
        self.assertEqual(current["filters"]["max_size_gb"], 50)

    def test_legacy_priority_wash_migrates_to_use_wash(self) -> None:
        import json

        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO meta (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (
                    "subscription_automation_settings",
                    json.dumps(
                        {
                            "filters": {
                                "priority": "wash",
                                "custom_priority": "FRDS,中字",
                            }
                        }
                    ),
                ),
            )
        saved = self.service.get_subscription_automation_settings()
        self.assertTrue(saved["filters"]["use_wash"])
        self.assertEqual(saved["filters"]["custom_priority"], "FRDS,中字")
        self.assertNotIn("priority", saved["filters"])

        with self.service.db() as conn:
            conn.execute(
                "UPDATE meta SET value = ? WHERE key = ?",
                (
                    json.dumps(
                        {
                            "filters": {
                                "priority": "custom",
                                "custom_priority": "中字",
                            }
                        }
                    ),
                    "subscription_automation_settings",
                ),
            )
        saved = self.service.get_subscription_automation_settings()
        self.assertTrue(saved["filters"]["use_wash"])
        self.assertEqual(saved["filters"]["custom_priority"], "中字")

    def test_notification_command_accepts_links_and_lists_tasks(self) -> None:
        with patch.object(
            self.service, "submit_transfer_link", return_value="已接收"
        ) as submit:
            reply = self.service.notification_command_reply(
                "https://115.com/s/swabc123?password=xy9z"
            )
        self.assertEqual(reply, "已接收")
        self.assertEqual(submit.call_args.args[0]["kind"], "115_share")
        self.assertEqual(submit.call_args.args[0]["receive_code"], "xy9z")
        self.assertIn("任务", self.service.notification_command_reply("帮助"))
        self.assertIn("暂无转存任务", self.service.notification_command_reply("任务"))

    def test_115_share_task_runs_organizer_after_transfer(self) -> None:
        self.service._link_tasks["t1"] = {
            "id": "t1",
            "kind": "115_share",
            "label": "115 分享链接",
            "url": "https://115.com/s/swabc",
            "share_code": "swabc",
            "receive_code": "",
            "target_path": "/影视整理/等待整理",
            "status": "queued",
        }
        self.service._post_transfer_retry_interval = 0
        self.service._post_transfer_retry_count = 1
        with (
            patch.object(self.service, "p115_cookies", return_value="cookie"),
            patch.object(
                transfer, "transfer_115_share", return_value={"files": 1}
            ) as share_transfer,
            patch.object(
                self.service,
                "_run_post_transfer_pipeline",
                return_value={"last_run": {"scanned": 1, "moved": 1}},
            ) as pipeline,
            patch.object(self.service, "notify_event"),
        ):
            self.service._process_transfer_link_task("t1")
        share_transfer.assert_called_once()
        pipeline.assert_called_once()
        task = self.service._link_tasks["t1"]
        self.assertEqual(task["status"], "completed")
        self.assertIn("自动整理完成", task["message"])

    def test_p115_checkin_config_and_manual_run(self) -> None:
        initial = self.service.get_p115_checkin_config()
        self.assertFalse(initial["config"]["enabled"])
        self.assertEqual(initial["config"]["cron"], "0 8 * * *")
        saved = self.service.update_p115_checkin_config(
            {"enabled": True, "cron": "30 7 * * *"}
        )
        self.assertTrue(saved["config"]["enabled"])
        self.assertEqual(saved["config"]["cron"], "30 7 * * *")
        self.assertTrue(saved["config"]["cron_next_runs"])
        with self.assertRaises(ServiceError):
            self.service.update_p115_checkin_config({"cron": "25 99 * * *"})
        with self.assertRaises(ServiceError):
            self.service.update_p115_checkin_config({"time": "08:00"})

        class FakeSignClient:
            def user_points_sign_post(self, app="android"):
                return {"state": True, "message": "签到成功 +10 积分"}

        with (
            patch.object(self.service, "p115_cookies", return_value="cookie"),
            patch.object(cloud, "_new_p115_client", return_value=FakeSignClient()),
        ):
            result = self.service.run_p115_checkin()
        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "success")
        config = self.service.get_p115_checkin_config()["config"]
        self.assertEqual(config["last_status"], "success")
        self.assertIn("签到成功", config["last_message"])
        self.assertTrue(config["last_run_date"])

    def test_p115_checkin_already_signed_and_scheduled_due(self) -> None:
        class AlreadyClient:
            def user_points_sign_post(self, app="android"):
                return {"state": False, "message": "今日已签到"}

        with (
            patch.object(self.service, "p115_cookies", return_value="cookie"),
            patch.object(cloud, "_new_p115_client", return_value=AlreadyClient()),
        ):
            result = self.service.run_p115_checkin()
        self.assertTrue(result["success"])
        self.assertTrue(result["already_signed"])
        self.assertEqual(result["status"], "already")

        self.service.update_p115_checkin_config({"enabled": True, "cron": "0 0 * * *"})
        with self.service.db() as conn:
            raw = json.loads(conn.execute("SELECT value FROM meta WHERE key = 'p115_checkin_config'").fetchone()[0])
            raw["last_run_date"] = ""
            conn.execute(
                "UPDATE meta SET value = ? WHERE key = 'p115_checkin_config'",
                (json.dumps(raw, ensure_ascii=False),),
            )
        with (
            patch.object(
                self.service,
                "p115_account_state",
                return_value={"logged_in": True},
            ),
            patch.object(
                self.service,
                "_perform_p115_checkin_locked",
                return_value={"success": True},
            ) as perform,
        ):
            self.assertTrue(self.service._check_scheduled_p115_checkin())
        perform.assert_called_once_with("schedule")

    def test_aliyun_directory_browse_uses_folder_tree(self) -> None:
        folder_map = {
            "root": [
                {"type": "folder", "name": "资源库", "file_id": "f1"},
                {"type": "file", "name": "readme.txt", "file_id": "x1"},
            ],
            "f1": [
                {"type": "folder", "name": "电影", "file_id": "f2"},
                {"type": "folder", "name": "剧集", "file_id": "f3"},
            ],
        }

        def fake_folders(access_token, drive_id, parent_id):
            return folder_map.get(parent_id, [])

        with (
            patch.object(
                self.service,
                "_aliyun_access_context",
                return_value=("token", "drive-id"),
            ),
            patch.object(
                self.service,
                "_aliyun_folder_items",
                side_effect=fake_folders,
            ),
        ):
            root = self.service.browse_aliyun_directories("/")
            child = self.service.browse_aliyun_directories("/资源库")
            with self.assertRaises(ServiceError):
                self.service.browse_aliyun_directories("/不存在")
        self.assertEqual(root["path"], "/")
        self.assertEqual(root["directories"][0]["path"], "/资源库")
        self.assertEqual(child["path"], "/资源库")
        self.assertEqual(child["parent"], "/")
        self.assertEqual(
            [item["path"] for item in child["directories"]],
            ["/资源库/电影", "/资源库/剧集"],
        )

    def test_subscription_provider_settings_are_saved_and_masked(self) -> None:
        initial = self.service.get_subscription_settings()
        self.assertEqual(
            [item["name"] for item in initial["providers"]],
            ["观影", "不太灵影视", "RE0", "颠影", "盘搜", "TG 频道"],
        )
        self.assertTrue(all(not item["enabled"] for item in initial["providers"]))
        fields_by_name = {
            item["name"]: {field["key"]: field for field in item["fields"]}
            for item in initial["providers"]
        }
        self.assertEqual(
            list(fields_by_name["观影"]),
            ["base_url", "username", "password"],
        )
        self.assertEqual(
            fields_by_name["观影"]["base_url"]["value"],
            "https://www.xn--wcv59z.com",
        )
        self.assertEqual(
            list(fields_by_name["不太灵影视"]),
            ["base_url", "username", "password"],
        )
        self.assertEqual(
            fields_by_name["不太灵影视"]["base_url"]["value"],
            "https://web5.mukaku.com",
        )
        self.assertEqual(
            list(fields_by_name["RE0"]),
            ["base_url", "username", "password"],
        )
        self.assertEqual(
            list(fields_by_name["颠影"]), ["base_url", "email", "password"]
        )
        self.assertEqual(list(fields_by_name["盘搜"]), ["base_url"])
        self.assertEqual(list(fields_by_name["TG 频道"]), ["channels"])
        updated = self.service.update_subscription_settings(
            {
                "providers": {
                    "观影": {
                        "enabled": True,
                        "base_url": "https://example.com",
                        "username": "tester",
                        "password": "secret-password",
                    }
                }
            }
        )
        movie = updated["providers"][0]
        self.assertTrue(movie["enabled"])
        movie_fields = {field["key"]: field for field in movie["fields"]}
        self.assertEqual(movie_fields["base_url"]["value"], "https://example.com")
        self.assertEqual(movie_fields["username"]["value"], "tester")
        self.assertTrue(movie_fields["password"]["saved"])
        self.assertEqual(movie_fields["password"]["value"], "")
        self.assertNotIn("secret-password", json.dumps(updated, ensure_ascii=False))
        again = self.service.update_subscription_settings(
            {"providers": {"观影": {"base_url": "https://new.example.com"}}}
        )
        again_fields = {
            field["key"]: field for field in again["providers"][0]["fields"]
        }
        self.assertTrue(again_fields["password"]["saved"])
        self.assertEqual(again_fields["base_url"]["value"], "https://new.example.com")
        re0 = self.service.update_subscription_settings(
            {"providers": {"RE0": {"username": "re0-user"}}}
        )
        re0_fields = {
            field["key"]: field for field in re0["providers"][2]["fields"]
        }
        self.assertEqual(re0_fields["username"]["value"], "re0-user")
        self.assertTrue(re0["providers"][2]["browser_mode"])
        self.assertTrue(re0["providers"][3]["browser_mode"])
        self.assertTrue(updated["providers"][0]["browser_mode"])
        browser = self.service.update_subscription_settings(
            {
                "providers": {},
                "browser": {
                    "executable_path": "/opt/chrome",
                    "cdp_url": "",
                    "headless": False,
                    "timeout": 90,
                },
            }
        )
        self.assertEqual(browser["browser"]["executable_path"], "/opt/chrome")
        self.assertFalse(browser["browser"]["headless"])
        self.assertEqual(browser["browser"]["timeout"], 90)
        with patch("app.service.shutil.which", return_value=None):
            checked = self.service.check_subscription_browser()
        self.assertTrue(checked["available"])
        self.assertEqual(checked["executable"], "/opt/chrome")

    def test_subscription_provider_connection_check(self) -> None:
        class FakeResponse:
            status = 200

            def read(self, size=-1):
                return b"<html>ok</html>"

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        self.service.update_subscription_settings(
            {
                "providers": {},
                "browser": {"executable_path": "/opt/chrome"},
            }
        )
        with (
            patch(
                "app.service.urllib.request.urlopen", return_value=FakeResponse()
            ) as urlopen,
            patch(
                "app.service._guanying_login",
                return_value=(True, "观影账号登录通过", None),
            ) as guanying_login,
            patch(
                "app.service.guanying_browser_login_start",
                return_value={"ok": True, "need_captcha": False, "message": "观影账号登录通过"},
            ) as browser_guanying,
        ):
            movie = self.service.test_subscription_provider(
                {"name": "观影", "fields": {"base_url": "https://movie.example.com", "username": "user", "password": "pass"}}
            )
            tg = self.service.test_subscription_provider(
                {"name": "TG 频道", "fields": {"channels": "@demo_channel"}}
            )
            re0 = self.service.test_subscription_provider(
                {"name": "RE0", "fields": {"base_url": "https://re0.example.com"}}
            )
            dian = self.service.test_subscription_provider(
                {"name": "颠影", "fields": {}}
            )
            missing = self.service.test_subscription_provider(
                {"name": "TG 频道", "fields": {"channels": ""}}
            )
        self.assertTrue(movie["ok"])
        self.assertTrue(tg["ok"])
        self.assertFalse(re0["ok"])
        self.assertFalse(dian["ok"])
        self.assertFalse(missing["ok"])
        self.assertTrue(
            self.service._subscription_test_url("https://教父.com").startswith(
                "https://xn--"
            )
        )

        requested_urls = [call.args[0].full_url for call in urlopen.call_args_list]
        self.assertIn("https://t.me/s/demo_channel", requested_urls)
        browser_guanying.assert_called_once()
        self.assertEqual(browser_guanying.call_args.args[:3], ("https://movie.example.com", "user", "pass"))
        guanying_login.assert_not_called()
        with patch(
            "app.service.re0_browser_operation",
            return_value={"ok": True, "message": "RE0 账号登录通过"},
        ) as browser_login:
            verified = self.service.test_subscription_provider(
                {
                    "name": "RE0",
                    "fields": {"base_url": "https://re0.example.com", "username": "user", "password": "pass"},
                }
            )
        self.assertTrue(verified["ok"])
        self.assertEqual(browser_login.call_args.args[0], "https://re0.example.com")

    def test_tg_provider_test_uses_project_proxy(self) -> None:
        class FakeResponse:
            status = 200
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self, *args):
                return b""

        class FakeOpener:
            def __init__(self):
                self.calls = []

            def open(self, request, timeout=0):
                self.calls.append((request, timeout))
                return FakeResponse()

        opener = FakeOpener()
        self.service.update_settings({"project_proxy": "http://127.0.0.1:7890"})
        with patch(
            "app.service.urllib.request.build_opener", return_value=opener
        ) as build:
            result = self.service.test_subscription_provider(
                {"name": "TG 频道", "fields": {"channels": "@demo"}}
            )
        self.assertTrue(result["ok"])
        build.assert_called_once()
        self.assertEqual(len(opener.calls), 1)

    def test_mukaku_login_uses_password_and_popup_captcha(self) -> None:
        self.service.update_subscription_settings(
            {"providers": {}, "browser": {"executable_path": "/opt/chrome"}}
        )
        with patch(
            "app.service.mukaku_browser_get_captcha",
            return_value={
                "ok": True,
                "key": "captcha-key",
                "image": "data:image/png;base64,aGVsbG8=",
                "storage_state": {"cookies": [{"name": "waf", "value": "ok"}]},
            },
        ) as get_captcha:
            started = self.service.test_subscription_provider(
                {
                    "name": "不太灵影视",
                    "fields": {
                        "base_url": "https://mukaku.example.com",
                        "username": "user",
                        "password": "secret",
                    },
                }
            )
        self.assertFalse(started["ok"])
        self.assertTrue(started["need_captcha"])
        self.assertEqual(started["captcha"]["type"], "image")
        self.assertTrue(started["captcha"]["image"].startswith("data:image/"))
        get_captcha.assert_called_once()
        captcha_id = started["captcha"]["id"]
        with patch(
            "app.service.mukaku_browser_login",
            return_value={"ok": True, "token": "tok-123", "message": "登录通过"},
        ) as submit_login:
            verified = self.service.verify_guanying_captcha(
                {"captcha_id": captcha_id, "code": "abcd"}
            )
        self.assertTrue(verified["ok"])
        submit_login.assert_called_once()
        self.assertEqual(submit_login.call_args.args[:5], (
            "https://mukaku.example.com", "user", "secret", "abcd", "captcha-key"
        ))
        settings = self.service.get_subscription_settings()
        mukaku_settings = next(item for item in settings["providers"] if item["name"] == "不太灵影视")
        self.assertTrue(mukaku_settings["logged_in"])
        self.assertNotIn("token", [field["key"] for field in mukaku_settings["fields"]])
        with patch(
            "app.service.mukaku_browser_lookup",
            return_value={"ok": True, "found": False, "message": "没有匹配", "items": []},
        ) as lookup:
            self.service._mukaku_provider_search(
                {
                    "base_url": "https://mukaku.example.com",
                    "username": "user",
                    "password": "secret",
                },
                "测试",
            )
        self.assertEqual(lookup.call_args.args[6], "tok-123")

    def test_source_checkin_config_and_manual_run(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "RE0": {
                        "base_url": "https://re0.example.com",
                        "username": "re0-user",
                        "password": "re0-pass",
                    },
                    "颠影": {"email": "dian@example.com", "password": "dian-pass"},
                },
                "browser": {"executable_path": "/opt/chrome"},
            }
        )
        initial = self.service.get_source_checkins()
        self.assertFalse(initial["re0"]["enabled"])
        self.assertFalse(initial["dian"]["enabled"])
        self.assertEqual(initial["re0"]["cron"], "0 8 * * *")
        self.assertNotIn("time", initial["re0"])
        updated = self.service.update_source_checkin({"source": "re0", "enabled": True})
        self.assertTrue(updated["re0"]["enabled"])
        timed = self.service.update_source_checkin(
            {"source": "re0", "cron": "35 9 * * *"}
        )
        self.assertEqual(timed["re0"]["cron"], "35 9 * * *")
        self.assertEqual(len(timed["re0"]["cron_next_runs"]), 5)
        self.assertTrue(
            all(isinstance(item, str) for item in timed["re0"]["cron_next_runs"])
        )
        self.assertTrue(timed["re0"]["enabled"])
        gamble = self.service.update_source_checkin({"source": "re0", "mode": "gamble"})
        self.assertEqual(gamble["re0"]["mode"], "gamble")
        with patch(
            "app.service.re0_browser_checkin",
            return_value={
                "ok": True,
                "message": "签到成功，获得 5 积分",
                "storage_state": {"cookies": [{"name": "re0", "value": "ok"}]},
            },
        ) as re0_run:
            result = self.service.run_source_checkin({"source": "re0"})
        self.assertTrue(result["ok"])
        re0_run.assert_called_once()
        self.assertEqual(re0_run.call_args.kwargs.get("mode"), "gamble")
        after = self.service.get_source_checkins()
        self.assertTrue(after["re0"]["done_today"])
        self.assertEqual(after["re0"]["last_result"], "签到成功，获得 5 积分")
        with patch(
            "app.service.re0_browser_checkin",
            return_value={"ok": True, "message": "今日已签到，当前积分 2210"},
        ) as duplicate_run:
            duplicate = self.service.run_source_checkin({"source": "re0"})
        self.assertTrue(duplicate["ok"])
        self.assertIn("今日已签到", duplicate["message"])
        self.assertIn("当前积分 2210", duplicate["message"])
        duplicate_run.assert_called_once()
        self.assertEqual(
            self.service.get_source_checkins()["re0"]["last_result"],
            "今日已签到，当前积分 2210",
        )
        with patch(
            "app.service.dian_browser_checkin",
            return_value={"ok": True, "message": "签到成功，获得 10 积分"},
        ) as dian_run:
            dian_result = self.service.run_source_checkin({"source": "dian"})
        self.assertTrue(dian_result["ok"])
        dian_run.assert_called_once()
        self.assertEqual(dian_run.call_args.args[:2], ("dian@example.com", "dian-pass"))
        self.assertTrue(self.service.get_source_checkins()["dian"]["done_today"])

    def test_source_checkin_cron_validation_and_legacy_time(self) -> None:
        with self.service.db() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)",
                (
                    "re0_checkin_config",
                    json.dumps({"enabled": True, "time": "09:35"}),
                ),
            )
        migrated = self.service.get_source_checkins()
        self.assertEqual(migrated["re0"]["cron"], "35 9 * * *")
        self.assertTrue(migrated["re0"]["enabled"])
        self.assertNotIn("time", migrated["re0"])
        with self.assertRaises(ServiceError) as invalid:
            self.service.update_source_checkin({"source": "re0", "cron": "61 * * * *"})
        self.assertEqual(invalid.exception.code, "invalid_checkin_cron")
        with self.assertRaises(ServiceError) as empty:
            self.service.update_source_checkin({"source": "re0", "cron": ""})
        self.assertEqual(empty.exception.code, "invalid_checkin_cron")

    def test_checkin_cron_due_rules(self) -> None:
        config = {"enabled": True, "cron": "0 8 * * *"}
        monday = datetime(2026, 1, 5, 8, 0)
        self.assertFalse(
            self.service._checkin_due_now(config, monday.replace(hour=7, minute=59), 0.0)
        )
        self.assertTrue(self.service._checkin_due_now(config, monday, 0.0))
        self.assertFalse(
            self.service._checkin_due_now(config, monday, monday.timestamp())
        )
        self.assertFalse(
            self.service._checkin_due_now(
                config, monday.replace(hour=8, minute=30), monday.timestamp()
            )
        )
        self.assertTrue(
            self.service._checkin_due_now(
                config, monday.replace(hour=9, minute=1), monday.timestamp()
            )
        )
        weekday = {"enabled": True, "cron": "0 8 * * 1"}
        self.assertFalse(
            self.service._checkin_due_now(
                weekday, datetime(2026, 1, 6, 9, 1), monday.timestamp()
            )
        )
        self.assertFalse(
            self.service._checkin_due_now(
                {"enabled": False, "cron": "0 8 * * *"}, monday, 0.0
            )
        )
        self.assertFalse(
            self.service._checkin_due_now(
                {"enabled": True, "cron": "bad"}, monday, 0.0
            )
        )

    def test_source_checkin_legacy_time_update_is_rejected(self) -> None:
        self.service.update_source_checkin(
            {
                "source": "re0",
                "enabled": True,
                "cron": "35 9 * * MON",
                "mode": "gamble",
            }
        )
        self.service._save_checkin_result("re0", result="ok", ok=True)
        before = self.service.get_source_checkins()["re0"]
        with self.assertRaises(ServiceError) as legacy:
            self.service.update_source_checkin({"source": "re0", "time": "07:15"})
        self.assertEqual(legacy.exception.code, "invalid_checkin_cron")
        after = self.service.get_source_checkins()["re0"]
        self.assertEqual(after["cron"], before["cron"])
        self.assertEqual(after["enabled"], before["enabled"])
        self.assertEqual(after["mode"], before["mode"])
        self.assertEqual(after["last_done"], before["last_done"])

    def test_scheduled_checkin_uses_cron(self) -> None:
        self.service.update_source_checkin(
            {"source": "re0", "enabled": True, "cron": "0 8 * * *"}
        )

        class FakeDateTime(datetime):
            @classmethod
            def now(cls, tz=None):
                return cls(2026, 1, 5, 8, 0, 30)

        class FakeThread:
            def __init__(self, target=None, **kwargs):
                self.target = target

            def start(self):
                self.target()

        with patch("app.service.datetime", FakeDateTime), patch.object(
            self.service, "_checkin_blocked", return_value=""
        ), patch.object(
            self.service,
            "_execute_checkin_locked",
            return_value={"ok": True, "message": "ok"},
        ) as run, patch("app.service.threading.Thread", FakeThread):
            self.service._scheduled_checkins_tick()
            self.service._scheduled_checkins_tick()
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0], "re0")
        self.assertTrue(run.call_args.kwargs.get("scheduled"))

    def test_subscription_login_and_checkin_write_logs(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "RE0": {
                        "base_url": "https://re0.example.com",
                        "username": "re0-user",
                        "password": "re0-pass",
                    }
                },
                "browser": {"executable_path": "/opt/chrome"},
            }
        )
        with patch(
            "app.service.re0_browser_operation",
            return_value={"ok": True, "message": "RE0 登录状态正常"},
        ):
            result = self.service.test_subscription_provider(
                {
                    "name": "RE0",
                    "fields": {
                        "base_url": "https://re0.example.com",
                        "username": "re0-user",
                        "password": "re0-pass",
                    },
                }
            )
        self.assertTrue(result["ok"])
        with patch(
            "app.service.re0_browser_checkin",
            return_value={"ok": True, "message": "签到成功，获得 5 积分"},
        ):
            checkin = self.service.run_source_checkin({"source": "re0"})
        self.assertTrue(checkin["ok"])
        messages = [log["message"] for log in self.service.get_logs(50)["logs"]]
        self.assertTrue(any("正在登录资源来源：RE0" in message for message in messages))
        self.assertTrue(any("RE0 登录成功" in message for message in messages))
        self.assertTrue(any("RE0 开始签到" in message for message in messages))
        self.assertTrue(
            any("RE0签到" in message and "签到成功" in message for message in messages)
        )
        self.assertEqual(sum("RE0签到" in message for message in messages), 1)

    def test_guanying_saved_session_marks_provider_logged_in(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "观影": {
                        "base_url": "https://movie.example.com",
                        "username": "movie-user",
                        "password": "movie-pass",
                    }
                }
            }
        )
        self.service._save_guanying_browser_session(
            "https://movie.example.com",
            "movie-user",
            {"cookies": [{"name": "browser_verified", "value": "ok"}]},
        )
        self.service._save_provider_credentials(
            "观影",
            {
                "base_url": "https://movie.example.com",
                "username": "movie-user",
                "password": "movie-pass",
            },
        )
        movie = next(
            item for item in self.service.get_subscription_settings()["providers"] if item["name"] == "观影"
        )
        self.assertTrue(movie["logged_in"])

    def test_subscription_resource_transfer_uses_115_tasks(self) -> None:
        magnet = "magnet:?xt=urn:btih:ABCDEF1234567890ABCDEF1234567890ABCDEF12&dn=demo"
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "submit_transfer_link", return_value="已提交 115 云下载") as submit,
        ):
            result = self.service.submit_subscription_resource(
                {"url": magnet, "title": "示例资源"}
            )
        self.assertTrue(result["ok"])
        self.assertEqual(result["kind"], "magnet")
        self.assertEqual(submit.call_args.args[0]["kind"], "magnet")
        self.assertEqual(submit.call_args.args[0]["info_hash"], "ABCDEF1234567890ABCDEF1234567890ABCDEF12")
        share = "https://115cdn.com/s/swdemo123"
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch.object(self.service, "submit_transfer_link", return_value="已提交转存") as submit_share,
        ):
            transferred = self.service.submit_subscription_resource(
                {"url": share, "password": "ab12", "title": "示例 115 分享"}
            )
        self.assertEqual(transferred["kind"], "115_share")
        self.assertEqual(submit_share.call_args.args[0]["share_code"], "swdemo123")
        self.assertEqual(submit_share.call_args.args[0]["receive_code"], "ab12")
        with self.assertRaises(ServiceError):
            self.service.submit_subscription_resource({"url": "https://example.com/video"})

    def test_subscription_detail_can_query_single_source(self) -> None:
        self.service.update_subscription_settings(
            {"providers": {"盘搜": {"enabled": True, "base_url": "https://pansou.example"}}}
        )
        with patch(
            "app.service.search_source",
            return_value={"status": "ok", "message": "找到 1 条", "items": [{"title": "单人来源资源", "url": "magnet:?xt=urn:btih:demo", "type": "magnet"}]},
        ):
            detail = self.service.get_subscription_detail(
                {
                    "id": "movie-1",
                    "title": "示例电影",
                    "media_type": "movie",
                    "tmdb_id": "1",
                    "source": "盘搜",
                }
            )
        self.assertEqual([source["name"] for source in detail["sources"]], ["盘搜"])
        self.assertEqual(detail["total"], 1)

    def test_tv_subscription_following_progress_groups_green_episodes(self) -> None:
        self.service.add_subscription(
            {"tmdb_id": "203367", "media_type": "tv", "title": "长安的荔枝"}
        )
        self.service.update_subscription_automation_settings({"check": {"enabled": True}})
        self.service._save_subscription_state(
            "tv-203367",
            {
                "last_check_at": "2026-12-21T08:00:00+00:00",
                "last_result": "ok",
                "last_message": "找到 3 条资源",
                "seen_episodes": ["S01E01", "S01E02", "S02E01"],
            },
        )
        item = next(
            row
            for row in self.service.get_subscriptions()["items"]
            if row["id"] == "tv-203367"
        )
        progress = item["progress"]
        self.assertEqual(progress["status"], "tracking")
        self.assertEqual(progress["status_label"], "追更中")
        self.assertEqual(progress["episode_count"], 3)
        self.assertEqual(progress["latest"], "S02E01")
        self.assertEqual(
            [(season["season"], [ep["label"] for ep in season["episodes"]]) for season in progress["seasons"]],
            [
                (1, ["S01E01", "S01E02"]),
                (2, ["S02E01"]),
            ],
        )
        self.assertEqual(
            self.service._extract_tv_episode_markers("测试剧 S01E01-E03 第2季第5集 全4集"),
            ["S01E01", "S01E02", "S01E03", "S02E01", "S02E02", "S02E03", "S02E04", "S02E05"],
        )

    def test_manual_subscription_check_updates_following_progress(self) -> None:
        self.service.add_subscription(
            {"tmdb_id": "203367", "media_type": "tv", "title": "长安的荔枝"}
        )
        state = {
            "last_check_at": "2026-12-21T09:00:00+00:00",
            "last_result": "ok",
            "last_message": "找到 1 条资源",
            "seen_episodes": ["S01E01", "S01E02"],
        }
        with patch.object(
            self.service, "_check_subscription_once", return_value=(state, 1)
        ) as check:
            result = self.service.check_subscription_now({"id": "tv-203367"})
        check.assert_called_once()
        self.assertTrue(result["ok"])
        item = next(
            row for row in result["subscriptions"]["items"] if row["id"] == "tv-203367"
        )
        self.assertEqual(item["progress"]["episodes"], ["S01E01", "S01E02"])

    def test_guanying_captcha_flow(self) -> None:
        self.service.update_subscription_settings(
            {
                "providers": {
                    "观影": {
                        "enabled": True,
                        "base_url": "https://movie.example.com",
                        "username": "user",
                        "password": "pass",
                    }
                }
            }
        )
        with patch(
            "app.service._guanying_captcha_fetch",
            return_value=(True, {"image": "data:image/jpeg;base64,abc", "text": "验证码", "width": 420, "height": 240}),
        ):
            started = self.service.start_guanying_captcha({"fields": {}})
        self.assertTrue(started["need_captcha"])
        self.assertTrue(started["captcha"]["id"])
        self.assertEqual(started["captcha"]["text"], "验证码")
        captcha_id = started["captcha"]["id"]
        with (
            patch("app.service._guanying_captcha_check", return_value=(True, "")) as check,
            patch("app.service._guanying_login", return_value=(True, "观影账号登录通过", None)),
        ):
            verified = self.service.verify_guanying_captcha(
                {"captcha_id": captcha_id, "points": [[20, 30], [40, 50], [60, 70]]}
            )
        self.assertTrue(verified["ok"])
        self.assertEqual(verified["message"], "观影账号登录通过")
        passed_info = check.call_args.args[2]
        self.assertEqual(passed_info, "20,30-40,50-60,70;350;200")

    def test_discover_subscriptions_builds_tmdb_filters(self) -> None:
        class FakeSettings(dict):
            def get(self, key, default=None):
                if key == "tmdb_api_key":
                    return "key"
                return super().get(key, default)

        def fake_request(path, params, settings, proxy):
            return {
                "total_pages": 5,
                "total_results": 100,
                "results": [
                    {
                        "id": 100 if path.endswith("movie") else 200,
                        "title" if path.endswith("movie") else "name": "筛选结果",
                        "release_date" if path.endswith("movie") else "first_air_date": "2024-01-01",
                        "vote_average": 7.8,
                        "poster_path": "/p.jpg",
                        "overview": "简介",
                        "popularity": 10,
                    }
                ]
            }

        with (
            patch.object(
                self.service,
                "get_settings",
                return_value=FakeSettings(
                    tmdb_image_url="https://image.tmdb.org",
                    tmdb_language="zh-CN",
                ),
            ),
            patch.object(
                organizer, "_tmdb_request", side_effect=fake_request
            ) as request,
        ):
            movie = self.service.discover_subscriptions(
                {
                    "media_type": "movie",
                    "genre": "action",
                    "country": "CN",
                    "year": "2024",
                    "sort": "rating",
                }
            )
            both = self.service.discover_subscriptions(
                {"media_type": "all", "sort": "newest"}
            )
            second = self.service.discover_subscriptions(
                {"media_type": "movie", "page": 2}
            )
        self.assertEqual(movie["total"], 1)
        first_params = request.call_args_list[0].args[1]
        self.assertEqual(request.call_args_list[0].args[0], "/discover/movie")
        self.assertEqual(first_params["with_genres"], "28")
        self.assertEqual(first_params["with_origin_country"], "CN")
        self.assertEqual(first_params["primary_release_year"], "2024")
        self.assertEqual(first_params["sort_by"], "vote_average.desc")
        self.assertEqual(both["total"], 2)
        self.assertTrue(movie["has_more"])
        self.assertEqual(movie["total_pages"], 5)
        self.assertEqual(second["page"], 2)
        self.assertEqual(second["total_available"], 100)
        self.assertTrue(second["has_more"])
        self.assertEqual(request.call_args_list[-1].args[1]["page"], 2)
        self.assertEqual(
            [call.args[0] for call in request.call_args_list[1:3]],
            ["/discover/movie", "/discover/tv"],
        )


if __name__ == "__main__":
    unittest.main()
