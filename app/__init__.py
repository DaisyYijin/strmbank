"""Strmbank | 影栈"""

import os
import sys

# p115client 0.0.9.8.5.1 imports os.process_cpu_count (added in Python 3.13)
# even though its package metadata allows Python 3.12. Keep the pinned dependency
# usable in the project's Python 3.12 image.
if sys.version_info < (3, 13) and not hasattr(os, "process_cpu_count"):
    os.process_cpu_count = lambda: os.cpu_count() or 1  # type: ignore[attr-defined]

__version__ = "0.1.0"
