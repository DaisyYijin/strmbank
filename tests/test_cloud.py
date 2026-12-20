from __future__ import annotations

import unittest
from unittest.mock import patch

from app.cloud import (
    SourceError,
    delete_p115_files,
    list_openlist_files,
    list_p115_entries,
    list_source_files,
    list_webdav_files,
    normalize_source_path,
    resolve_p115_download_url,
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
        self.assertEqual(
            validate_source_settings("p115", "", "/电影/科幻"),
            ("p115", "", "/电影/科幻"),
        )
        self.assertEqual(
            validate_source_settings("115", "ignored", "/"),
            ("p115", "", "/"),
        )
        library = {
            "source_type": "openlist",
            "source_url": "http://127.0.0.1:1",
            "source_path": "/",
            "source_username": "",
            "source_password": "x",
        }
        with self.assertRaises(SourceError):
            list_source_files(library)


class FakeP115Client:
    def __init__(self, cookies):
        self.cookies = cookies
        self.download_calls = []

    def download_url(self, pickcode, user_agent="", app=""):
        self.download_calls.append((pickcode, user_agent, app))
        return f"https://cdn.115.test/download/{pickcode}?ua={user_agent}"

    def to_pickcode(self, file_id):
        return f"pc-from-id-{file_id}"


class P115DeleteTests(unittest.TestCase):
    def test_delete_p115_files_calls_fs_delete(self) -> None:
        class Client:
            def __init__(self) -> None:
                self.deleted = []

            def fs_delete(self, file_ids):
                self.deleted.append(file_ids)

        client = Client()
        with patch("app.cloud._new_p115_client", return_value=client):
            delete_p115_files("cookies", ["1", "2"])
        self.assertEqual(client.deleted, [["1", "2"]])

    def test_delete_p115_files_wraps_failure_without_leaking_cookie(self) -> None:
        class Client:
            def fs_delete(self, file_ids):
                raise RuntimeError("boom")

        with (
            patch("app.cloud._new_p115_client", return_value=Client()),
            self.assertRaises(SourceError) as raised,
        ):
            delete_p115_files("secret-cookie", ["1"])
        self.assertIn("115 文件删除失败", str(raised.exception))
        self.assertNotIn("secret-cookie", str(raised.exception))


class P115SourceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client_holder = {}

        def fake_loader():
            outer = self

            def fake_client_factory(cookies):
                client = FakeP115Client(cookies)
                outer.client_holder["client"] = client
                return client

            def fake_get_id(client, path="", ensure_file=None):
                if path == "/电影/科幻":
                    return 42
                raise FileNotFoundError(path)

            def fake_iter_files(client, cid, type=99, with_path=False, **kwargs):
                if cid != 42:
                    return
                yield {
                    "is_dir": False,
                    "name": "电影 一号.mp4",
                    "path": "/电影/科幻/电影 一号.mp4",
                    "pickcode": "pc-one",
                }
                yield {
                    "is_dir": False,
                    "name": "子目录",
                    "path": "/电影/科幻/子目录/第二部.mkv",
                    "pick_code": "pc-two",
                }
                yield {
                    "is_dir": True,
                    "name": "目录",
                    "path": "/电影/科幻/目录",
                }
                yield {
                    "is_dir": False,
                    "name": "隐藏.mp4",
                    "path": "/电影/科幻/.hidden.mp4",
                    "pickcode": "pc-hidden",
                }

            return fake_client_factory, fake_get_id, fake_iter_files

        self.loader = fake_loader

    def test_lists_relative_paths_with_pickcodes(self) -> None:
        library = {
            "source_type": "p115",
            "source_path": "/电影/科幻",
            "source_password": "UID=1; CID=2; SEID=3; KID=4",
        }
        with patch("app.cloud._load_p115client", side_effect=self.loader):
            entries = list_p115_entries(library)
        self.assertEqual(
            entries,
            [
                {"path": ".hidden.mp4", "pickcode": "pc-hidden", "file_id": "", "sha1": "", "size": 0},
                {"path": "子目录/第二部.mkv", "pickcode": "pc-two", "file_id": "", "sha1": "", "size": 0},
                {"path": "电影 一号.mp4", "pickcode": "pc-one", "file_id": "", "sha1": "", "size": 0},
            ],
        )

    def test_missing_root_directory_is_reported(self) -> None:
        library = {
            "source_type": "p115",
            "source_path": "/不存在",
            "source_password": "UID=1; CID=2; SEID=3; KID=4",
        }
        with patch("app.cloud._load_p115client", side_effect=self.loader):
            with self.assertRaises(SourceError) as context:
                list_p115_entries(library)
        self.assertIn("目录不存在", str(context.exception))

    def test_cookie_is_required(self) -> None:
        library = {"source_type": "p115", "source_path": "/", "source_password": ""}
        with self.assertRaises(SourceError) as context:
            list_p115_entries(library)
        self.assertIn("账号登陆", str(context.exception))
        with self.assertRaises(SourceError):
            resolve_p115_download_url(library, "pc-one")

    def test_download_url_uses_player_user_agent(self) -> None:
        library = {"source_password": "UID=1; CID=2; SEID=3; KID=4"}
        with patch("app.cloud._load_p115client", side_effect=self.loader):
            url = resolve_p115_download_url(library, "pc-one", "TestPlayer/1.0")
        self.assertEqual(
            url,
            "https://cdn.115.test/download/pc-one?ua=TestPlayer/1.0",
        )
        fake_client = self.client_holder["client"]
        self.assertEqual(fake_client.cookies, library["source_password"])
        self.assertEqual(
            fake_client.download_calls,
            [("pc-one", "TestPlayer/1.0", "android")],
        )


if __name__ == "__main__":
    unittest.main()
