from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import cloud
from app.config import load_config
from app.service import AppService


class DirectoryBrowserTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-browse-")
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
        self.media = self.config.media_root.resolve()

    def test_local_browser_lists_children_and_parent(self) -> None:
        (self.media / "Movies" / "SciFi").mkdir(parents=True)
        (self.media / "Series").mkdir()
        (self.media / "note.txt").write_text("x", encoding="utf-8")

        root = self.service.browse_local_directories("")
        self.assertEqual(Path(root["path"]), self.media)
        self.assertEqual(Path(root["parent"]), self.media.parent)
        self.assertEqual([item["name"] for item in root["directories"]], ["Movies", "Series"])
        self.assertEqual(root["media_root"], str(self.media))
        self.assertEqual(root["entry_counts"]["files"], 1)

        child = self.service.browse_local_directories(str(self.media / "Movies"))
        self.assertEqual(Path(child["path"]), self.media / "Movies")
        self.assertEqual(Path(child["parent"]), self.media)
        self.assertEqual([item["name"] for item in child["directories"]], ["SciFi"])

        missing = self.service.browse_local_directories(str(self.media / "NewFolder"))
        self.assertEqual(Path(missing["path"]), self.media)

        outside = self.media.parent / "outside"
        outside.mkdir(exist_ok=True)
        outside_result = self.service.browse_local_directories(str(outside))
        self.assertEqual(Path(outside_result["path"]), outside.resolve())

    def test_local_browser_browses_full_filesystem(self) -> None:
        config_child = self.config.config_dir / "nested"
        config_child.mkdir()
        result = self.service.browse_local_directories(str(self.config.config_dir))
        self.assertEqual(Path(result["path"]), self.config.config_dir.resolve())
        self.assertIn(
            "nested", [item["name"] for item in result["directories"]]
        )
        self.assertEqual(result["parent"], str(self.config.config_dir.parent.resolve()))

    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics")
    def test_local_browser_lists_symlinked_directories(self) -> None:
        (self.media / "Movies").mkdir()
        outside = self.media.parent / "outside"
        outside.mkdir()
        (self.media / "LinkedMovies").symlink_to(
            self.media / "Movies", target_is_directory=True
        )
        (self.media / "OutsideLink").symlink_to(
            outside, target_is_directory=True
        )
        result = self.service.browse_local_directories("")
        names = [item["name"] for item in result["directories"]]
        self.assertIn("LinkedMovies", names)
        self.assertIn("OutsideLink", names)
        self.assertEqual(result["entry_counts"]["blocked_links"], 0)

    def test_p115_browser_lists_only_directories(self) -> None:
        client = FakeP115DirClient(
            {
                0: [{"n": "电影", "cid": 123, "f": "0"}],
                123: [
                    {"n": "动作", "cid": "124", "f": "0"},
                    {"n": "movie.mp4", "fid": "125", "f": "1"},
                    {"n": "科幻", "cid": "126", "f": "0"},
                ],
            }
        )
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies-list", "/电影")
        self.assertEqual(result["path"], "/电影")
        self.assertEqual(result["cid"], "123")
        self.assertEqual(result["parent"], "/")
        self.assertEqual(
            [item["name"] for item in result["directories"]], ["动作", "科幻"]
        )
        self.assertEqual(result["directories"][0]["path"], "/电影/动作")
        self.assertEqual(result["directories"][0]["cid"], "124")
        self.assertEqual([call[1] for call in client.calls], [0, 123])
        payload = client.calls[-1][3]
        self.assertEqual(payload["cur"], 1)
        self.assertEqual(payload["show_dir"], 1)
        self.assertEqual(payload["limit"], 1150)
        self.assertEqual(payload["offset"], 0)

    def test_p115_root_browser_uses_root_cid(self) -> None:
        client = FakeP115DirClient({0: [{"n": "电影", "cid": 10, "f": "0"}]})
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies-root", "/")
        self.assertIsNone(result["parent"])
        self.assertEqual(result["directories"][0]["path"], "/电影")
        self.assertEqual(result["directories"][0]["cid"], "10")
        self.assertEqual([call[1] for call in client.calls], [0])

    def test_p115_browser_navigates_by_cid_without_path_lookup(self) -> None:
        client = FakeP115DirClient(
            {126: [{"n": "沙丘", "cid": "127", "f": "0"}]}
        )
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories(
                "cookies-cid", "/电影/科幻", cid=126
            )
        self.assertEqual(result["cid"], "126")
        self.assertEqual(result["path"], "/电影/科幻")
        self.assertEqual(result["parent"], "/电影")
        self.assertEqual(result["directories"][0]["path"], "/电影/科幻/沙丘")
        self.assertEqual([call[1] for call in client.calls], [126])

    def test_p115_browser_falls_back_when_webapi_fails(self) -> None:
        client = FakeP115DirClient(
            {0: [{"n": "电影", "cid": 10, "f": "0"}]},
            app_pages={0: [{"n": "电影", "cid": 10, "f": "0"}]},
            fail_web=True,
        )
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies-fallback", "/")
        self.assertEqual(result["directories"][0]["path"], "/电影")
        kinds = [call[0] for call in client.calls]
        self.assertEqual(kinds.count("fs_files"), 4)
        self.assertEqual(kinds[-1], "fs_files_app")

    def test_p115_browser_keeps_large_directory_ids_as_strings(self) -> None:
        large_id = 3446905389482770432
        client = FakeP115DirClient(
            {0: [{"n": "爱优腾讯", "cid": large_id, "f": "0"}]}
        )
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies-large", "/")
        self.assertEqual(result["directories"][0]["cid"], str(large_id))
        self.assertEqual(result["cid"], "0")

    def test_p115_browser_caches_and_refreshes(self) -> None:
        client = FakeP115DirClient(
            {0: [{"n": "电影", "cid": 10, "f": "0"}]}
        )
        with patch("app.cloud._new_p115_client", return_value=client):
            first = cloud.browse_p115_directories("cookies-cache", "/")
            second = cloud.browse_p115_directories("cookies-cache", "/")
            refreshed = cloud.browse_p115_directories("cookies-cache", "/", refresh=True)
        self.assertEqual(first["directories"], second["directories"])
        self.assertEqual(refreshed["directories"][0]["name"], "电影")
        self.assertEqual(len(client.calls), 2)

    def test_p115_browser_paginates_large_directories(self) -> None:
        class PagedClient(FakeP115DirClient):
            def fs_files(self, payload, base_url=None):
                self.calls.append(("fs_files", int(payload["cid"]), base_url, payload))
                offset = int(payload["offset"])
                all_dirs = [
                    {"n": "电影", "cid": 10, "f": "0"},
                    {"n": "剧集", "cid": 11, "f": "0"},
                    {"n": "动漫", "cid": 12, "f": "0"},
                ]
                data = all_dirs[offset : offset + 2]
                return {"state": True, "data": data, "count": 3}

        client = PagedClient({})
        with patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies-paged", "/")
        self.assertEqual(
            [item["name"] for item in result["directories"]],
            ["剧集", "动漫", "电影"],
        )
        self.assertEqual(
            [call[3]["offset"] for call in client.calls], [0, 2]
        )


class FakeP115DirClient:
    def __init__(self, pages, *, app_pages=None, fail_web=False):
        self.pages = {int(key): value for key, value in pages.items()}
        self.app_pages = app_pages
        self.fail_web = fail_web
        self.calls = []

    def fs_files(self, payload, base_url=None):
        cid = int(payload["cid"])
        self.calls.append(("fs_files", cid, base_url, payload))
        if self.fail_web:
            raise RuntimeError("风控")
        data = self.pages.get(cid, [])
        return {"state": True, "data": data, "count": len(data)}

    def fs_files_app(self, payload):
        cid = int(payload["cid"])
        self.calls.append(("fs_files_app", cid, None, payload))
        if self.app_pages is None:
            raise RuntimeError("接口不可用")
        data = self.app_pages.get(cid, [])
        return {"state": True, "data": data, "count": len(data)}


if __name__ == "__main__":
    unittest.main()
