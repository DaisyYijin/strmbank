import io
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from app.browser_runtime import BrowserRuntime


class BrowserRuntimeTests(unittest.TestCase):
    def test_platform_reports_unsupported_without_freezing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            with patch.object(BrowserRuntime, "_platform", return_value=(None, None)):
                runtime = BrowserRuntime(Path(temp))
                self.assertEqual(runtime.status()["state"], "unsupported")
                self.assertEqual(runtime.start_download()["state"], "unsupported")

    def test_install_archive_places_chrome_and_marker(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            runtime = BrowserRuntime(Path(temp))
            buffer = io.BytesIO()
            with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
                data = b"#!/bin/sh\necho chrome\n"
                info = tarfile.TarInfo("cloakbrowser/chrome")
                info.size = len(data)
                info.mode = 0o755
                archive.addfile(info, io.BytesIO(data))
            runtime._install_archive("1.2.3", "cloakbrowser-linux-x64.tar.gz", buffer.getvalue())
            binary = Path(temp) / "chromium-1.2.3" / "chrome"
            self.assertTrue(binary.is_file())
            self.assertTrue((Path(temp) / "chromium-1.2.3" / ".verified").is_file())
            self.assertEqual(binary.read_bytes(), b"#!/bin/sh\necho chrome\n")

    def test_download_thread_reaches_ready_and_notifies(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            callback_paths = []
            runtime = BrowserRuntime(Path(temp), on_ready=callback_paths.append)

            def fake_install(version, archive, data):
                target = runtime._bin_dir(version)
                target.mkdir(parents=True, exist_ok=True)
                (target / "chrome").write_text("binary", encoding="utf-8")
                (target / ".verified").write_text(version, encoding="utf-8")

            with (
                patch.object(
                    BrowserRuntime,
                    "_platform",
                    return_value=("x64", "146.0.7680.177.5"),
                ),
                patch.object(runtime, "_download_archive", return_value=b"archive"),
                patch.object(runtime, "_install_archive", side_effect=fake_install),
            ):
                self.assertEqual(runtime.start_download()["state"], "downloading")
                deadline = time.time() + 3
                while time.time() < deadline and runtime.status()["state"] != "ready":
                    time.sleep(0.02)
                self.assertEqual(runtime.status()["state"], "ready")
                self.assertTrue(callback_paths)
                self.assertEqual(runtime.installed_path(), callback_paths[0])


if __name__ == "__main__":
    unittest.main()
