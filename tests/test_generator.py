from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.config import load_config
from app.generator import (
    DEFAULT_EXTENSIONS,
    GenerationError,
    build_p115_direct_url,
    generate_library,
    normalize_extensions,
    normalize_http_url,
)


class GeneratorTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="strmbank-gen-")
        self.root = Path(self._tmp.name)
        self.config = load_config(
            {
                "STRMBANK_CONFIG_DIR": str(self.root / "config"),
                "STRMBANK_MEDIA_ROOT": str(self.root / "media"),
                "STRMBANK_LOGO_DIR": str(self.root / "logo"),
            }
        )
        self.output = self.config.media_root / "Strm" / "Movies"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def library(self, **overrides) -> dict:
        data = {
            "id": 1,
            "output_dir": str(self.output),
            "base_url": "http://media.local:5244/dav/Movies",
            "query_string": "",
            "url_mode": "direct",
            "extensions": DEFAULT_EXTENSIONS,
            "exclude_patterns": "",
            "overwrite": True,
            "delete_orphans": False,
        }
        data.update(overrides)
        return data

    def run_generation(
        self,
        discovered: list[str],
        library: dict | None = None,
        previous: list[str] | None = None,
        dry_run: bool = False,
        gateway: str = "http://gateway.local:6086",
        pickcodes: dict[str, str] | None = None,
        strm_format: str = "legacy",
        strm_keep_ext: bool = True,
        strm_exist: str = "overwrite",
    ) -> dict:
        return generate_library(
            self.config,
            library or self.library(),
            discovered,
            gateway,
            previous or [],
            dry_run=dry_run,
            pickcodes=pickcodes,
            strm_format=strm_format,
            strm_keep_ext=strm_keep_ext,
            strm_exist=strm_exist,
        )

    # ------------------------------------------------------------------ tests
    def test_direct_generation_encoding_and_incremental_updates(self) -> None:
        discovered = [
            "Inception (2010).mkv",
            "剧集/S01E01.mp4",
            "readme.txt",
            ".hidden.mp4",
            "sample-clip.mp4",
            "@eaDir/thumb.mp4",
            ".Trash/old.mp4",
            "../escape.mp4",
            "bad\\name.mp4",
        ]
        library = self.library(
            extensions="mp4, mkv",
            exclude_patterns="*sample*\n@eaDir/*",
        )
        result = self.run_generation(discovered, library)

        self.assertEqual(result["total"], 2)
        self.assertEqual(result["created"], 2)
        self.assertEqual(result["updated"], 0)
        self.assertEqual(result["skipped"], 0)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(
            (self.output / "Inception (2010).strm").read_text(encoding="utf-8"),
            "http://media.local:5244/dav/Movies/Inception%20%282010%29.mkv\n",
        )
        self.assertEqual(
            (self.output / "剧集" / "S01E01.strm").read_text(encoding="utf-8"),
            "http://media.local:5244/dav/Movies/"
            "%E5%89%A7%E9%9B%86/S01E01.mp4\n",
        )
        self.assertFalse((self.output / "readme.strm").exists())
        self.assertFalse((self.output / ".hidden.strm").exists())
        self.assertFalse((self.output / "sample-clip.strm").exists())
        self.assertFalse((self.output / "@eaDir").exists())
        self.assertFalse((self.output / ".Trash").exists())
        self.assertFalse((self.root / "escape.strm").exists())

        previous = [item["rel_path"] for item in result["artifacts"]]
        second = self.run_generation(discovered, library, previous)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["updated"], 0)
        self.assertEqual(second["skipped"], 2)
        self.assertEqual(second["failed"], 0)

        changed = self.library(
            extensions=".mp4,.mkv",
            exclude_patterns="*sample*\n@eaDir/*",
            query_string="?sign=abc",
        )
        third = self.run_generation(discovered, changed, previous)
        self.assertEqual(third["updated"], 2)
        self.assertEqual(third["created"], 0)
        self.assertTrue(
            (self.output / "剧集" / "S01E01.strm")
            .read_text(encoding="utf-8")
            .endswith("?sign=abc\n")
        )

    def test_gateway_mode_writes_gateway_path_without_query(self) -> None:
        library = self.library(
            url_mode="gateway",
            id=7,
            base_url="http://origin.local/dav",
            query_string="?token=xyz",
            extensions=".mkv",
        )
        result = self.run_generation(["剧集/第 1 集.mkv"], library)
        self.assertEqual(result["created"], 1)
        content = (self.output / "剧集" / "第 1 集.strm").read_text(encoding="utf-8")
        self.assertEqual(
            content,
            "http://gateway.local:6086/p/7/"
            "%E5%89%A7%E9%9B%86/%E7%AC%AC%201%20%E9%9B%86.mkv\n",
        )
        with self.assertRaises(GenerationError):
            self.run_generation(["剧集/第 1 集.mkv"], library, gateway="")

    def test_p115_direct_url_formats(self) -> None:
        self.assertEqual(
            build_p115_direct_url(
                "https://strm.example.com/",
                "abchrb6gnrw0hhh80",
                "电影/钢铁侠 (2008).mkv",
                "pick_code_name",
                True,
            ),
            "https://strm.example.com/d/abchrb6gnrw0hhh80.mkv"
            "?/%E9%92%A2%E9%93%81%E4%BE%A0%20%282008%29.mkv",
        )
        self.assertEqual(
            build_p115_direct_url(
                "https://strm.example.com",
                "abchrb6gnrw0hhh80",
                "电影/钢铁侠 (2008).mkv",
                "pick_code",
                False,
            ),
            "https://strm.example.com/d/abchrb6gnrw0hhh80",
        )
        with self.assertRaises(GenerationError):
            build_p115_direct_url(
                "https://strm.example.com", "", "A.mkv", "pick_code", True
            )

    def test_p115_gateway_generation_uses_direct_format_and_existing_policy(self) -> None:
        library = self.library(
            source_type="p115",
            url_mode="gateway",
            id=5,
            extensions=".mkv",
        )
        first = self.run_generation(
            ["电影/钢铁侠.mkv"],
            library,
            pickcodes={"电影/钢铁侠.mkv": "pc-one"},
            strm_format="pick_code_name",
            strm_keep_ext=True,
            strm_exist="overwrite",
        )
        self.assertEqual(first["created"], 1)
        target = self.output / "电影" / "钢铁侠.strm"
        self.assertEqual(
            target.read_text(encoding="utf-8"),
            "http://gateway.local:6086/d/pc-one.mkv"
            "?/%E9%92%A2%E9%93%81%E4%BE%A0.mkv\n",
        )
        target.write_text("keep-me\n", encoding="utf-8")
        skipped = self.run_generation(
            ["电影/钢铁侠.mkv"],
            library,
            pickcodes={"电影/钢铁侠.mkv": "pc-one"},
            strm_format="pick_code",
            strm_keep_ext=False,
            strm_exist="skip",
        )
        self.assertEqual(skipped["updated"], 0)
        self.assertEqual(target.read_text(encoding="utf-8"), "keep-me\n")

    def test_dry_run_reports_changes_without_touching_files(self) -> None:
        result = self.run_generation(["A.mp4"], dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["artifacts"], [])
        self.assertFalse(self.output.exists())

        real = self.run_generation(["A.mp4"])
        previous = [item["rel_path"] for item in real["artifacts"]]
        (self.output / "A.strm").write_text("stale\n", encoding="utf-8")
        preview = self.run_generation(
            ["A.mp4", "B.mp4"],
            library=self.library(delete_orphans=True),
            previous=previous,
            dry_run=True,
        )
        self.assertEqual(preview["updated"], 1)
        self.assertEqual(preview["created"], 1)
        self.assertEqual(preview["failed"], 0)
        self.assertEqual((self.output / "A.strm").read_text(encoding="utf-8"), "stale\n")
        self.assertFalse((self.output / "B.strm").exists())

        orphan_preview = self.run_generation(
            ["A.mp4"],
            library=self.library(delete_orphans=True),
            previous=["A.strm", "gone.strm"],
            dry_run=True,
        )
        self.assertEqual(orphan_preview["updated"], 1)
        self.assertEqual(orphan_preview["failed"], 0)

    def test_colliding_output_names_are_reported(self) -> None:
        result = self.run_generation(
            ["a.mkv", "a.mp4"], self.library(extensions=".mp4,.mkv")
        )
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertIn("a.mkv", (self.output / "a.strm").read_text(encoding="utf-8"))
        self.assertTrue(any("输出重名" in item for item in result["issues"]))

    def test_orphan_cleanup_only_removes_tracked_files(self) -> None:
        library = self.library(extensions=".mp4", delete_orphans=True)
        first = self.run_generation(["A.mp4", "B.mp4"], library)
        previous = [item["rel_path"] for item in first["artifacts"]]
        self.assertEqual(sorted(previous), ["A.strm", "B.strm"])

        (self.output / "A.strm").write_text("manual-edit\n", encoding="utf-8")
        (self.output / "manual.strm").write_text("user-file\n", encoding="utf-8")

        no_overwrite = self.library(extensions=".mp4", delete_orphans=True, overwrite=False)
        second = self.run_generation(["A.mp4", "C.mp4"], no_overwrite, previous)
        self.assertEqual(second["total"], 2)
        self.assertEqual(second["skipped"], 1)
        self.assertEqual(second["created"], 1)
        self.assertEqual(second["deleted"], 1)
        self.assertEqual(second["failed"], 0)
        self.assertEqual(second["removed_artifacts"], ["B.strm"])
        self.assertEqual((self.output / "A.strm").read_text(encoding="utf-8"), "manual-edit\n")
        self.assertTrue((self.output / "C.strm").exists())
        self.assertFalse((self.output / "B.strm").exists())
        self.assertTrue((self.output / "manual.strm").exists())
        self.assertEqual(
            sorted(item["rel_path"] for item in second["artifacts"]),
            ["A.strm", "C.strm"],
        )

        # An empty scan is treated as a possible source problem and leaves files alone.
        keep = self.run_generation([], no_overwrite, ["A.strm", "C.strm"])
        self.assertEqual(keep["total"], 0)
        self.assertEqual(keep["deleted"], 0)
        self.assertEqual(keep["removed_artifacts"], [])
        self.assertTrue((self.output / "A.strm").exists())
        self.assertTrue((self.output / "C.strm").exists())

    def test_existing_untracked_file_is_not_claimed_when_overwrite_is_off(self) -> None:
        self.output.mkdir(parents=True)
        (self.output / "A.strm").write_text("hand-made\n", encoding="utf-8")
        result = self.run_generation(
            ["A.mp4"], self.library(overwrite=False, delete_orphans=True)
        )
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["artifacts"], [])
        self.assertEqual((self.output / "A.strm").read_text(encoding="utf-8"), "hand-made\n")

    def test_output_directory_outside_media_root_is_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        with self.assertRaises(GenerationError):
            self.run_generation(["A.mp4"], self.library(output_dir=str(outside)))

    def test_pickcodes_are_attached_to_gateway_artifacts(self) -> None:
        library = self.library(
            url_mode="gateway",
            id=5,
            base_url="",
            extensions=".mp4",
        )
        result = self.run_generation(
            ["A.mp4"],
            library,
            pickcodes={"A.mp4": "pc-a-115"},
        )
        self.assertEqual(result["artifacts"][0]["pickcode"], "pc-a-115")
        self.assertEqual(
            result["artifacts"][0]["url"],
            "http://gateway.local:6086/p/5/A.mp4",
        )

    def test_validation_helpers(self) -> None:
        self.assertEqual(normalize_extensions("MP4, .mkv;mp4"), ".mp4,.mkv")
        with self.assertRaises(GenerationError):
            normalize_extensions("")
        with self.assertRaises(GenerationError):
            normalize_extensions("mp4?x")
        self.assertEqual(normalize_http_url("http://host:5244/dav/", "地址"), "http://host:5244/dav")
        with self.assertRaises(GenerationError):
            normalize_http_url("ftp://host/dav", "地址")
        with self.assertRaises(GenerationError):
            normalize_http_url("http://host/dav?x=1", "地址")
        with self.assertRaises(GenerationError):
            normalize_http_url("http://user:pass@host/dav", "地址")


if __name__ == "__main__":
    unittest.main()
