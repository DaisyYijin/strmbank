from __future__ import annotations

import base64
import json
import os
import struct
import tempfile
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import Mock, patch

from app import notifications
from app.config import load_config
from app.service import AppService, ServiceError


class QueuedResponse:
    def __init__(self, payload: dict):
        self.status = 200
        self.body = json.dumps(payload).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, limit=-1):
        return self.body


class QueuedOpener:
    def __init__(self, payloads: list[dict]):
        self.payloads = list(payloads)
        self.requests = []

    def open(self, request, timeout=0):
        self.requests.append(request)
        if not self.payloads:
            raise AssertionError("unexpected notification HTTP request")
        return QueuedResponse(self.payloads.pop(0))


class NotificationModuleTests(unittest.TestCase):
    def test_config_validation_and_generated_tokens(self) -> None:
        config = notifications.merge_notification_config(
            notifications.DEFAULT_NOTIFICATIONS,
            {
                "telegram": {"enabled": True, "token": "tg", "chat_id": "100"},
                "qq": {"enabled": True, "target": "200"},
                "emby": {"enabled": True, "events": ["added", "play"]},
            },
        )
        self.assertTrue(config["telegram"]["enabled"])
        self.assertTrue(config["qq"]["event_token"])
        self.assertTrue(config["emby"]["token"])
        with self.assertRaises(ValueError):
            notifications.merge_notification_config(
                config,
                {"wecom": {"enabled": True, "corp_id": "corp"}},
            )
        ignored = notifications.merge_notification_config(
            config, {"emby": {"events": ["not-an-event"]}}
        )
        self.assertNotIn("events", ignored["emby"])

    def test_emby_delete_files_generates_token_without_notification_enabled(
        self,
    ) -> None:
        config = notifications.merge_notification_config(
            None, {"emby": {"delete_files": True}}
        )
        self.assertFalse(config["emby"]["enabled"])
        self.assertTrue(config["emby"]["delete_files"])
        self.assertTrue(config["emby"]["token"])

    def test_send_telegram(self) -> None:
        opener = QueuedOpener([{"ok": True}])
        config = {"token": "123:abc", "chat_id": "42"}
        with patch(
            "app.notifications.urllib.request.build_opener",
            return_value=opener,
        ):
            notifications.send_telegram(config, "hello", proxy="http://127.0.0.1:7890")
        self.assertEqual(len(opener.requests), 1)
        request = opener.requests[0]
        self.assertIn("/bot123:abc/sendMessage", request.full_url)
        form = urllib.parse.parse_qs(request.data.decode("utf-8"))
        self.assertEqual(form["chat_id"], ["42"])
        self.assertEqual(form["text"], ["hello"])

    def test_telegram_get_updates(self) -> None:
        opener = QueuedOpener(
            [{"ok": True, "result": [{"update_id": 7, "message": {"text": "状态"}}]}]
        )
        with patch(
            "app.notifications.urllib.request.build_opener",
            return_value=opener,
        ):
            updates = notifications.telegram_get_updates("123:abc", 6)
        self.assertEqual(updates[0]["update_id"], 7)
        self.assertIn("offset=6", opener.requests[0].full_url)

    def test_dispatch_notifications_to_enabled_channels(self) -> None:
        config = notifications.merge_notification_config(
            notifications.DEFAULT_NOTIFICATIONS,
            {
                "telegram": {"enabled": True, "token": "tg", "chat_id": "100"},
                "wecom": {
                    "enabled": True,
                    "corp_id": "corp",
                    "secret": "secret",
                    "agent_id": "1001",
                },
                "qq": {"enabled": True, "target": "200"},
            },
        )
        with (
            patch("app.notifications.send_telegram") as telegram,
            patch("app.notifications.send_wecom") as wecom,
            patch("app.notifications.send_qq_onebot") as qq,
        ):
            results = notifications.dispatch_notifications(
                config, "标题", "内容", proxy="http://127.0.0.1:7890"
            )
        self.assertEqual(set(results), {"telegram", "wecom", "qq"})
        self.assertTrue(all(item["ok"] for item in results.values()))
        self.assertEqual(telegram.call_args.kwargs["proxy"], "http://127.0.0.1:7890")
        self.assertEqual(wecom.call_args.kwargs["proxy"], "http://127.0.0.1:7890")
        qq.assert_called_once()

    def test_send_wecom(self) -> None:
        opener = QueuedOpener(
            [{"errcode": 0, "access_token": "token-1"}, {"errcode": 0}]
        )
        config = {
            "corp_id": "corp",
            "secret": "secret",
            "agent_id": "1001",
            "api_url": "https://qyapi.weixin.qq.com",
            "to_user": "@all",
        }
        with patch(
            "app.notifications.urllib.request.build_opener",
            return_value=opener,
        ):
            notifications.send_wecom(config, "hello")
        self.assertEqual(len(opener.requests), 2)
        self.assertIn("/cgi-bin/gettoken", opener.requests[0].full_url)
        self.assertIn("/cgi-bin/message/send", opener.requests[1].full_url)
        body = json.loads(opener.requests[1].data.decode("utf-8"))
        self.assertEqual(body["agentid"], 1001)
        self.assertEqual(body["touser"], "@all")

    def test_send_qq_onebot(self) -> None:
        opener = QueuedOpener([{"status": "ok", "retcode": 0}])
        config = {
            "api_url": "http://127.0.0.1:3000",
            "target_type": "group",
            "target": "987654",
            "access_token": "qq-token",
        }
        with patch(
            "app.notifications.urllib.request.build_opener",
            return_value=opener,
        ):
            notifications.send_qq_onebot(config, "hello")
        self.assertEqual(len(opener.requests), 1)
        request = opener.requests[0]
        self.assertTrue(request.full_url.endswith("/send_group_msg"))
        self.assertEqual(request.get_header("Authorization"), "Bearer qq-token")
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(body["group_id"], 987654)
        self.assertEqual(body["message"], "hello")

    def test_emby_event_parsing(self) -> None:
        payload = {
            "Event": "library.new",
            "Item": {
                "Name": "第 1 集",
                "Type": "Episode",
                "SeriesName": "测试剧",
                "ParentIndexNumber": 1,
                "IndexNumber": 2,
                "ProductionYear": 2026,
                "Path": "/media/测试剧/S01E02.mkv",
            },
            "User": {"Name": "admin"},
        }
        event = notifications.parse_emby_event(payload)
        self.assertIsNotNone(event)
        self.assertEqual(event["category"], "added")
        self.assertIn("测试剧", event["title"])
        self.assertIn("第 1 集", event["title"])
        self.assertIn("admin", event["content"])
        self.assertIsNone(
            notifications.parse_emby_event({"Event": "user.authenticated"})
        )

    def test_emby_deleted_event_exposes_item_type_and_path(self) -> None:
        event = notifications.parse_emby_event(
            {
                "Event": "library.deleted",
                "Item": {
                    "Name": "第 1 集",
                    "Type": "Episode",
                    "Path": "/media/测试剧/S01E01.strm",
                },
            }
        )
        self.assertEqual(event["category"], "deleted")
        self.assertEqual(event["item_type"], "Episode")
        self.assertEqual(event["path"], "/media/测试剧/S01E01.strm")

    def test_emby_season_event_exposes_name_and_season_number(self) -> None:
        event = notifications.parse_emby_event(
            {
                "Event": "library.deleted",
                "Item": {
                    "Name": "Season 1",
                    "Type": "Season",
                    "IndexNumber": 1,
                    "Path": "/media/show/Season 1",
                },
            }
        )
        self.assertEqual(event["item_name"], "Season 1")
        self.assertEqual(event["season_number"], 1)

    def test_onebot_message_parsing(self) -> None:
        message = notifications.parse_onebot_message(
            {
                "post_type": "message",
                "message_type": "group",
                "user_id": 10001,
                "group_id": 20002,
                "raw_message": "状态",
            }
        )
        self.assertEqual(message["message_type"], "group")
        self.assertEqual(message["user_id"], "10001")
        self.assertEqual(message["group_id"], "20002")
        self.assertEqual(message["text"], "状态")

    def test_wecom_callback_crypto(self) -> None:
        try:
            from Crypto.Cipher import AES
        except ImportError:
            self.skipTest("pycryptodome is not installed")
        key = os.urandom(32)
        aes_key = base64.b64encode(key).decode("ascii").rstrip("=")
        config = {
            "token": "callback-token",
            "encoding_aes_key": aes_key,
            "corp_id": "corp-test",
        }

        def encrypt(message: str) -> str:
            raw = message.encode("utf-8")
            payload = (
                os.urandom(16)
                + struct.pack(">I", len(raw))
                + raw
                + config["corp_id"].encode("utf-8")
            )
            pad = 32 - (len(payload) % 32)
            payload += bytes([pad]) * pad
            encrypted = AES.new(key, AES.MODE_CBC, key[:16]).encrypt(payload)
            return base64.b64encode(encrypted).decode("ascii")

        timestamp, nonce = "1710000000", "nonce"
        echostr = encrypt("verify-ok")
        signature = notifications._wecom_signature(
            config["token"], timestamp, nonce, echostr
        )
        query = {
            "msg_signature": signature,
            "timestamp": timestamp,
            "nonce": nonce,
            "echostr": echostr,
        }
        self.assertEqual(
            notifications.wecom_verify_callback(config, query), "verify-ok"
        )

        inner = (
            "<xml><FromUserName><![CDATA[user-1]]></FromUserName>"
            "<MsgType><![CDATA[text]]></MsgType>"
            "<Content><![CDATA[帮助]]></Content></xml>"
        )
        encrypted_message = encrypt(inner)
        signature = notifications._wecom_signature(
            config["token"], timestamp, nonce, encrypted_message
        )
        outer = (
            "<xml><ToUserName><![CDATA[corp-test]]></ToUserName>"
            f"<Encrypt><![CDATA[{encrypted_message}]]></Encrypt>"
            "<AgentID>1</AgentID></xml>"
        ).encode("utf-8")
        message = notifications.wecom_parse_message(
            config,
            {
                "msg_signature": signature,
                "timestamp": timestamp,
                "nonce": nonce,
            },
            outer,
        )
        self.assertEqual(message["from_user"], "user-1")
        self.assertEqual(message["content"], "帮助")


class NotificationServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-notify-")
        root = Path(self._tmp.name)
        self.config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(root / "config"),
                "STRMBANK_MEDIA_ROOT": str(root / "media"),
                "STRMBANK_LOGO_DIR": str(root / "logo"),
            }
        )
        self.service = AppService(self.config)
        self.addCleanup(self.service.close)
        self.addCleanup(self._tmp.cleanup)

    def test_wecom_enter_agent_event_does_not_send_unsolicited_help(self) -> None:
        with (
            patch.object(
                self.service,
                "get_notifications",
                return_value={"notifications": {"wecom": {"enabled": True}}},
            ),
            patch(
                "app.service.notifications.wecom_parse_message",
                return_value={
                    "from_user": "user-1",
                    "msg_type": "event",
                    "content": "",
                    "event": "enter_agent",
                    "msg_id": "",
                    "create_time": "1710000000",
                },
            ),
            patch.object(self.service, "notification_command_reply") as reply,
        ):
            result = self.service.handle_wecom_callback("POST", {}, b"<xml/>")
        self.assertEqual(result, "")
        reply.assert_not_called()

    def test_wecom_duplicate_msg_id_replies_only_once(self) -> None:
        message = {
            "from_user": "user-1",
            "msg_type": "text",
            "content": "帮助",
            "event": "",
            "msg_id": "msg-1",
            "create_time": "1710000000",
        }
        with (
            patch.object(
                self.service,
                "get_notifications",
                return_value={"notifications": {"wecom": {"enabled": True}}},
            ),
            patch(
                "app.service.notifications.wecom_parse_message",
                return_value=message,
            ),
            patch.object(
                self.service, "notification_command_reply", return_value="帮助内容"
            ) as reply,
            patch.object(self.service, "_send_wecom_reply"),
            patch("app.service.threading.Thread") as thread,
        ):
            self.service.handle_wecom_callback("POST", {}, b"<xml/>")
            self.service.handle_wecom_callback("POST", {}, b"<xml/>")
        self.assertEqual(reply.call_count, 1)
        self.assertEqual(thread.call_count, 1)

    def test_onebot_duplicate_message_id_is_ignored(self) -> None:
        message = {
            "message_type": "private",
            "message_id": "onebot-1",
            "user_id": "10001",
            "group_id": "",
            "text": "帮助",
        }
        with (
            patch.object(
                self.service,
                "get_notifications",
                return_value={
                    "notifications": {
                        "qq": {"enabled": True, "event_token": "token", "admin": "10001"}
                    }
                },
            ),
            patch("app.service.notifications.parse_onebot_message", return_value=message),
            patch.object(self.service, "notification_command_reply", return_value="帮助内容"),
            patch.object(self.service, "_send_qq_reply"),
            patch("app.service.threading.Thread") as thread,
        ):
            first = self.service.handle_onebot_event("token", {})
            second = self.service.handle_onebot_event("token", {})
        self.assertFalse(first.get("ignored", False))
        self.assertTrue(second.get("ignored"))
        self.assertEqual(thread.call_count, 1)

    def test_notification_settings_and_emby_webhook(self) -> None:
        saved = self.service.update_notifications(
            {
                "emby": {"enabled": True, "events": ["added"]},
            }
        )
        token = saved["notifications"]["emby"]["token"]
        self.assertTrue(token)
        with patch.object(self.service, "notify_event") as notify:
            result = self.service.handle_emby_webhook(
                token,
                {
                    "Event": "library.new",
                    "Item": {"Name": "测试电影", "Type": "Movie"},
                },
            )
        self.assertFalse(result["ignored"])
        notify.assert_called_once()
        with self.assertRaises(ServiceError):
            self.service.handle_emby_webhook("bad-token", {})

    def test_emby_webhook_queues_delete_when_only_delete_files_enabled(
        self,
    ) -> None:
        saved = self.service.update_notifications(
            {"emby": {"delete_files": True}}
        )
        token = saved["notifications"]["emby"]["token"]
        with (
            patch.object(self.service, "_enqueue_emby_delete") as queue_delete,
            patch.object(self.service, "notify_event") as notify,
        ):
            result = self.service.handle_emby_webhook(
                token,
                {
                    "Event": "library.deleted",
                    "Item": {
                        "Name": "测试电影",
                        "Type": "Movie",
                        "Path": "/media/测试电影/测试电影.strm",
                    },
                },
            )
        queue_delete.assert_called_once()
        notify.assert_not_called()
        self.assertTrue(result["delete_queued"])

    def test_emby_webhook_does_not_queue_delete_when_toggle_off(self) -> None:
        saved = self.service.update_notifications(
            {"emby": {"enabled": True}}
        )
        token = saved["notifications"]["emby"]["token"]
        with (
            patch.object(self.service, "_enqueue_emby_delete") as queue_delete,
            patch.object(self.service, "notify_event") as notify,
        ):
            result = self.service.handle_emby_webhook(
                token,
                {
                    "Event": "library.deleted",
                    "Item": {
                        "Name": "测试电影",
                        "Type": "Movie",
                        "Path": "/media/测试电影/测试电影.strm",
                    },
                },
            )
        queue_delete.assert_not_called()
        notify.assert_called_once()
        self.assertFalse(result["delete_queued"])

    def test_test_notification_uses_current_form_values(self) -> None:
        with patch(
            "app.service.notifications.send_telegram"
        ) as sender:
            result = self.service.test_notification(
                "telegram",
                {"token": "bot-token", "chat_id": "123"},
            )
        self.assertTrue(result["ok"])
        sender.assert_called_once()
        self.assertEqual(sender.call_args.args[0]["chat_id"], "123")

    def test_bot_help_command(self) -> None:
        reply = self.service.notification_command_reply("帮助")
        self.assertIn("状态", reply)
        self.assertIn("全量同步", reply)


if __name__ == "__main__":
    unittest.main()
