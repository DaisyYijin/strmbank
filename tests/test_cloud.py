from __future__ import annotations

import unittest

from app.cloud import (
    SourceError,
    list_openlist_files,
    list_source_files,
    list_webdav_files,
    normalize_source_path,
    validate_source_settings,
)
from tests.fake_sources import FakeOpenList, FakeWebDAV


class OpenListTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = FakeOpenList(
            [
                "/Movies/电影 一号.mp4",
                "/Movies/剧集/S01E01.mkv",
                "/Movies/剧集/readme.txt",
                "/Movies/.hidden/secret.mp4",
            ]
        )
        self.source.start()
        self.addCleanup(self.source.stop)

    def test_token_mode_walks_tree_and_skips_hidden_entries(self) -> None:
        files = list_openlist_files(self.source.base_url, "/Movies", "", "test-token")
        self.assertEqual(
            files,
            ["剧集/S01E01.mkv", "剧集/readme.txt", "电影 一号.mp4"],
        )
        list_paths = [item["path"] for item in self.source.requests]
        self.assertIn("/api/fs/list", list_paths)
        self.assertNotIn("/api/auth/login", list_paths)
        self.assertTrue(
            all(
                item["authorization"] == "test-token"
                for item in self.source.requests
                if item["path"] == "/api/fs/list"
            )
        )

    def test_username_password_logs_in_first(self) -> None:
        files = list_openlist_files(
            self.source.base_url, "/Movies/剧集", "openlist-user", "openlist-pass"
        )
        self.assertEqual(files, ["S01E01.mkv", "readme.txt"])
        self.assertEqual(self.source.requests[0]["path"], "/api/auth/login")
        self.assertTrue(
            all(
                item["authorization"] == "login-issued-token"
                for item in self.source.requests
                if item["path"] == "/api/fs/list"
            )
        )

    def test_bad_credentials_and_bad_token_are_reported(self) -> None:
        with self.assertRaises(SourceError) as context:
            list_openlist_files(self.source.base_url, "/Movies", "openlist-user", "wrong")
        self.assertIn("登录失败", str(context.exception))
        with self.assertRaises(SourceError) as context:
            list_openlist_files(self.source.base_url, "/Movies", "", "wrong-token")
        self.assertIn("token is invalid", str(context.exception))

    def test_root_path_and_relative_path_are_normalized(self) -> None:
        self.assertEqual(normalize_source_path(""), "/")
        self.assertEqual(normalize_source_path("Movies/剧集/"), "/Movies/剧集")
        self.assertEqual(normalize_source_path("/"), "/")
        with self.assertRaises(SourceError):
            normalize_source_path("/Movies/../Secrets")
        files = list_openlist_files(self.source.base_url + "/", "Movies/剧集", "", "test-token")
        self.assertEqual(files, ["S01E01.mkv", "readme.txt"])


class OpenListPaginationTests(unittest.TestCase):
    def test_collects_more_than_one_page(self) -> None:
        source = FakeOpenList([f"/Bulk/file-{index:03d}.mp4" for index in range(405)])
        source.start()
        self.addCleanup(source.stop)
        files = list_openlist_files(source.base_url, "/Bulk", "", "test-token")
        self.assertEqual(len(files), 405)
        self.assertEqual(files, sorted(files))
        list_requests = [item for item in source.requests if item["path"] == "/api/fs/list"]
        self.assertEqual(len(list_requests), 3)


class WebDAVTests(unittest.TestCase):
    def setUp(self) -> None:
        self.source = FakeWebDAV(
            [
                "/Movies/电影 一号.mp4",
                "/Movies/剧集/S01E01.mkv",
                "/Movies/剧集/S01E02.mkv",
                "/Movies/剧集/.hidden.mp4",
                "/Movies/.hidden/secret.mp4",
                "/Movies/说明.txt",
            ]
        )
        self.source.start()
        self.addCleanup(self.source.stop)

    def test_recursive_propfind_with_basic_auth(self) -> None:
        files = list_webdav_files(
            self.source.base_url, "/Movies", "dav-user", "dav-pass"
        )
        self.assertEqual(
            files,
            ["剧集/S01E01.mkv", "剧集/S01E02.mkv", "电影 一号.mp4", "说明.txt"],
        )

    def test_bad_password_and_missing_path(self) -> None:
        with self.assertRaises(SourceError) as context:
            list_webdav_files(self.source.base_url, "/Movies", "dav-user", "wrong")
        self.assertIn("认证失败", str(context.exception))
        with self.assertRaises(SourceError) as context:
            list_webdav_files(self.source.base_url, "/Missing", "dav-user", "dav-pass")
        self.assertIn("不存在", str(context.exception))


class SourceSettingsTests(unittest.TestCase):
    def test_dispatch_and_validation(self) -> None:
        self.assertEqual(
            validate_source_settings("alist", "http://host:5244/", "Movies"), 
            ("openlist", "http://host:5244", "/Movies"),
        )
        self.assertEqual(
            validate_source_settings("webdav", "https://host/dav", "/"), 
            ("webdav", "https://host/dav", "/"),
        )
        for bad_type in ("smb", "", None):
            with self.assertRaises(SourceError):
                validate_source_settings(bad_type, "http://host", "/")
        with self.assertRaises(SourceError):
            validate_source_settings("openlist", "ftp://host", "/")
        with self.assertRaises(SourceError):
            validate_source_settings("openlist", "http://user:pass@host", "/")
        library = {
            "source_type": "openlist",
            "source_url": "http://127.0.0.1:1",
            "source_path": "/",
            "source_username": "",
            "source_password": "x",
        }
        with self.assertRaises(SourceError):
            list_source_files(library)


if __name__ == "__main__":
    unittest.main()
