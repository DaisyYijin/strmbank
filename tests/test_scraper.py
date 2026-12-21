from __future__ import annotations

import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app import organizer, scraper
from app.config import load_config
from app.service import AppService


class ScraperTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-scraper-")
        self.root = Path(self._tmp.name) / "media"
        self.root.mkdir()
        self.settings = {
            "tmdb_api_key": "key",
            "tmdb_base_url": "https://api.themoviedb.org",
            "tmdb_image_url": "https://image.tmdb.org",
            "tmdb_language": "zh-CN",
        }

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_scrape_movie_and_tv_generates_nfo(self) -> None:
        (self.root / "电影").mkdir()
        (self.root / "电影" / "钢铁侠.2008.1080p.BluRay.mkv").write_bytes(b"movie")
        (self.root / "剧集").mkdir()
        (self.root / "剧集" / "绝命毒师.S01E01.1080p.mkv").write_bytes(b"episode")
        calls = []

        def fake_tmdb(path, params, settings, proxy):
            calls.append(path)
            if path == "/search/movie":
                return {"results": [{"id": 1726}]}
            if path == "/movie/1726":
                return {
                    "id": 1726,
                    "title": "钢铁侠",
                    "original_title": "Iron Man",
                    "overview": "电影简介",
                    "release_date": "2008-05-02",
                    "runtime": 126,
                    "vote_average": 7.6,
                    "genres": [{"name": "动作"}],
                    "poster_path": "/poster.jpg",
                    "backdrop_path": "/backdrop.jpg",
                    "credits": {"cast": [{"name": "小罗伯特·唐尼", "character": "托尼"}], "crew": [{"job": "Director", "name": "乔恩"}]},
                }
            if path == "/search/tv":
                return {"results": [{"id": 1396}]}
            if path == "/tv/1396":
                return {
                    "id": 1396,
                    "name": "绝命毒师",
                    "original_name": "Breaking Bad",
                    "overview": "剧集简介",
                    "first_air_date": "2008-01-20",
                    "vote_average": 8.9,
                    "genres": [{"name": "剧情"}],
                    "poster_path": "/tvposter.jpg",
                    "backdrop_path": "/tvbackdrop.jpg",
                    "credits": {"cast": []},
                }
            raise AssertionError(path)

        images = []
        with (
            patch.object(organizer, "_tmdb_request", side_effect=fake_tmdb),
            patch.object(
                scraper,
                "_download_image",
                side_effect=lambda url, dest, proxy="": images.append(url) or True,
            ),
        ):
            result = scraper.scrape_directory(
                self.root, self.settings, overwrite=True, limit=10
            )
        self.assertEqual(result["scraped"], 2)
        self.assertEqual(result["failed"], 0)
        movie_nfo = self.root / "电影" / "钢铁侠.2008.1080p.BluRay.nfo"
        tv_nfo = self.root / "剧集" / "tvshow.nfo"
        episode_nfo = self.root / "剧集" / "绝命毒师.S01E01.1080p.nfo"
        self.assertTrue(movie_nfo.is_file())
        self.assertIn("<title>钢铁侠</title>", movie_nfo.read_text(encoding="utf-8"))
        self.assertIn('type="tmdb"', movie_nfo.read_text(encoding="utf-8"))
        self.assertTrue(tv_nfo.is_file())
        self.assertTrue(episode_nfo.is_file())
        self.assertIn("<tvshow>", tv_nfo.read_text(encoding="utf-8"))
        self.assertIn("<episodedetails>", episode_nfo.read_text(encoding="utf-8"))
        self.assertEqual(len(images), 4)
        self.assertTrue(any("w500" in url for url in images))
        self.assertTrue(any("w780" in url for url in images))

    def test_scrape_requires_tmdb_key(self) -> None:
        with self.assertRaises(scraper.ScraperError):
            scraper.scrape_directory(self.root, {"tmdb_api_key": ""})


class ScraperServiceTests(unittest.TestCase):
    def test_start_scrape_runs_in_background_and_saves_result(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="strmbank-scraper-service-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        config = load_config({
            "STRMBANK_CONFIG_DIR": str(root / "config"),
            "STRMBANK_MEDIA_ROOT": str(root / "media"),
            "STRMBANK_LOGO_DIR": str(root / "logo"),
        })
        service = AppService(config)
        self.addCleanup(service.close)
        service.update_settings({"tmdb_api_key": "key"})
        media_dir = root / "media" / "scratch"
        media_dir.mkdir(parents=True)
        fake_result = {
            "media_dir": str(media_dir),
            "scanned": 1,
            "scraped": 1,
            "skipped": 0,
            "failed": 0,
            "videos_found": 1,
            "items": [{"title": "测试电影", "status": "scraped"}],
            "issues": [],
            "progress": {"scanned": 1, "scraped": 1, "skipped": 0, "failed": 0},
        }
        with patch("app.service.scraper.scrape_directory", return_value=fake_result):
            started = service.start_scrape({"media_dir": str(media_dir), "limit": 5})
            self.assertIn("running", started)
            deadline = time.time() + 5
            while time.time() < deadline:
                state = service.get_scraper()
                if not state["running"]:
                    break
                time.sleep(0.02)
            else:
                self.fail("刮削任务未完成")
        self.assertEqual(state["last_run"]["scraped"], 1)
        self.assertEqual(state["last_run"]["media_dir"], str(media_dir))
        self.assertFalse(state["running"])

    def test_scrape_uploads_generated_sidecars_to_115_when_enabled(self) -> None:
        tmp = tempfile.TemporaryDirectory(prefix="strmbank-scraper-upload-")
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        config = load_config({
            "STRMBANK_CONFIG_DIR": str(root / "config"),
            "STRMBANK_MEDIA_ROOT": str(root / "media"),
            "STRMBANK_LOGO_DIR": str(root / "logo"),
        })
        service = AppService(config)
        self.addCleanup(service.close)
        service.update_settings({"tmdb_api_key": "key"})
        saved = service.update_scraper_config(
            {"options": {"upload_to_115": True, "upload_target": "/媒体库"}}
        )
        self.assertTrue(saved["options"]["upload_to_115"])
        self.assertEqual(saved["options"]["upload_target"], "/媒体库")
        media_dir = root / "media" / "scratch"
        movie_dir = media_dir / "电影"
        movie_dir.mkdir(parents=True)
        nfo = movie_dir / "测试电影.nfo"
        poster = movie_dir / "poster.jpg"
        nfo.write_text("nfo", encoding="utf-8")
        poster.write_bytes(b"jpg")
        fake_result = {
            "media_dir": str(media_dir),
            "scanned": 1,
            "scraped": 1,
            "skipped": 0,
            "failed": 0,
            "videos_found": 1,
            "items": [
                {
                    "title": "测试电影",
                    "status": "scraped",
                    "nfo": str(nfo),
                    "images": [str(poster)],
                }
            ],
            "issues": [],
            "progress": {"scanned": 1, "scraped": 1, "skipped": 0, "failed": 0},
        }
        with (
            patch("app.service.scraper.scrape_directory", return_value=fake_result),
            patch.object(service, "p115_cookies", return_value="cookies"),
            patch.object(service, "_default_scraper_upload_target", return_value="/媒体库"),
            patch("app.service.transfer.upload_local_file", return_value={}) as upload,
        ):
            service.start_scrape(
                {
                    "media_dir": str(media_dir),
                    "upload_to_115": True,
                    "upload_target": "/媒体库",
                }
            )
            deadline = time.time() + 5
            while time.time() < deadline:
                state = service.get_scraper()
                if not state["running"]:
                    break
                time.sleep(0.02)
            else:
                self.fail("刮削上传任务未完成")
        self.assertEqual(state["last_run"]["upload"]["uploaded"], 2)
        self.assertEqual(state["last_run"]["upload"]["failed"], 0)
        self.assertEqual(upload.call_count, 2)
        self.assertEqual(upload.call_args_list[0].args[2], "/媒体库/电影")


if __name__ == "__main__":
    unittest.main()
