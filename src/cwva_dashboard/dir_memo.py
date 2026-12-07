"""Remember an answer computed from a folder of files until a file changes.

The hub re-parsed about 580 Turtle files on every load to draw two cards (the
DTS queue counts and the artist-profile cards): 1.5 to 2.7 s each time, on a
store that changes a few times a day (2026-12-07). A directory listing costs a
few milliseconds; so the answer is kept with the folder's SIGNATURE (each
file's relative path, size and modification time) and recomputed only when the
signature differs.

Never served stale: a file modified within the last ``RACY_NS`` is not trusted
to have a final timestamp (the same "racily clean" rule git and the workflow
board's file cache use), so no answer is remembered while one is that fresh.
Trusted side only (the parent process), like everything that reads the
sandbox directly to draw a page.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any, Callable

__all__ = ["DirMemo", "signature", "RACY_NS"]

RACY_NS = 50_000_000  # 50 ms


def signature(folder, pattern: str = "*.ttl") -> tuple | None:
    """`((relpath, size, mtime_ns), …)` for the files under ``folder``, sorted,
    or None when one was modified too recently to be trusted."""
    base = Path(folder)
    if not base.is_dir():
        return ()
    now = time.time_ns()
    out = []
    for f in base.rglob(pattern):
        try:
            st = f.stat()
        except OSError:
            continue
        if not f.is_file():
            continue
        if st.st_mtime_ns > now - RACY_NS:
            return None
        out.append((str(f.relative_to(base)), st.st_size, st.st_mtime_ns))
    return tuple(sorted(out))


class DirMemo:
    """One remembered answer per key, valid while its folder's signature holds."""

    def __init__(self):
        self._memo: dict[Any, tuple[tuple, Any]] = {}
        self._lock = threading.Lock()

    def get(self, key, folder, compute: Callable[[], Any], *, pattern: str = "*.ttl"):
        sig = signature(folder, pattern)
        if sig is not None:
            with self._lock:
                hit = self._memo.get(key)
            if hit is not None and hit[0] == sig:
                return hit[1]
        value = compute()
        if sig is not None:
            with self._lock:
                self._memo[key] = (sig, value)
        return value

    def clear(self) -> None:
        with self._lock:
            self._memo.clear()
