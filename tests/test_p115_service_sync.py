from __future__ import annotations

import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from app import p115_store
from app.config import load_config
from app.service import AppService, ServiceError


class FakeLifeSource:
    def __init__(
        self,
        events: list[dict],
        *,
        paths: dict[str, str] | None = None,
        parent_paths: dict[str, str] | None = None,
        pickcodes: dict[str, str] | None = None,
        downloads: dict[str, bytes] | None = None,
    ) -> None:
        self.events = events
        self.paths = paths or {}
        self.parent_paths = parent_paths or {}
        self.pickcodes = pickcodes or {}
        self.downloads = downloads or {}
        self.full = None
        self.checkpoint_time = None

    def iter_events(self, *, full: bool, checkpoint_time: int):
        self.full = full
        self.checkpoint_time = checkpoint_time
        return iter(self.events)

    def parent_path(self, parent_id: object) -> str:
        return self.parent_paths.get(str(parent_id), "")

    def file_path(self, file_id: object) -> str:
        return self.paths[str(file_id)]

    def pickcode(self, file_id: object) -> str:
        return self.pickcodes[str(file_id)]

    def download_bytes(self, pickcode: str) -> bytes:
        return self.downloads[pickcode]


class P115ServiceSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-sync-service-")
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
        self.service.remember_gateway_url("http://127.0.0.1:6086")
        p115_store.save_account(
            self.config.config_dir,
            {
                "version": 1,
                "cookies": "UID=1_A1; CID=cid; SEID=seid; KID=kid",
                "app": "android",
                "profile": {"user_id": "1", "user_name": "测试用户"},
                "created_at": "2026-01-01T00:00:00Z",
                "updated_at": "2026-01-01T00:00:00Z",
            },
        )
        self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(self.config.media_root / "Sync"),
                "extensions": ".mp4,.mkv",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )

    def wait_run(self, run_id: int) -> dict:
        deadline = time.time() + 5
        while time.time() < deadline:
            run = self.service.get_run(run_id)
            if run and run["status"] != "running":
                while time.time() < deadline and self.service.run_lock.locked():
                    time.sleep(0.02)
                return run
            time.sleep(0.02)
        self.fail(f"run {run_id} did not finish")

    def test_full_then_incremental_sync_persists_state(self) -> None:
        with self.assertRaises(ServiceError) as context:
            self.service.start_sync("incremental")
        self.assertEqual(context.exception.code, "sync_full_required")

        full_source = FakeLifeSource(
            [],
            downloads={"pi": b"poster"},
        )
        full_entries = [
            {
                "path": "movie.mp4",
                "pickcode": "pv",
                "file_id": "v1",
                "sha1": "sv",
            },
            {
                "path": "poster.jpg",
                "pickcode": "pi",
                "file_id": "i1",
                "sha1": "si",
            },
        ]
        with (
            patch("app.p115_sync.open_source", return_value=full_source),
            patch("app.service.list_p115_entries_webapi", return_value=full_entries),
        ):
            run_id = self.service.start_sync("full")
            run = self.wait_run(run_id)
        self.assertEqual(run["status"], "success", run["message"])
        self.assertEqual(run["mode"], "sync_full")
        self.assertEqual(run["library_name"], "115 媒体同步")
        self.assertEqual(run["total"], 2)
        self.assertEqual(run["created"], 2)
        output = self.config.media_root / "Sync"
        self.assertTrue((output / "movie.strm").exists())
        self.assertEqual((output / "poster.jpg").read_bytes(), b"poster")

        overview = self.service.sync_overview()
        self.assertTrue(overview["config"]["saved"])
        self.assertIsNotNone(overview["state"]["full_ok_at"])
        self.assertGreater(overview["state"]["last_event_time"], 0)
        full_checkpoint = overview["state"]["last_event_time"]
        self.assertEqual(overview["state"]["entries"], {"video": 1, "image": 1, "data": 0, "total": 2})

        incremental_source = FakeLifeSource(
            [
                {
                    "id": 21,
                    "type": 22,
                    "file_id": "v1",
                    "parent_id": "d1",
                    "file_name": "movie.mp4",
                    "update_time": overview["state"]["last_event_time"] + 100,
                }
            ]
        )
        with (
            patch("app.p115_sync.open_source", return_value=incremental_source),
            patch.object(self.service, "notify_event") as notify,
        ):
            run_id = self.service.start_sync("incremental")
            run = self.wait_run(run_id)
        self.assertEqual(run["status"], "success", run["message"])
        self.assertEqual(run["mode"], "sync_incremental")
        self.assertEqual(incremental_source.checkpoint_time, full_checkpoint)
        self.assertFalse((output / "movie.strm").exists())
        self.assertTrue((output / "poster.jpg").exists())
        overview = self.service.sync_overview()
        self.assertGreater(overview["state"]["last_event_time"], full_checkpoint)
        self.assertEqual(overview["state"]["entries"]["video"], 0)
        self.assertEqual(overview["state"]["entries"]["total"], 1)
        self.assertEqual(notify.call_count, 1)
        self.assertIn("增量同步", notify.call_args.args[1])

    def test_incremental_no_change_does_not_notify(self) -> None:
        with (
            patch(
                "app.p115_sync.open_source",
                return_value=FakeLifeSource([], downloads={}),
            ),
            patch("app.service.list_p115_entries_webapi", return_value=[]),
        ):
            run_id = self.service.start_sync("full")
            run = self.wait_run(run_id)
        self.assertEqual(run["status"], "success", run["message"])

        with (
            patch(
                "app.p115_sync.open_source",
                return_value=FakeLifeSource([]),
            ),
            patch.object(self.service, "notify_event") as notify,
            patch.object(self.service, "_organize_after_incremental_sync"),
        ):
            run_id = self.service.start_sync("incremental")
            run = self.wait_run(run_id)
        self.assertEqual(run["status"], "success", run["message"])
        notify.assert_not_called()

    def test_notify_event_guard_drops_empty_incremental_message(self) -> None:
        with patch(
            "app.service.notifications.load_notification_config"
        ) as load_config:
            self.service.notify_event(
                "媒体同步完成",
                "增量同步：自上次同步检查点以来没有新的 115 生活日志事件",
            )
        load_config.assert_not_called()

    def test_incremental_sync_checks_waiting_organizer_directory(self) -> None:
        self.service.update_organizer(
            {
                "directories": {
                    "storage": "p115",
                    "source_dirs": ["/影视整理/等待整理"],
                    "existing_dir": "/影视整理/存在目录",
                    "redundant_dir": "/影视整理/冗余目录",
                }
            }
        )
        with patch.object(
            self.service,
            "run_organizer",
            return_value={
                "scanned": 2,
                "moved": 1,
                "replaced": 0,
                "existing_sha1": 1,
                "unrecognized": 0,
                "failed": 0,
            },
        ) as organize:
            self.service._organize_after_incremental_sync()
        organize.assert_called_once_with(
            dry_run=False, context_label="增量同步后的媒体整理"
        )

    def test_sync_suffix_groups_are_exposed_and_must_not_overlap(self) -> None:
        config = self.service.get_sync_config()
        self.assertTrue(config["saved"])
        self.assertEqual(config["image_extensions"], ".jpg")
        self.assertEqual(config["data_extensions"], ".nfo")
        with self.assertRaises(ServiceError):
            self.service.update_sync_config(
                {
                    "source_path": "/电影",
                    "output_dir": str(self.config.media_root / "Sync"),
                    "extensions": ".mp4,.mkv",
                    "image_extensions": ".mp4",
                    "data_extensions": ".nfo",
                }
            )
        with self.assertRaises(ServiceError):
            self.service.update_sync_config(
                {
                    "source_path": "/电影",
                    "output_dir": str(self.config.media_root / "Sync"),
                    "extensions": ".mp4,.mkv",
                    "image_extensions": ".jpg",
                    "data_extensions": ".srt,.jpg",
                }
            )

    def test_reordering_suffixes_keeps_state_while_changing_set_resets_it(self) -> None:
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO media_sync_state (id, full_last_at, full_last_status, "
                "full_ok_at, updated_at) VALUES (1, ?, 'success', ?, ?)",
                ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
            )
            conn.execute(
                "INSERT INTO media_sync_entries (file_id, source_rel, output_rel, kind, "
                "pickcode, sha1, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    "v1",
                    "movie.mp4",
                    "movie.strm",
                    "video",
                    "pick",
                    "sha",
                    "2026-01-01T00:00:00Z",
                ),
            )
        same_set = self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(self.config.media_root / "Sync"),
                "extensions": ".mkv,.mp4",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )
        self.assertIsNotNone(same_set["state"]["full_ok_at"])
        self.assertEqual(same_set["state"]["entries"]["video"], 1)

        changed_set = self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(self.config.media_root / "Sync"),
                "extensions": ".mkv,.mp4,.avi",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )
        self.assertIsNone(changed_set["state"]["full_ok_at"])
        self.assertEqual(changed_set["state"]["entries"]["total"], 0)

    def test_sync_cron_is_validated_saved_and_preserved_on_config_save(self) -> None:
        saved = self.service.update_sync_cron({"cron_expression": "*/30 * * * *"})
        self.assertEqual(saved["config"]["cron_expression"], "*/30 * * * *")
        self.assertEqual(len(saved["cron_next_runs"]), 5)
        with self.assertRaises(ServiceError):
            self.service.update_sync_cron({"cron_expression": "* * * *"})
        with self.assertRaises(ServiceError):
            self.service.preview_sync_cron("not-a-cron")
        self.assertEqual(len(self.service.preview_sync_cron("*/30 * * * *")), 5)
        self.assertEqual(self.service.preview_sync_cron(""), [])
        overview = self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(self.config.media_root / "Sync"),
                "extensions": ".mp4,.mkv",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )
        self.assertEqual(overview["config"]["cron_expression"], "*/30 * * * *")
        cleared = self.service.update_sync_cron({"cron_expression": ""})
        self.assertEqual(cleared["config"]["cron_expression"], "")
        self.assertEqual(cleared["cron_next_runs"], [])

    def test_scheduled_incremental_runs_once_per_matching_minute(self) -> None:
        local_now = datetime.now().astimezone()
        expression = f"{local_now.minute} {local_now.hour} * * *"
        self.service.update_sync_cron({"cron_expression": expression})
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO media_sync_state (id, full_ok_at, updated_at) "
                "VALUES (1, ?, ?)",
                ("2026-01-01T00:00:00Z", "2026-01-01T00:00:00Z"),
            )
        with patch.object(self.service, "start_sync", return_value=1) as starter:
            self.assertTrue(self.service._check_scheduled_incremental(local_now))
            self.assertFalse(self.service._check_scheduled_incremental(local_now))
        starter.assert_called_once_with("incremental", trigger="schedule")

    def test_sync_output_can_use_local_directory_outside_media_root(self) -> None:
        outside = self.config.config_dir / "sync-output"
        outside.mkdir()
        overview = self.service.update_sync_config(
            {
                "source_path": "/电影",
                "output_dir": str(outside),
                "extensions": ".mp4,.mkv",
                "image_extensions": ".jpg",
                "data_extensions": ".nfo",
            }
        )
        self.assertEqual(overview["config"]["output_dir"], str(outside.resolve()))
        self.assertEqual(
            self.service._resolve_sync_output_directory("/app/media/Sync"),
            (self.config.media_root / "Sync").resolve(),
        )


if __name__ == "__main__":
    unittest.main()
