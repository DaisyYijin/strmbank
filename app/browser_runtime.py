"""Runtime downloader for the optional built-in CloakBrowser binary.

The project does not ship a browser in the image.  When the user clicks the
download action the archive is fetched from the official release into the
persistent config directory, checked against SHA256SUMS and only then
extracted beside config.
"""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import sys
import tarfile
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

CLOAK_GITHUB_REPO = "CloakHQ/cloakbrowser"
CLOAK_VERSION_X64 = "146.0.7680.177.5"
CLOAK_VERSION_ARM64 = "146.0.7680.177.3"
CLOAK_MIRROR = "https://cloakbrowser.dev"
CLOAK_GITHUB_DOWNLOAD = "https://github.com/CloakHQ/cloakbrowser/releases/download"
_USER_AGENT = "strmbank-browser-runtime/1.0"


class BrowserRuntime:
    def __init__(self, root: Path, on_ready: Callable[[str], None] | None = None):
        self.root = Path(root)
        self.on_ready = on_ready
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None
        self._status: dict = {
            "state": "missing",
            "version": "",
            "archive": "",
            "executable": "",
            "downloaded_bytes": 0,
            "total_bytes": 0,
            "percent": 0,
            "message": "内置浏览器尚未下载",
            "source": "",
        }
        self._refresh()

    @staticmethod
    def _platform() -> tuple[str, str] | tuple[None, None]:
        if not sys.platform.startswith("linux"):
            return None, None
        machine = platform.machine().lower()
        if machine in {"x86_64", "amd64"}:
            return "x64", CLOAK_VERSION_X64
        if machine in {"aarch64", "arm64"}:
            return "arm64", CLOAK_VERSION_ARM64
        return None, None

    def _bin_dir(self, version: str) -> Path:
        return self.root / f"chromium-{version}"

    def _bin_path(self, version: str) -> Path:
        return self._bin_dir(version) / "chrome"

    def _refresh(self) -> None:
        arch, version = self._platform()
        with self._lock:
            if not version:
                if self._status.get("state") in {"missing", "ready"}:
                    self._status.update(
                        {
                            "state": "unsupported",
                            "message": "内置浏览器当前仅提供 Linux x64 / arm64 版本",
                        }
                    )
                return
            self._status["version"] = version
            if self._thread and self._thread.is_alive():
                return
            binary = self._bin_path(version)
            marker = self._bin_dir(version) / ".verified"
            if binary.is_file() and marker.is_file():
                self._status.update(
                    {
                        "state": "ready",
                        "executable": str(binary),
                        "percent": 100,
                        "message": f"内置浏览器 {version} 已就绪",
                    }
                )

    def status(self) -> dict:
        self._refresh()
        with self._lock:
            return dict(self._status)

    def installed_path(self) -> str:
        self._refresh()
        with self._lock:
            if self._status.get("state") == "ready":
                return str(self._status.get("executable") or "")
        return ""

    def start_download(self) -> dict:
        self._refresh()
        arch, version = self._platform()
        with self._lock:
            if not version:
                self._status.update(
                    {
                        "state": "unsupported",
                        "message": "内置浏览器当前仅提供 Linux x64 / arm64 版本",
                    }
                )
                return dict(self._status)
            if self._thread and self._thread.is_alive():
                return dict(self._status)
            if self._status.get("state") == "ready":
                return dict(self._status)
            self._status.update(
                {
                    "state": "downloading",
                    "version": version,
                    "executable": "",
                    "downloaded_bytes": 0,
                    "total_bytes": 0,
                    "percent": 0,
                    "message": "正在下载内置浏览器…",
                    "source": "",
                }
            )
            self._thread = threading.Thread(
                target=self._download_worker,
                args=(version, arch),
                name="strmbank-browser-download",
                daemon=True,
            )
            self._thread.start()
            return dict(self._status)

    def _set_status(self, **fields: object) -> None:
        with self._lock:
            self._status.update(fields)

    def _download_worker(self, version: str, arch: str) -> None:
        tag = f"chromium-v{version}"
        archive = f"cloakbrowser-linux-{arch}.tar.gz"
        sources = [
            ("GitHub Releases", f"{CLOAK_GITHUB_DOWNLOAD}/{tag}"),
            ("cloakbrowser.dev", f"{CLOAK_MIRROR}/{tag}"),
        ]
        last_error = "下载失败"
        for source_name, base_url in sources:
            try:
                self._set_status(source=source_name, message=f"从 {source_name} 下载…")
                archive_bytes = self._download_archive(
                    f"{base_url}/{archive}",
                    f"{base_url}/SHA256SUMS",
                    archive,
                )
                self._install_archive(version, archive, archive_bytes)
                binary = self._bin_path(version)
                self._set_status(
                    state="ready",
                    executable=str(binary),
                    percent=100,
                    message=f"内置浏览器 {version} 下载完成",
                )
                if self.on_ready:
                    try:
                        self.on_ready(str(binary))
                    except Exception:  # noqa: BLE001 - install itself is complete
                        pass
                return
            except Exception as exc:  # noqa: BLE001 - try next source
                last_error = str(exc) or exc.__class__.__name__
        self._set_status(state="error", message=f"内置浏览器下载失败：{last_error}")

    def _download_archive(self, archive_url: str, sums_url: str, archive: str) -> bytes:
        checksums = self._fetch_text(sums_url)
        expected = ""
        for line in checksums.splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[-1].lstrip("*") == archive:
                expected = parts[0].lower()
                break
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            raise RuntimeError("官方校验清单中没有该浏览器压缩包")

        self.root.mkdir(parents=True, exist_ok=True)
        part_path = self.root / f"{archive}.part"
        digest = hashlib.sha256()
        downloaded = 0
        request = urllib.request.Request(
            archive_url,
            headers={"User-Agent": _USER_AGENT, "Accept": "application/octet-stream"},
        )
        with urllib.request.urlopen(request, timeout=60) as response, part_path.open("wb") as output:
            total = int(response.headers.get("Content-Length") or 0)
            self._set_status(total_bytes=total, downloaded_bytes=0, percent=0)
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                output.write(chunk)
                digest.update(chunk)
                downloaded += len(chunk)
                percent = int(downloaded * 100 / total) if total else 0
                self._set_status(
                    state="downloading",
                    downloaded_bytes=downloaded,
                    total_bytes=total,
                    percent=min(99, percent),
                )
        if digest.hexdigest().lower() != expected:
            part_path.unlink(missing_ok=True)
            raise RuntimeError("浏览器压缩包校验失败")
        self._set_status(state="verifying", percent=100, message="正在校验浏览器文件…")
        data = part_path.read_bytes()
        part_path.unlink(missing_ok=True)
        return data

    def _install_archive(self, version: str, archive: str, archive_bytes: bytes) -> None:
        self._set_status(state="extracting", message="正在解压内置浏览器…")
        self.root.mkdir(parents=True, exist_ok=True)
        target_dir = self._bin_dir(version)
        target_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=self.root, prefix="_extract-") as temp_name:
            temp_path = Path(temp_name)
            archive_path = temp_path / archive
            archive_path.write_bytes(archive_bytes)
            with tarfile.open(archive_path, "r:gz") as tf:
                tf.extractall(temp_path, filter="data")
            chrome = None
            for candidate in temp_path.rglob("chrome"):
                if candidate.is_file():
                    chrome = candidate
                    break
            if chrome is None:
                raise RuntimeError("浏览器压缩包中没有找到 chrome 可执行文件")
            source_root = chrome.parent
            for item in source_root.iterdir():
                destination = target_dir / item.name
                if destination.exists():
                    if destination.is_dir():
                        shutil.rmtree(destination)
                    else:
                        destination.unlink()
                shutil.move(str(item), str(destination))
        binary = target_dir / "chrome"
        if not binary.is_file():
            raise RuntimeError("浏览器解压后文件不完整")
        try:
            binary.chmod(binary.stat().st_mode | 0o111)
        except OSError:
            pass
        (target_dir / ".verified").write_text(version, encoding="utf-8")

    @staticmethod
    def _fetch_text(url: str) -> str:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": _USER_AGENT, "Accept": "text/plain"},
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return response.read(2 * 1024 * 1024).decode("utf-8", errors="replace")
