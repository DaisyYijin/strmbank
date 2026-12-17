from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.p115_sync import P115LifeSource, reconcile_missing_entries, sync_media


class FakeSource:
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
        self.full: bool | None = None
        self.checkpoint_time: int | None = None
        self.pickcode_calls: list[str] = []

    def iter_events(self, *, full: bool, checkpoint_time: int):
        self.full = full
        self.checkpoint_time = checkpoint_time
        return iter(self.events)

    def parent_path(self, parent_id: object) -> str:
        return self.parent_paths.get(str(parent_id), "")

    def file_path(self, file_id: object) -> str:
        return self.paths[str(file_id)]

    def pickcode(self, file_id: object) -> str:
        self.pickcode_calls.append(str(file_id))
        return self.pickcodes[str(file_id)]

    def download_bytes(self, pickcode: str) -> bytes:
        return self.downloads[pickcode]


class P115LifeSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-sync-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.output = self.root / "out"
        self.sync_config = {
            "source_path": "/电影",
            "exclude_patterns": "",
            "overwrite": 1,
        }

    def full_events(self) -> list[dict]:
        return [
            {
                "id": 10,
                "type": 2,
                "file_id": "v1",
                "parent_id": "d1",
                "file_name": "a.mp4",
                "sha1": "sv",
                "update_time": 1000,
            },
            {
                "id": 9,
                "type": 1,
                "file_id": "i1",
                "parent_id": "d1",
                "file_name": "a.jpg",
                "sha1": "si",
                "update_time": 999,
            },
            {
                "id": 8,
                "type": 2,
                "file_id": "n1",
                "parent_id": "d1",
                "file_name": "a.nfo",
                "sha1": "sn",
                "update_time": 998,
            },
        ]

    def full_source(self) -> FakeSource:
        return FakeSource(
            self.full_events(),
            paths={
                "v1": "/电影/科幻/a.mp4",
                "i1": "/电影/科幻/a.jpg",
                "n1": "/电影/科幻/a.nfo",
            },
            pickcodes={"v1": "pv", "i1": "pi", "n1": "pn"},
            downloads={"pi": b"poster-bytes", "pn": b"nfo-bytes"},
        )

    def run_full(self) -> tuple[dict, FakeSource]:
        source = self.full_source()
        result = sync_media(
            source,
            self.sync_config,
            [],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        return result, source

    def test_full_sync_writes_strm_image_and_data(self) -> None:
        result, source = self.run_full()
        self.assertTrue(source.full)
        self.assertEqual(source.checkpoint_time, 0)
        self.assertEqual(result["events"], 3)
        self.assertEqual(result["created"], 3)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["checkpoint_time"], 1000)
        self.assertEqual(result["checkpoint_id"], 10)
        strm = self.output / "科幻" / "a.strm"
        self.assertEqual(
            strm.read_text(encoding="utf-8"),
            "http://127.0.0.1:6086/s/%E7%A7%91%E5%B9%BB/a.mp4\n",
        )
        self.assertEqual((self.output / "科幻" / "a.jpg").read_bytes(), b"poster-bytes")
        self.assertEqual((self.output / "科幻" / "a.nfo").read_bytes(), b"nfo-bytes")
        self.assertEqual({entry["kind"] for entry in result["entries_upserted"]}, {"video", "image", "data"})

    def test_full_sync_is_idempotent(self) -> None:
        first, _ = self.run_full()
        source = self.full_source()
        second = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["updated"], 0)
        self.assertEqual(second["skipped"], 3)
        self.assertEqual(second["failed"], 0)
        self.assertEqual(len(second["entries_upserted"]), 3)

    def test_full_sync_uses_direct_format_and_respects_existing_skip(self) -> None:
        source = self.full_source()
        result = sync_media(
            source,
            self.sync_config,
            [],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
            strm_format="pick_code_name",
            strm_keep_ext=True,
            strm_exist="overwrite",
        )
        self.assertEqual(result["created"], 3)
        strm = self.output / "科幻" / "a.strm"
        self.assertEqual(
            strm.read_text(encoding="utf-8"),
            "http://127.0.0.1:6086/d/pv.mp4?/a.mp4\n",
        )
        strm.write_text("keep-local\n", encoding="utf-8")
        second = sync_media(
            self.full_source(),
            self.sync_config,
            result["entries_upserted"],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
            strm_format="pick_code",
            strm_keep_ext=False,
            strm_exist="skip",
        )
        self.assertEqual(second["updated"], 0)
        self.assertEqual(strm.read_text(encoding="utf-8"), "keep-local\n")
        self.assertEqual(second["skipped"], 3)
        self.assertEqual(second["failed"], 0)
        self.assertEqual(len(second["entries_upserted"]), 3)

    def test_incremental_move_and_delete(self) -> None:
        first, _ = self.run_full()
        entries = first["entries_upserted"]
        move_source = FakeSource(
            [
                {
                    "id": 20,
                    "type": 24,
                    "file_id": "v1",
                    "parent_id": "d1",
                    "file_name": "b.mp4",
                    "sha1": "sv",
                    "update_time": 2000,
                }
            ],
            parent_paths={"d1": "/电影/科幻"},
            paths={"v1": "/电影/科幻/b.mp4"},
            pickcodes={"v1": "pv"},
        )
        moved = sync_media(
            move_source,
            self.sync_config,
            entries,
            full=False,
            checkpoint_time=1000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(move_source.checkpoint_time, 1000)
        self.assertTrue((self.output / "科幻" / "b.strm").exists())
        self.assertFalse((self.output / "科幻" / "a.strm").exists())
        self.assertEqual(moved["entries_upserted"][0]["file_id"], "v1")

        delete_source = FakeSource(
            [
                {
                    "id": 30,
                    "type": 22,
                    "file_id": "v1",
                    "parent_id": "d1",
                    "file_name": "b.mp4",
                    "update_time": 3000,
                }
            ]
        )
        deleted = sync_media(
            delete_source,
            self.sync_config,
            moved["entries_upserted"],
            full=False,
            checkpoint_time=2000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertIn("v1", deleted["entries_removed"])
        self.assertFalse((self.output / "科幻" / "b.strm").exists())
        self.assertGreaterEqual(deleted["deleted"], 1)

    def test_incremental_downloads_changed_image(self) -> None:
        first, _ = self.run_full()
        source = FakeSource(
            [
                {
                    "id": 40,
                    "type": 1,
                    "file_id": "i1",
                    "parent_id": "d1",
                    "file_name": "a.jpg",
                    "sha1": "si-new",
                    "update_time": 4000,
                }
            ],
            parent_paths={"d1": "/电影/科幻"},
            paths={"i1": "/电影/科幻/a.jpg"},
            pickcodes={"i1": "pi"},
            downloads={"pi": b"new-poster"},
        )
        result = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=False,
            checkpoint_time=1000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(result["updated"], 1)
        self.assertEqual((self.output / "科幻" / "a.jpg").read_bytes(), b"new-poster")
        updated = next(item for item in result["entries_upserted"] if item["file_id"] == "i1")
        self.assertEqual(updated["sha1"], "si-new")

    def test_incremental_removes_file_moved_outside_source(self) -> None:
        first, _ = self.run_full()
        source = FakeSource(
            [
                {
                    "id": 50,
                    "type": 5,
                    "file_id": "i1",
                    "parent_id": "d2",
                    "file_name": "a.jpg",
                    "sha1": "si",
                    "update_time": 5000,
                }
            ],
            parent_paths={"d2": "/音乐"},
        )
        result = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=False,
            checkpoint_time=1000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertIn("i1", result["entries_removed"])
        self.assertFalse((self.output / "科幻" / "a.jpg").exists())
        self.assertEqual(source.pickcode_calls, [])

    def test_deleted_directory_removes_tracked_children(self) -> None:
        first, _ = self.run_full()
        source = FakeSource(
            [
                {
                    "id": 60,
                    "type": 22,
                    "file_id": "dir-sci-fi",
                    "parent_id": "d0",
                    "file_name": "科幻",
                    "update_time": 6000,
                }
            ],
            parent_paths={"d0": "/电影"},
        )
        result = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=False,
            checkpoint_time=1000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(set(result["entries_removed"]), {"v1", "i1", "n1"})
        self.assertFalse((self.output / "科幻" / "a.strm").exists())
        self.assertFalse((self.output / "科幻" / "a.jpg").exists())
        self.assertFalse((self.output / "科幻" / "a.nfo").exists())
        self.assertGreaterEqual(result["deleted"], 3)

    def test_deleted_directory_falls_back_to_name_when_parent_path_missing(self) -> None:
        first, _ = self.run_full()
        source = FakeSource(
            [
                {
                    "id": 61,
                    "type": 22,
                    "file_id": "dir-deleted",
                    "parent_id": "unknown-parent",
                    "file_name": "科幻",
                    "update_time": 6000,
                }
            ],
            parent_paths={},
        )
        result = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=False,
            checkpoint_time=1000,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(result["delete_events"], 1)
        self.assertEqual(set(result["entries_removed"]), {"v1", "i1", "n1"})
        self.assertFalse((self.output / "科幻" / "a.strm").exists())

    def test_reconcile_missing_entries_removes_stale_local_files(self) -> None:
        first, _ = self.run_full()
        result = reconcile_missing_entries(
            self.output,
            first["entries_upserted"],
            {"科幻/other.mp4"},
        )
        self.assertEqual(set(result["entries_removed"]), {"v1", "i1", "n1"})
        self.assertGreaterEqual(result["deleted"], 3)
        self.assertFalse((self.output / "科幻" / "a.strm").exists())

    def test_duplicate_video_stems_are_conflicts(self) -> None:
        source = FakeSource(
            [
                {
                    "id": 71,
                    "type": 2,
                    "file_id": "v1",
                    "parent_id": "d1",
                    "file_name": "x.mp4",
                    "update_time": 100,
                },
                {
                    "id": 72,
                    "type": 2,
                    "file_id": "v2",
                    "parent_id": "d1",
                    "file_name": "x.mkv",
                    "update_time": 101,
                },
            ],
            paths={
                "v1": "/电影/x.mp4",
                "v2": "/电影/x.mkv",
            },
            pickcodes={"v1": "p1", "v2": "p2"},
        )
        result = sync_media(
            source,
            self.sync_config,
            [],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions=set(),
            data_extensions=set(),
        )
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(len(result["issues"]), 1)

    def test_missing_file_from_stale_log_drops_entry_without_failing(self) -> None:
        first, _ = self.run_full()
        source = self.full_source()

        def missing_path(file_id: object) -> str:
            raise FileNotFoundError(str(file_id))

        source.file_path = missing_path  # type: ignore[method-assign]
        result = sync_media(
            source,
            self.sync_config,
            first["entries_upserted"],
            full=True,
            checkpoint_time=0,
            gateway_public_url="http://127.0.0.1:6086",
            output_root=self.output,
            video_extensions={".mp4", ".mkv"},
            image_extensions={".jpg", ".png"},
            data_extensions={".nfo", ".srt"},
        )
        self.assertEqual(result["failed"], 0)
        self.assertEqual(set(result["entries_removed"]), {"v1", "i1", "n1"})
        self.assertFalse((self.output / "科幻" / "a.strm").exists())

    def test_life_source_wrapper_forwards_options_and_caches_parent_paths(self) -> None:
        calls = {"iter": [], "path": []}

        class FakeClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

            def to_pickcode(self, file_id: str) -> str:
                return "p" + file_id

        def fake_iter(client, **kwargs):
            calls["iter"].append((client, kwargs))
            yield {"client": client, **kwargs}

        def fake_get_path(client, file_id, **kwargs):
            calls["path"].append((client, file_id, kwargs))
            return "/电影/科幻"

        with patch(
            "app.p115_sync._load_life_tools",
            return_value=(FakeClient, fake_iter, fake_get_path),
        ):
            source = P115LifeSource("UID=1_A1; CID=cid", cooldown=0)
            events = list(source.iter_events(full=False, checkpoint_time=123))
        self.assertEqual(events[0]["from_id"], 0)
        self.assertEqual(events[0]["from_time"], 123)
        self.assertIsNone(events[0]["ignore_types"])
        self.assertTrue(events[0]["yield_latest"])
        self.assertEqual(events[0]["cooldown"], 0)
        self.assertEqual(events[0]["client"].cookies, "UID=1_A1; CID=cid")
        self.assertEqual(calls["iter"][0][1]["app"], "android")

        with patch(
            "app.p115_sync._load_life_tools",
            return_value=(FakeClient, fake_iter, fake_get_path),
        ):
            source = P115LifeSource("UID=1_A1; CID=cid", cooldown=0)
            list(
                source.iter_events(
                    full=False, checkpoint_time=123, checkpoint_id=456
                )
            )
        self.assertEqual(calls["iter"][-1][1]["from_id"], 456)
        self.assertEqual(calls["iter"][-1][1]["from_time"], 123)

        with patch(
            "app.p115_sync._load_life_tools",
            return_value=(FakeClient, fake_iter, fake_get_path),
        ):
            source = P115LifeSource("UID=1_A1; CID=cid")
            self.assertEqual(source.parent_path("d1"), "/电影/科幻")
            self.assertEqual(source.parent_path("d1"), "/电影/科幻")
            self.assertEqual(source.parent_path(0), "")
            self.assertEqual(source.pickcode("5"), "p5")
        self.assertEqual(len(calls["path"]), 1)
        self.assertEqual(calls["path"][0][1], "d1")
        self.assertFalse(calls["path"][0][2]["ensure_file"])

    def test_life_source_falls_back_to_web_when_app_fails(self) -> None:
        calls: list[str] = []

        class FakeClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

        def fake_iter(client, **kwargs):
            calls.append(kwargs["app"])
            if kwargs["app"] == "android":
                raise RuntimeError("android behavior endpoint unavailable")
            yield {"id": 1, "type": 2, "file_id": "f1"}

        with patch(
            "app.p115_sync._load_life_tools",
            return_value=(FakeClient, fake_iter, lambda *args, **kwargs: ""),
        ), self.assertLogs("strmbank", level="WARNING") as captured:
            source = P115LifeSource("UID=1_A1; CID=cid", cooldown=0)
            events = list(source.iter_events(full=True, checkpoint_time=0))
        self.assertEqual([event["id"] for event in events], [1])
        self.assertEqual(calls, ["android", "web"])
        self.assertTrue(any("切换 web" in line for line in captured.output))

    def test_life_source_falls_back_when_android_returns_no_events(self) -> None:
        calls: list[str] = []

        class FakeClient:
            def __init__(self, cookies: str):
                self.cookies = cookies

        def fake_iter(client, **kwargs):
            calls.append(kwargs["app"])
            if kwargs["app"] == "android":
                if False:
                    yield {}
                return
            yield {"id": 2, "type": 2, "file_id": "f2"}

        with patch(
            "app.p115_sync._load_life_tools",
            return_value=(FakeClient, fake_iter, lambda *args, **kwargs: ""),
        ):
            source = P115LifeSource("UID=1_A1; CID=cid", cooldown=0)
            events = list(source.iter_events(full=False, checkpoint_time=123))
        self.assertEqual([event["id"] for event in events], [2])
        self.assertEqual(calls, ["android", "web"])


if __name__ == "__main__":
    unittest.main()
