from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.emby_delete import plan_emby_delete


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
    ):
        return plan_emby_delete(
            item_type,
            str(item_path),
            self.root,
            entries,
            {"mp4", "mkv"},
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
        season = self.plan("Season", self.root / "show/Season 1", entries)
        self.assertIsNotNone(season)
        assert season is not None
        self.assertEqual(season.remove_dir, self.root / "show/Season 1")
        self.assertEqual({row["file_id"] for row in season.entries}, {"e01", "e02"})
        self.assertIsNone(self.plan("Season", self.root / "show", entries))

    def test_series_plan_removes_whole_folder(self) -> None:
        self.write("show/Season 1/Show S01E01.strm")
        self.write("show/Season 1/Show S01E02.strm")
        entries = [
            self.entry("e01", "show/Season 1/Show S01E01.strm"),
            self.entry("e02", "show/Season 1/Show S01E02.strm"),
        ]
        plan = self.plan("Series", self.root / "show", entries)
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
