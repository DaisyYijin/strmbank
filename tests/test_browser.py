from __future__ import annotations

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

    def test_p115_browser_lists_only_directories(self) -> None:
        client = object()
        calls = []

        def fake_get_id(_client, **kwargs):
            calls.append(kwargs)
            return 123

        def fake_iterdir(_client, cid, **kwargs):
            calls.append({"cid": cid, **kwargs})
            yield {"is_dir": True, "name": "动作"}
            yield {"is_dir": False, "name": "movie.mp4"}
            yield {"is_dir": True, "name": "科幻"}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(fake_get_id, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/电影")
        self.assertEqual(result["path"], "/电影")
        self.assertEqual(result["parent"], "/")
        self.assertEqual(
            [item["name"] for item in result["directories"]], ["动作", "科幻"]
        )
        self.assertEqual(result["directories"][0]["path"], "/电影/动作")
        self.assertEqual(calls[0], {"path": "/电影", "ensure_file": False})
        self.assertEqual(calls[1]["cid"], 123)
        self.assertEqual(calls[1]["show_dir"], 1)

    def test_p115_root_browser_uses_root_cid(self) -> None:
        client = object()
        calls = []

        def fake_iterdir(_client, cid, **kwargs):
            calls.append(cid)
            yield {"is_dir": True, "name": "电影"}

        with patch(
            "app.cloud._load_p115_browse_tools",
            return_value=(lambda *args, **kwargs: 1, fake_iterdir),
        ), patch("app.cloud._new_p115_client", return_value=client):
            result = cloud.browse_p115_directories("cookies", "/")
        self.assertIsNone(result["parent"])
        self.assertEqual(result["directories"][0]["path"], "/电影")
        self.assertEqual(calls, [0])


if __name__ == "__main__":
    unittest.main()
