from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import emby, organizer


class EmbyLibraryTests(unittest.TestCase):
    def test_refresh_libraries_posts_library_refresh(self) -> None:
        with patch.object(emby, "request_json", return_value={}) as request:
            result = emby.refresh_libraries("http://emby.local:8096", "key")
        self.assertEqual(result, {})
        request.assert_called_once_with(
            "http://emby.local:8096", "key", "POST", "/Library/Refresh"
        )

    def test_categories_use_second_level_names_and_chinese_tmdb_options(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="strmbank-emby-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        (root / "电影" / "动画电影").mkdir(parents=True)
        (root / "电视剧" / "国漫").mkdir(parents=True)
        categories = emby.category_libraries(root, organizer.DEFAULT_CATEGORY_YAML)
        by_name = {item["name"]: item for item in categories}
        self.assertEqual(by_name["动画电影"]["category"], "电影/动画电影")
        self.assertEqual(by_name["动画电影"]["collection_type"], "movies")
        self.assertTrue(by_name["动画电影"]["exists"])
        self.assertEqual(by_name["国漫"]["collection_type"], "tvshows")
        self.assertIn("FC2", by_name)
        options = emby._library_options(by_name["动画电影"])
        self.assertEqual(options["PreferredMetadataLanguage"], "zh")
        self.assertEqual(options["MetadataCountryCode"], "CN")
        type_option = options["TypeOptions"][0]
        self.assertEqual(type_option["MetadataFetchers"], ["TheMovieDb"])
        self.assertEqual(type_option["ImageFetchers"], ["TheMovieDb"])
        self.assertEqual(type_option["MetadataFetcherOrder"], ["TheMovieDb"])

    def test_create_libraries_skips_existing_missing_and_duplicate(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="strmbank-emby-"))
        self.addCleanup(lambda: __import__("shutil").rmtree(root, ignore_errors=True))
        (root / "电影" / "新分类").mkdir(parents=True)
        libraries = [
            {"name": "新分类", "category": "电影/新分类", "media_type": "movie", "collection_type": "movies", "path": str(root / "电影" / "新分类"), "exists": True, "duplicate": False},
            {"name": "已存在", "category": "电影/已存在", "media_type": "movie", "collection_type": "movies", "path": str(root / "电影" / "已存在"), "exists": True, "duplicate": False},
            {"name": "缺目录", "category": "电影/缺目录", "media_type": "movie", "collection_type": "movies", "path": str(root / "电影" / "缺目录"), "exists": False, "duplicate": False},
            {"name": "重复", "category": "电影/重复", "media_type": "movie", "collection_type": "movies", "path": str(root / "电影" / "重复"), "exists": True, "duplicate": True},
        ]
        calls = []
        def fake_request(base, key, method, path, payload=None, **kwargs):
            calls.append((method, path, payload))
            return {}
        with (
            patch.object(emby, "list_virtual_folders", return_value=[{"Name": "已存在"}]),
            patch.object(emby, "request_json", side_effect=fake_request),
        ):
            results = emby.create_libraries("http://emby.local:8096", "key", libraries)
        statuses = {item["name"]: item["status"] for item in results}
        self.assertEqual(statuses, {"新分类": "created", "已存在": "existing", "缺目录": "missing_path", "重复": "duplicate"})
        self.assertEqual(len(calls), 1)
        method, path, payload = calls[0]
        self.assertEqual(method, "POST")
        self.assertIn("name=", path)
        self.assertIn("collectionType=movies", path)
        options = payload["LibraryOptions"]
        self.assertEqual(options["PreferredMetadataLanguage"], "zh")
        self.assertEqual(options["PathInfos"][0]["Path"], str(root / "电影" / "新分类"))
        self.assertEqual(options["TypeOptions"][0]["MetadataFetchers"], ["TheMovieDb"])

    def test_inspect_media_detects_missing_metadata_and_images(self) -> None:
        calls = []

        def fake_request(base, key, method, path, payload=None, **kwargs):
            calls.append((method, path))
            if path == "/System/Info":
                return {"ServerName": "Home Emby", "Version": "4.8.0"}
            if path == "/Items/Counts":
                return {"MovieCount": 2, "SeriesCount": 1, "EpisodeCount": 8}
            if path.startswith("/Items?"):
                return {
                    "TotalRecordCount": 2,
                    "Items": [
                        {
                            "Id": "ok-1",
                            "Name": "完整电影",
                            "Type": "Movie",
                            "Overview": "已有简介",
                            "ProviderIds": {"Tmdb": "1"},
                            "ImageTags": {"Primary": "poster"},
                            "BackdropImageTags": ["backdrop"],
                        },
                        {
                            "Id": "missing-1",
                            "Name": "缺信息剧集",
                            "Type": "Series",
                            "Overview": "",
                            "ProviderIds": {},
                            "ProductionYear": 2025,
                        },
                    ],
                }
            return {}

        with (
            patch.object(emby, "request_json", side_effect=fake_request),
            patch.object(emby, "list_virtual_folders", return_value=[{"Name": "电影"}]),
        ):
            result = emby.inspect_media("http://emby.local:8096", "key")
        self.assertEqual(result["server"]["name"], "Home Emby")
        self.assertEqual(result["counts"]["movies"], 2)
        self.assertEqual(result["scanned_items"], 2)
        self.assertEqual(result["complete_items"], 1)
        self.assertEqual(result["missing_total"], 1)
        self.assertEqual(result["missing_items"][0]["name"], "缺信息剧集")
        self.assertEqual(
            set(result["missing_items"][0]["missing"]),
            {"简介", "外部编号", "海报", "背景图"},
        )
        self.assertTrue(any("IncludeItemTypes=Movie%2CSeries" in path for _, path in calls))

    def test_refresh_item_metadata_keeps_existing_values(self) -> None:
        with patch.object(emby, "request_json", return_value={}) as request:
            emby.refresh_item_metadata("http://emby.local:8096", "key", "item/1")
        path = request.call_args.args[3]
        self.assertTrue(path.startswith("/Items/item%2F1/Refresh?"))
        self.assertIn("ReplaceAllMetadata=false", path)
        self.assertIn("ReplaceAllImages=false", path)
        self.assertIn("MetadataRefreshMode=FullRefresh", path)


if __name__ == "__main__":
    unittest.main()
