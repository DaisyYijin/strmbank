from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import organizer
from app.config import load_config
from app.service import AppService


class OrganizerModuleTests(unittest.TestCase):
    def test_parse_movie_and_episode_names(self) -> None:
        movie = organizer.parse_media_filename(
            "钢铁侠.2008.1080p.BluRay.x264-TnT.mkv"
        )
        self.assertEqual(movie["title"], "钢铁侠")
        self.assertEqual(movie["year"], 2008)
        self.assertEqual(movie["media_type"], "movie")
        self.assertEqual(movie["resolution"], "1080")
        self.assertEqual(movie["source"], "bluray")
        self.assertEqual(movie["group"], "TnT")
        episode = organizer.parse_media_filename(
            "绝命毒师.S01E02.2160p.WEB-DL.mkv"
        )
        self.assertEqual(episode["title"], "绝命毒师")
        self.assertEqual(episode["media_type"], "tv")
        self.assertEqual(episode["season"], 1)
        self.assertEqual(episode["episode"], 2)

    def test_category_rules_and_template_rendering(self) -> None:
        rules = organizer.parse_category_rules(
            "电影/动画电影 | type=movie | genre=动画,动漫\n"
            "电影/华语电影 | type=movie | lang=zh,cn\n"
            "电影/未分类 | type=movie"
        )
        item = {
            "media_type": "movie",
            "genres": ["动画"],
            "original_language": "ja",
        }
        self.assertEqual(
            organizer._select_category(item, rules), "电影/动画电影"
        )
        item["genres"] = []
        item["original_language"] = "zh"
        self.assertEqual(
            organizer._select_category(item, rules), "电影/华语电影"
        )
        item["original_language"] = ""
        self.assertEqual(
            organizer._select_category(item, rules), "电影/未分类"
        )
        self.assertEqual(
            organizer._render_template(
                "{title} ({year})/Season {season:02d}",
                {"title": "测试剧", "year": "", "season": 1},
            ),
            "测试剧/Season 01",
        )
        self.assertEqual(
            organizer._render_template(
                "{title.upper()} - S{season:02d}",
                {"title": "Breaking Bad", "season": 1},
            ),
            "BREAKING BAD - S01",
        )
        self.assertEqual(
            organizer._render_template(
                "{title.lower().replace(' ', '.')}",
                {"title": "Iron Man"},
            ),
            "iron.man",
        )

    def test_config_validation(self) -> None:
        config = organizer.merge_organizer_config(
            None,
            {
                "directories": {
                    "source_dirs": "/media/待整理\n/media/下载",
                    "extensions": "mkv, mp4",
                },
                "wash": {"mode": "always"},
                "ai": {
                    "enabled": True,
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "qwen",
                },
            },
        )
        self.assertEqual(
            config["directories"]["source_dirs"],
            ["/media/待整理", "/media/下载"],
        )
        self.assertEqual(config["directories"]["extensions"], ".mkv,.mp4")
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"rename": {"movie_file": "../escape"}}
            )
        with self.assertRaises(ValueError):
            organizer.merge_organizer_config(
                config, {"category": {"rules": "bad | unknown=1"}}
            )

    def test_tmdb_lookup_enriches_metadata(self) -> None:
        def fake_request(path, params, settings, proxy):
            if path == "/search/movie":
                return {
                    "results": [
                        {
                            "id": 1726,
                            "title": "钢铁侠",
                            "release_date": "2008-04-30",
                            "original_language": "en",
                            "genre_ids": [28, 878],
                        }
                    ]
                }
            if path == "/genre/movie/list":
                return {
                    "genres": [
                        {"id": 28, "name": "动作"},
                        {"id": 878, "name": "科幻"},
                    ]
                }
            return {}

        parsed = organizer.parse_media_filename("钢铁侠.2008.1080p.mkv")
        with patch.object(organizer, "_tmdb_request", side_effect=fake_request):
            metadata = organizer._tmdb_lookup(
                parsed,
                {"tmdb_api_key": "test-key", "tmdb_base_url": "https://api.themoviedb.org"},
                "",
                {},
            )
        self.assertIsNotNone(metadata)
        self.assertEqual(metadata["title"], "钢铁侠")
        self.assertEqual(metadata["year"], 2008)
        self.assertEqual(metadata["original_language"], "en")
        self.assertEqual(metadata["genres"], ["动作", "科幻"])

    def test_ai_response_parsing(self) -> None:
        parsed = organizer.parse_media_filename("Unknown.Movie.mkv")
        response = {
            "choices": [
                {
                    "message": {
                        "content": '```json\n{"title":"未知电影","year":2024,"media_type":"movie","genres":["科幻"],"original_language":"en"}\n```'
                    }
                }
            ]
        }
        with patch.object(organizer, "_request_json", return_value=response):
            metadata = organizer._ai_identify(
                parsed,
                {
                    "enabled": True,
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "test-model",
                    "api_key": "",
                },
            )
        self.assertEqual(metadata["title"], "未知电影")
        self.assertEqual(metadata["year"], 2024)
        self.assertEqual(metadata["genres"], ["科幻"])


class OrganizerRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-organizer-")
        self.root = Path(self._tmp.name)
        self.source = self.root / "source"
        self.target = self.root / "media"
        self.existing = self.root / "existing"
        self.redundant = self.root / "redundant"
        self.strm = self.root / "STRM"
        self.source.mkdir()
        self.config = organizer.load_organizer_config(None)
        self.config["directories"].update(
            {
                "source_dirs": [str(self.source)],
                "target_dir": str(self.target),
                "existing_dir": str(self.existing),
                "redundant_dir": str(self.redundant),
                "strm_output_dir": str(self.strm),
                "strm_enabled": True,
            }
        )
        self.settings = {"tmdb_api_key": ""}

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_dry_run_and_actual_move_with_sidecars(self) -> None:
        movie = self.source / "钢铁侠.2008.1080p.BluRay.x264-TnT.mkv"
        subtitle = self.source / "钢铁侠.2008.1080p.BluRay.x264-TnT.srt"
        episode = self.source / "绝命毒师.S01E01.1080p.WEB-DL.mkv"
        unknown = self.source / "S01E01.mkv"
        for path in (movie, subtitle, episode, unknown):
            path.write_bytes(b"x" * 100)
        dry = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=True
        )
        self.assertEqual(dry["scanned"], 3)
        self.assertEqual(dry["moved"], 2)
        self.assertEqual(dry["unrecognized"], 1)
        self.assertTrue(movie.exists())
        self.assertFalse(self.target.exists())

        actual = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(actual["scanned"], 3)
        self.assertEqual(actual["moved"], 2)
        self.assertEqual(actual["unrecognized"], 1)
        self.assertEqual(actual["strm_created"], 2)
        self.assertEqual(actual["strm_failed"], 0)
        self.assertFalse(movie.exists())
        self.assertFalse(episode.exists())
        self.assertTrue((self.target / "电影" / "未分类" / "钢铁侠 (2008)" / "钢铁侠 (2008).mkv").exists())
        self.assertTrue((self.target / "电影" / "未分类" / "钢铁侠 (2008)" / "钢铁侠 (2008).srt").exists())
        self.assertTrue((self.target / "电视剧" / "未分类" / "绝命毒师" / "Season 01" / "绝命毒师 - S01E01.mkv").exists())
        self.assertTrue((self.redundant / "S01E01.mkv").exists())
        movie_target = (
            self.target / "电影" / "未分类" / "钢铁侠 (2008)" / "钢铁侠 (2008).mkv"
        )
        movie_strm = (
            self.strm / "电影" / "未分类" / "钢铁侠 (2008)" / "钢铁侠 (2008).strm"
        )
        self.assertTrue(movie_strm.exists())
        self.assertEqual(
            movie_strm.read_text(encoding="utf-8").strip(),
            movie_target.resolve().as_posix(),
        )
        self.assertTrue(
            (
                self.strm
                / "电视剧"
                / "未分类"
                / "绝命毒师"
                / "Season 01"
                / "绝命毒师 - S01E01.strm"
            ).exists()
        )

    def test_better_version_replaces_existing_and_keeps_old(self) -> None:
        old = (
            self.target
            / "电影"
            / "未分类"
            / "测试电影 (2020)"
            / "测试电影 (2020) 1080p BluRay.mkv"
        )
        old.parent.mkdir(parents=True)
        old.write_bytes(b"old" * 20)
        new = self.source / "测试电影.2020.2160p.BluRay.mkv"
        new.write_bytes(b"new" * 100)
        result = organizer.run_organizer(
            self.config, settings=self.settings, dry_run=False
        )
        self.assertEqual(result["replaced"], 1)
        self.assertEqual(result["strm_created"], 1)
        self.assertFalse(new.exists())
        self.assertTrue(
            (
                self.target
                / "电影"
                / "未分类"
                / "测试电影 (2020)"
                / "测试电影 (2020).mkv"
            ).exists()
        )
        self.assertTrue(
            (
                self.strm
                / "电影"
                / "未分类"
                / "测试电影 (2020)"
                / "测试电影 (2020).strm"
            ).exists()
        )
        self.assertTrue(
            (
                self.existing
                / "电影"
                / "未分类"
                / "测试电影 (2020)"
                / "测试电影 (2020).mkv"
            ).exists()
        )


class OrganizerServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-organizer-service-")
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

    def test_update_organizer_and_dry_run(self) -> None:
        source = Path(self._tmp.name) / "source"
        target = Path(self._tmp.name) / "target"
        existing = Path(self._tmp.name) / "existing"
        redundant = Path(self._tmp.name) / "redundant"
        source.mkdir()
        (source / "示例电影.2021.1080p.WEB-DL.mkv").write_bytes(b"x" * 20)
        saved = self.service.update_organizer(
            {
                "directories": {
                    "source_dirs": str(source),
                    "target_dir": str(target),
                    "existing_dir": str(existing),
                    "redundant_dir": str(redundant),
                }
            }
        )
        self.assertEqual(saved["config"]["directories"]["target_dir"], str(target))
        result = self.service.run_organizer(dry_run=True)
        self.assertTrue(result["last_run"]["dry_run"])
        self.assertEqual(result["last_run"]["moved"], 1)
        self.assertTrue((source / "示例电影.2021.1080p.WEB-DL.mkv").exists())
        self.assertIsNotNone(self.service.get_organizer()["last_run"])

    def test_test_organizer_ai_uses_current_values(self) -> None:
        with patch(
            "app.service.organizer.test_ai", return_value={"ok": True}
        ) as test_ai:
            result = self.service.test_organizer_ai(
                {
                    "api_url": "http://127.0.0.1:11434/v1",
                    "model": "qwen",
                    "api_key": "",
                }
            )
        self.assertTrue(result["ok"])
        test_ai.assert_called_once()
        self.assertEqual(test_ai.call_args.args[0]["model"], "qwen")

    def test_activity_logs_store_and_clear(self) -> None:
        self.service.add_log("整理已完成", "success", "organizer", "详情")
        data = self.service.get_logs(10)
        self.assertEqual(data["logs"][0]["message"], "整理已完成")
        self.assertEqual(data["logs"][0]["source"], "organizer")
        self.assertGreaterEqual(data["total"], 1)
        self.service.clear_logs()
        self.assertEqual(self.service.get_logs(10)["total"], 0)


if __name__ == "__main__":
    unittest.main()
