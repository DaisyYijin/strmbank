from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import transfer
from app.config import load_config
from app.service import AppService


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


if __name__ == "__main__":
    unittest.main()
