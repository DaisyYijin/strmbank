from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import cloud
from app.config import load_config
from app.service import AppService, ServiceError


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
        self.assertIsNone(root["parent"])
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
        with self.assertRaises(ServiceError):
            self.service.browse_local_directories(str(outside))

    def test_local_browser_maps_container_media_root_and_opens_parent(self) -> None:
        (self.media / "Movies" / "SciFi").mkdir(parents=True)
        (self.media / "Sync").mkdir()

        root = self.service.browse_local_directories(
            "/app/media/Sync", parent=True
        )
        self.assertEqual(Path(root["path"]), self.media)
        self.assertIn("Movies", [item["name"] for item in root["directories"]])
        self.assertIn("Sync", [item["name"] for item in root["directories"]])

        parent = self.service.browse_local_directories(
            "/app/media/Movies/SciFi", parent=True
        )
        self.assertEqual(Path(parent["path"]), self.media / "Movies")
        self.assertEqual(
            [item["name"] for item in parent["directories"]], ["SciFi"]
        )

    @unittest.skipIf(os.name == "nt", "POSIX symlink semantics")
    def test_local_browser_lists_symlinked_directories_inside_media_root(self) -> None:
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
        self.assertNotIn("OutsideLink", names)
        self.assertEqual(result["entry_counts"]["blocked_links"], 1)

    def test_p115_browser_lists_only_directories(self) -> None:
        client = object()
        calls = []

        def fake_iterdir(_client, cid, **kwargs):
            calls.append({"cid": cid, **kwargs})
            if cid == 0:
                yield {"is_dir": True, "name": "电影", "id": 123}
            else:
                yield {"is_dir": True, "name": "动作", "id": 124}
                yield {"is_dir": False, "name": "movie.mp4", "id": 125}
                yield {"is_dir": True, "name": "科幻", "id": 126}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(fake_iterdir, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/电影")
        self.assertEqual(result["path"], "/电影")
        self.assertEqual(result["cid"], "123")
        self.assertEqual(result["parent"], "/")
        self.assertEqual(
            [item["name"] for item in result["directories"]], ["动作", "科幻"]
        )
        self.assertEqual(result["directories"][0]["path"], "/电影/动作")
        self.assertEqual(result["directories"][0]["cid"], "124")
        self.assertEqual([call["cid"] for call in calls], [0, 123])
        self.assertEqual(calls[0]["max_depth"], 1)

    def test_p115_root_browser_uses_root_cid(self) -> None:
        client = object()
        calls = []

        def fake_iterdir(_client, cid, **kwargs):
            calls.append(cid)
            yield {"is_dir": True, "name": "电影", "id": 10}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(fake_iterdir, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/")
        self.assertIsNone(result["parent"])
        self.assertEqual(result["directories"][0]["path"], "/电影")
        self.assertEqual(result["directories"][0]["cid"], "10")
        self.assertEqual(calls, [0])

    def test_p115_browser_navigates_by_cid_without_path_lookup(self) -> None:
        client = object()
        calls = []

        def fake_iterdir(_client, cid, **kwargs):
            calls.append(cid)
            if cid == 126:
                yield {"is_dir": True, "name": "沙丘", "id": 127}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(fake_iterdir, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/电影/科幻", cid=126)
        self.assertEqual(result["cid"], "126")
        self.assertEqual(result["path"], "/电影/科幻")
        self.assertEqual(result["parent"], "/电影")
        self.assertEqual(result["directories"][0]["path"], "/电影/科幻/沙丘")
        self.assertEqual(calls, [126])

    def test_p115_browser_falls_back_when_folder_api_fails(self) -> None:
        client = object()
        calls = []

        def failing_skim(_client, cid, **kwargs):
            calls.append(("skim", cid))
            raise OSError(20, "Not a directory", cid)
            yield  # pragma: no cover

        def fake_iterdir(_client, cid, **kwargs):
            calls.append(("files", cid))
            yield {"is_dir": True, "name": "电影", "id": 10}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(failing_skim, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/")
        self.assertEqual(result["directories"][0]["path"], "/电影")
        self.assertEqual(calls, [("skim", 0), ("files", 0)])

    def test_p115_browser_keeps_large_directory_ids_as_strings(self) -> None:
        client = object()
        large_id = 3446905389482770432

        def fake_iterdir(_client, cid, **kwargs):
            yield {"is_dir": True, "name": "爱优腾芒", "id": large_id}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(fake_iterdir, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/")
        self.assertEqual(result["directories"][0]["cid"], "3446905389482770432")
        self.assertEqual(result["cid"], "0")


if __name__ == "__main__":
    unittest.main()
