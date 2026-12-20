from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from app.cloud import SourceError
from app.config import load_config
from app.db import utc_now
from app.emby_delete import plan_emby_delete
from app.service import AppService


class EmbyDeletePlanTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-emby-delete-")
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "media"
        self.root.mkdir()

    def write(self, relative: str) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        return path

    @staticmethod
    def entry(file_id: str, relative: str, kind: str = "video") -> dict:
        return {"file_id": file_id, "output_rel": relative, "kind": kind}

    def plan(
        self,
        item_type: str,
        item_path: Path | str,
        entries: list[dict],
        *,
        season_number: int | None = None,
        item_name: str = "",
    ):
        return plan_emby_delete(
            item_type,
            str(item_path),
            self.root,
            entries,
            {"mp4", "mkv"},
            season_number=season_number,
            item_name=item_name,
        )

    def test_movie_folder_plan_purges_directory_and_sidecar_rows(self) -> None:
        video = self.write("movie/IDPC-018.strm")
        self.write("movie/IDPC-018.nfo")
        self.write("movie/poster.jpg")
        entries = [
            self.entry("video", "movie/IDPC-018.strm"),
            self.entry("nfo", "movie/IDPC-018.nfo", "data"),
            self.entry("poster", "movie/poster.jpg", "image"),
        ]
        plan = self.plan("Movie", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"video", "nfo", "poster"})
        self.assertEqual(plan.files, ())
        self.assertEqual(plan.remove_dir, self.root / "movie")
        self.assertTrue(plan.prune_empty_parents)

    def test_flat_movie_event_only_deletes_matching_stem(self) -> None:
        video = self.write("movies/A.strm")
        nfo = self.write("movies/A.nfo")
        self.write("movies/B.strm")
        entries = [
            self.entry("a-video", "movies/A.strm"),
            self.entry("a-nfo", "movies/A.nfo", "data"),
            self.entry("b-video", "movies/B.strm"),
        ]
        plan = self.plan("Movie", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"a-video", "a-nfo"})
        self.assertEqual(set(plan.files), {video, nfo})
        self.assertIsNone(plan.remove_dir)
        self.assertFalse(plan.prune_empty_parents)

    def test_episode_plan_keeps_other_episodes_and_includes_same_stem_sidecars(
        self,
    ) -> None:
        video = self.write("show/Season 1/Show S01E01.strm")
        nfo = self.write("show/Season 1/Show S01E01.nfo")
        poster = self.write("show/Season 1/Show S01E01-poster.jpg")
        self.write("show/Season 1/Show S01E02.strm")
        entries = [
            self.entry("e01", "show/Season 1/Show S01E01.strm"),
            self.entry("e01-poster", "show/Season 1/Show S01E01-poster.jpg", "image"),
            self.entry("e02", "show/Season 1/Show S01E02.strm"),
        ]
        plan = self.plan("Episode", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"e01", "e01-poster"})
        self.assertEqual(set(plan.files), {video, nfo, poster})
        self.assertIsNone(plan.remove_dir)
        self.assertTrue(plan.prune_empty_parents)

    def test_season_event_requires_a_season_directory(self) -> None:
        self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E02.strm")
        entries = [
            self.entry("e01", "show/Season 1/Show S01E01.strm"),
            self.entry("e02", "show/Season 1/Show S01E02.strm"),
        ]
        season = self.plan(
            "Season",
            self.root / "show/Season 1",
            entries,
            season_number=1,
            item_name="Season 1",
        )
        self.assertIsNotNone(season)
        assert season is not None
        self.assertEqual(season.remove_dir, self.root / "show/Season 1")
        self.assertEqual({row["file_id"] for row in season.entries}, {"e01", "e02"})
        self.assertIsNone(
            self.plan(
                "Season",
                self.root / "show",
                entries,
                season_number=1,
                item_name="Season 1",
            )
        )

    def test_series_plan_removes_whole_folder(self) -> None:
        self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E02.strm")
        entries = [
            self.entry("e01", "show/Season 1/Show S01E01.strm"),
            self.entry("e02", "show/Season 1/Show S01E02.strm"),
        ]
        plan = self.plan(
            "Series", self.root / "show", entries, item_name="Show"
        )
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"e01", "e02"})
        self.assertEqual(plan.remove_dir, self.root / "show")

    def test_untracked_video_blocks_directory_removal(self) -> None:
        video = self.write("movie/A.strm")
        nfo = self.write("movie/A.nfo")
        self.write("movie/B.mkv")
        entries = [
            self.entry("a-video", "movie/A.strm"),
            self.entry("a-nfo", "movie/A.nfo", "data"),
        ]
        plan = self.plan("Movie", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertIsNone(plan.remove_dir)
        self.assertEqual(set(plan.files), {video, nfo})
        self.assertFalse(plan.prune_empty_parents)

    def test_rejects_root_outside_path_unknown_type_and_symlink(self) -> None:
        self.write("movie/A.strm")
        entries = [self.entry("a", "movie/A.strm")]
        outside = Path(self._tmp.name) / "outside.strm"
        outside.write_text("x", encoding="utf-8")
        link = self.root / "link.strm"
        link.symlink_to(self.root / "movie/A.strm")
        self.assertIsNone(self.plan("Movie", self.root, entries))
        self.assertIsNone(self.plan("Movie", outside, entries))
        self.assertIsNone(self.plan("Movie", "", entries))
        self.assertIsNone(self.plan("Unknown", self.root / "movie/A.strm", entries))
        self.assertIsNone(self.plan("Movie", link, entries))

    def test_sibling_with_common_prefix_is_not_deleted(self) -> None:
        video = self.write("movies/Spider.strm")
        self.write("movies/Spider-Man.strm")
        self.write("movies/Spider-Man.nfo")
        entries = [
            self.entry("spider", "movies/Spider.strm"),
            self.entry("spider-man", "movies/Spider-Man.strm"),
            self.entry("spider-man-nfo", "movies/Spider-Man.nfo", "data"),
        ]
        plan = self.plan("Movie", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"spider"})
        self.assertEqual(set(plan.files), {video})

    def test_episode_sibling_with_common_prefix_is_not_deleted(self) -> None:
        video = self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E01-Extended.strm")
        entries = [
            self.entry("e01", "show/Season 1/Show S01E01.strm"),
            self.entry("e01-ext", "show/Season 1/Show S01E01-Extended.strm"),
        ]
        plan = self.plan("Episode", video, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual({row["file_id"] for row in plan.entries}, {"e01"})

    def test_flat_season_event_does_not_delete_other_seasons(self) -> None:
        self.write("show/Show S01E01.strm")
        self.write("show/Show S02E01.strm")
        entries = [
            self.entry("s01", "show/Show S01E01.strm"),
            self.entry("s02", "show/Show S02E01.strm"),
        ]
        self.assertIsNone(
            self.plan(
                "Season",
                self.root / "show",
                entries,
                season_number=1,
                item_name="Season 1",
            )
        )

    def test_series_event_rejects_shared_parent(self) -> None:
        self.write("tv/ShowA/A.strm")
        self.write("tv/ShowB/B.strm")
        entries = [
            self.entry("a", "tv/ShowA/A.strm"),
            self.entry("b", "tv/ShowB/B.strm"),
        ]
        self.assertIsNone(
            self.plan(
                "Series",
                self.root / "tv",
                entries,
                item_name="ShowA",
            )
        )

    def test_deleted_movie_folder_is_not_misread_as_parent_directory(self) -> None:
        self.write("movies/IDPC-018/IDPC-018.strm")
        entries = [self.entry("video", "movies/IDPC-018/IDPC-018.strm")]
        movie = self.root / "movies/IDPC-018"
        (movie / "IDPC-018.strm").unlink()
        movie.rmdir()
        plan = self.plan("Movie", movie, entries)
        self.assertIsNotNone(plan)
        assert plan is not None
        self.assertEqual(plan.remove_dir, movie)
        self.assertEqual({row["file_id"] for row in plan.entries}, {"video"})


class EmbyDeleteServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-emby-delete-service-")
        self.addCleanup(self._tmp.cleanup)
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
        self.output = self.config.media_root / "library"
        self.output.mkdir(parents=True, exist_ok=True)
        self.service.update_sync_config(
            {
                "source_path": "/影视",
                "output_dir": str(self.output),
                "extensions": "mp4,mkv",
                "image_extensions": "jpg",
                "data_extensions": "nfo",
            }
        )

    def write(self, relative: str) -> Path:
        path = self.output / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        return path

    def add_entry(self, file_id: str, relative: str, kind: str = "video") -> None:
        with self.service.db() as conn:
            conn.execute(
                "INSERT INTO media_sync_entries "
                "(file_id, source_rel, output_rel, kind, pickcode, sha1, updated_at) "
                "VALUES (?, ?, ?, ?, '', '', ?)",
                (file_id, relative, relative, kind, utc_now()),
            )

    def entry_count(self) -> int:
        with self.service.db() as conn:
            return int(
                conn.execute("SELECT COUNT(*) FROM media_sync_entries").fetchone()[0]
            )

    def process(self, event: dict, *, delete=None) -> object:
        delete = delete or patch("app.service.cloud.delete_p115_files")
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            delete as cloud_delete,
        ):
            self.service._process_emby_delete_event(event)
        return cloud_delete

    @staticmethod
    def cloud_file_ids(mock: object) -> set[str]:
        return {
            file_id
            for call in mock.call_args_list
            for file_id in call.args[1]
        }

    def test_process_movie_delete_removes_directory_cloud_and_rows(self) -> None:
        video = self.write("movie/IDPC-018.strm")
        self.write("movie/IDPC-018.nfo")
        self.write("movie/poster.jpg")
        self.add_entry("video", "movie/IDPC-018.strm")
        self.add_entry("nfo", "movie/IDPC-018.nfo", "data")
        self.add_entry("poster", "movie/poster.jpg", "image")
        cloud_delete = self.process(
            {"item_type": "Movie", "path": str(video)}
        )
        self.assertFalse(video.parent.exists())
        self.assertEqual(
            self.cloud_file_ids(cloud_delete), {"video", "nfo", "poster"}
        )
        self.assertEqual(self.entry_count(), 0)

    def test_process_episode_delete_keeps_other_episodes(self) -> None:
        video = self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E01.nfo")
        self.write("show/Season 1/Show S01E01-poster.jpg")
        self.write("show/Season 1/Show S01E02.strm")
        self.add_entry("e01", "show/Season 1/Show S01E01.strm")
        self.add_entry(
            "e01-poster", "show/Season 1/Show S01E01-poster.jpg", "image"
        )
        self.add_entry("e02", "show/Season 1/Show S01E02.strm")
        cloud_delete = self.process(
            {"item_type": "Episode", "path": str(video)}
        )
        self.assertFalse(video.exists())
        self.assertFalse((video.parent / "Show S01E01.nfo").exists())
        self.assertTrue((video.parent / "Show S01E02.strm").exists())
        self.assertEqual(
            self.cloud_file_ids(cloud_delete), {"e01", "e01-poster"}
        )
        with self.service.db() as conn:
            remaining = {
                row["file_id"]
                for row in conn.execute(
                    "SELECT file_id FROM media_sync_entries"
                )
            }
        self.assertEqual(remaining, {"e02"})

    def test_cloud_failure_keeps_local_file_and_sync_row(self) -> None:
        video = self.write("movie/IDPC-018.strm")
        self.write("movie/IDPC-018.nfo")
        self.add_entry("video", "movie/IDPC-018.strm")
        self.add_entry("nfo", "movie/IDPC-018.nfo", "data")
        cloud_delete = patch(
            "app.service.cloud.delete_p115_files",
            side_effect=SourceError("boom"),
        )
        self.process({"item_type": "Movie", "path": str(video)}, delete=cloud_delete)
        self.assertTrue(video.exists())
        self.assertTrue((video.parent / "IDPC-018.nfo").exists())
        self.assertEqual(self.entry_count(), 2)

    def test_duplicate_event_is_idempotent(self) -> None:
        video = self.write("movie/IDPC-018.strm")
        self.add_entry("video", "movie/IDPC-018.strm")
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch("app.service.cloud.delete_p115_files") as cloud_delete,
        ):
            self.service._process_emby_delete_event(
                {"item_type": "Movie", "path": str(video)}
            )
            self.service._process_emby_delete_event(
                {"item_type": "Movie", "path": str(video)}
            )
        self.assertEqual(cloud_delete.call_count, 1)
        self.assertEqual(self.entry_count(), 0)

    def test_missing_p115_login_skips_delete(self) -> None:
        video = self.write("movie/IDPC-018.strm")
        self.add_entry("video", "movie/IDPC-018.strm")
        with (
            patch.object(self.service, "p115_cookies", return_value=""),
            patch("app.service.cloud.delete_p115_files") as cloud_delete,
        ):
            self.service._process_emby_delete_event(
                {"item_type": "Movie", "path": str(video)}
            )
        cloud_delete.assert_not_called()
        self.assertTrue(video.exists())
        self.assertEqual(self.entry_count(), 1)

    def test_missing_local_file_still_removes_cloud_and_row(self) -> None:
        video = self.write("show/Season 1/Show S01E01.strm")
        self.add_entry("e01", "show/Season 1/Show S01E01.strm")
        video.unlink()
        cloud_delete = self.process(
            {"item_type": "Episode", "path": str(video)}
        )
        self.assertEqual(self.cloud_file_ids(cloud_delete), {"e01"})
        self.assertEqual(self.entry_count(), 0)

    def test_emby_delete_queue_worker_processes_event(self) -> None:
        done = threading.Event()

        def process(event: dict) -> None:
            done.set()

        with patch.object(
            self.service,
            "_process_emby_delete_event",
            side_effect=process,
        ):
            self.service._enqueue_emby_delete(
                {"item_type": "Movie", "path": "/media/movie.strm"}
            )
            self.assertTrue(done.wait(2))

    def test_process_series_delete_removes_folder_and_rows(self) -> None:
        self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E02.strm")
        self.add_entry("e01", "show/Season 1/Show S01E01.strm")
        self.add_entry("e02", "show/Season 1/Show S01E02.strm")
        cloud_delete = self.process(
            {
                "item_type": "Series",
                "path": str(self.output / "show"),
                "item_name": "show",
            }
        )
        self.assertFalse((self.output / "show").exists())
        self.assertEqual(self.cloud_file_ids(cloud_delete), {"e01", "e02"})
        self.assertEqual(self.entry_count(), 0)

    def test_process_flat_season_event_skips_other_seasons(self) -> None:
        first = self.write("show/Show S01E01.strm")
        second = self.write("show/Show S02E01.strm")
        self.add_entry("s01", "show/Show S01E01.strm")
        self.add_entry("s02", "show/Show S02E01.strm")
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch("app.service.cloud.delete_p115_files") as cloud_delete,
        ):
            self.service._process_emby_delete_event(
                {
                    "item_type": "Season",
                    "path": str(self.output / "show"),
                    "item_name": "Season 1",
                    "season_number": 1,
                }
            )
        cloud_delete.assert_not_called()
        self.assertTrue(first.exists())
        self.assertTrue(second.exists())
        self.assertEqual(self.entry_count(), 2)

    def test_process_event_outside_output_is_skipped(self) -> None:
        self.add_entry("video", "movie/IDPC-018.strm")
        with (
            patch.object(self.service, "p115_cookies", return_value="cookies"),
            patch("app.service.cloud.delete_p115_files") as cloud_delete,
        ):
            self.service._process_emby_delete_event(
                {
                    "item_type": "Movie",
                    "path": str(self.config.media_root / "outside.strm"),
                }
            )
        cloud_delete.assert_not_called()
        self.assertEqual(self.entry_count(), 1)
