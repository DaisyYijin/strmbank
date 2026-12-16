"""Strmbank | 影栈"""

import os
import sys

# p115client 0.0.9.8.5.1 imports os.process_cpu_count (added in Python 3.13)
# even though its package metadata allows Python 3.12. Keep the pinned dependency
# usable in the project's Python 3.12 image.
if sys.version_info < (3, 13) and not hasattr(os, "process_cpu_count"):
    os.process_cpu_count = lambda: os.cpu_count() or 1  # type: ignore[attr-defined]


def prepare_p115client() -> None:
    """Ensure p115client can create its import-time cache directory."""
    import tempfile
    from pathlib import Path

    def usable(candidate: Path) -> bool:
        try:
            cache = candidate / ".p115client.cache.d"
            cache.mkdir(exist_ok=True)
            with tempfile.NamedTemporaryFile(
                dir=cache, prefix=".write-test-", delete=True
            ) as probe:
                probe.write(b"ok")
            return True
        except OSError:
            return False

    if usable(Path.home()):
        return
    uid = str(os.getuid()) if hasattr(os, "getuid") else os.environ.get("USERNAME", "user")
    fallback = Path(tempfile.gettempdir()) / f"strmbank-p115-{uid}"
    if not usable(fallback):
        fallback = Path(tempfile.mkdtemp(prefix="strmbank-p115-"))
    os.environ["HOME"] = str(fallback)
    if os.name == "nt":
        os.environ["USERPROFILE"] = str(fallback)


__version__ = "0.1.0"
