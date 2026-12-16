from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from app.config import Config, load_config
from app.generator import (
    DEFAULT_EXTENSIONS,
    GenerationError,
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
                "STRMBANK_SOURCE_ROOT": str(self.root / "source"),
                "STRMBANK_LOGO_DIR": str(self.root / "logo"),
                "STRMBANK_BACKUP_DIR": str(self.root / "backups"),
            }
        )
        self.source = self.config.source_root / "Movies"
        self.source.mkdir(parents=True)
        self.output = self.config.media_root / "Strm" / "Movies"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def write_source(self, rel: str, content: str = "video") -> Path:
        target = self.source / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def library(self, **overrides) -> dict:
        data = {
            "id": 1,
            "source_dir": str(self.source),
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
        library: dict | None = None,
        previous: list[str] | None = None,
        dry_run: bool = False,
        gateway: str = "http://gateway.local:6086",
    ) -> dict:
        return generate_library(
            self.config,
            library or self.library(),
            gateway,
            previous or [],
            dry_run=dry_run,
        )

    # ------------------------------------------------------------------ tests
    def test_direct_generation_encoding_and_incremental_updates(self) -> None:
        self.write_source("Inception (2010).mkv")
        self.write_source("剧集/S01E01.mp4")
        self.write_source("readme.txt")
        self.write_source(".hidden.mp4")
        self.write_source("sample-clip.mp4")
        self.write_source("@eaDir/thumb.mp4")
        self.write_source(".Trash/old.mp4")

        library = self.library(
            extensions="mp4, mkv",
            exclude_patterns="*sample*\n@eaDir/*",
        )
        result = self.run_generation(library)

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

        previous = [item["rel_path"] for item in result["artifacts"]]
        second = self.run_generation(library, previous)
        self.assertEqual(second["created"], 0)
        self.assertEqual(second["updated"], 0)
        self.assertEqual(second["skipped"], 2)
        self.assertEqual(second["failed"], 0)

        changed = self.library(
            extensions=".mp4,.mkv",
            exclude_patterns="*sample*\n@eaDir/*",
            query_string="?sign=abc",
        )
        third = self.run_generation(changed, previous)
        self.assertEqual(third["updated"], 2)
        self.assertEqual(third["created"], 0)
        self.assertTrue(
            (self.output / "剧集" / "S01E01.strm")
            .read_text(encoding="utf-8")
            .endswith("?sign=abc\n")
        )

    def test_gateway_mode_writes_gateway_path_without_query(self) -> None:
        self.write_source("剧集/第 1 集.mkv")
        library = self.library(
            url_mode="gateway",
            id=7,
            base_url="http://origin.local/dav",
            query_string="?token=xyz",
            extensions=".mkv",
        )
        result = self.run_generation(library)
        self.assertEqual(result["created"], 1)
        content = (self.output / "剧集" / "第 1 集.strm").read_text(encoding="utf-8")
        self.assertEqual(
            content,
            "http://gateway.local:6086/p/7/"
            "%E5%89%A7%E9%9B%86/%E7%AC%AC%201%20%E9%9B%86.mkv\n",
        )
        with self.assertRaises(GenerationError):
            self.run_generation(library, gateway="")

    def test_dry_run_reports_changes_without_touching_files(self) -> None:
        self.write_source("A.mp4")
        result = self.run_generation(dry_run=True)
        self.assertTrue(result["dry_run"])
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["artifacts"], [])
        self.assertFalse(self.output.exists())

        real = self.run_generation()
        previous = [item["rel_path"] for item in real["artifacts"]]
        self.write_source("A.mp4", "changed")
        (self.output / "A.strm").write_text("stale\n", encoding="utf-8")
        self.write_source("B.mp4")
        preview = self.run_generation(previous=previous, dry_run=True, library=self.library(delete_orphans=True))
        self.assertEqual(preview["updated"], 1)
        self.assertEqual(preview["created"], 1)
        self.assertEqual(preview["failed"], 0)
        self.assertEqual((self.output / "A.strm").read_text(encoding="utf-8"), "stale\n")

    def test_colliding_output_names_are_reported(self) -> None:
        self.write_source("a.mkv")
        self.write_source("a.mp4")
        result = self.run_generation(self.library(extensions=".mp4,.mkv"))
        self.assertEqual(result["total"], 2)
        self.assertEqual(result["created"], 1)
        self.assertEqual(result["conflicts"], 1)
        self.assertEqual(result["failed"], 0)
        self.assertIn("a.mkv", (self.output / "a.strm").read_text(encoding="utf-8"))
        self.assertTrue(any("输出重名" in item for item in result["issues"]))

    def test_orphan_cleanup_only_removes_tracked_files(self) -> None:
        self.write_source("A.mp4")
        self.write_source("B.mp4")
        library = self.library(extensions=".mp4", delete_orphans=True)
        first = self.run_generation(library)
        previous = [item["rel_path"] for item in first["artifacts"]]
        self.assertEqual(sorted(previous), ["A.strm", "B.strm"])

        (self.output / "A.strm").write_text("manual-edit\n", encoding="utf-8")
        (self.output / "manual.strm").write_text("user-file\n", encoding="utf-8")
        (self.source / "B.mp4").unlink()
        self.write_source("C.mp4")

        no_overwrite = self.library(extensions=".mp4", delete_orphans=True, overwrite=False)
        second = self.run_generation(no_overwrite, previous)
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

        # An empty scan is treated as a possible mount problem and leaves files alone.
        (self.source / "A.mp4").unlink()
        (self.source / "C.mp4").unlink()
        keep = self.run_generation(no_overwrite, ["A.strm", "C.strm"])
        self.assertEqual(keep["total"], 0)
        self.assertEqual(keep["deleted"], 0)
        self.assertEqual(keep["removed_artifacts"], [])
        self.assertTrue((self.output / "A.strm").exists())
        self.assertTrue((self.output / "C.strm").exists())

    def test_existing_untracked_file_is_not_claimed_when_overwrite_is_off(self) -> None:
        self.write_source("A.mp4")
        self.output.mkdir(parents=True)
        (self.output / "A.strm").write_text("hand-made\n", encoding="utf-8")
        result = self.run_generation(self.library(overwrite=False, delete_orphans=True))
        self.assertEqual(result["skipped"], 1)
        self.assertEqual(result["artifacts"], [])
        self.assertEqual((self.output / "A.strm").read_text(encoding="utf-8"), "hand-made\n")

    def test_paths_outside_configured_roots_are_rejected(self) -> None:
        outside = self.root / "outside"
        outside.mkdir()
        with self.assertRaises(GenerationError):
            self.run_generation(self.library(source_dir=str(outside)))
        with self.assertRaises(GenerationError):
            self.run_generation(self.library(output_dir=str(outside)))
        with self.assertRaises(GenerationError):
            self.run_generation(self.library(source_dir=str(self.root / "missing")))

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
