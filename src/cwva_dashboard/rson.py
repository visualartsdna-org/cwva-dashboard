"""RSON — JSON with ``#`` comments (whole-line or inline).

The same config language as cwva-py (project convention: configs are RSON, not
YAML). A ``#`` starts a comment only OUTSIDE a string, so a phrase or URL that
contains one (``"pa#ss"``, ``"http://x.org/#frag"``) is kept whole. Until 1.0.5
every ``#`` to the end of the line was stripped, which broke such values with a
JSON error far from the cause (cross-review R1-05, fixed in cwva-py 5.1.9 the
same way). ``tests/shared/rson.json`` holds the cases both programs must pass,
byte for byte the same file in each repository.

SPARQL still lives in separate ``.sparql`` files rather than inline: a query is
easier to read and test as a file of its own.
"""

from __future__ import annotations

import json
import os
from typing import Any

__all__ = ["load", "loads", "strip_comments"]


def strip_comments(text: str) -> str:
    """``text`` with every ``#`` comment removed, strings left intact."""
    out = []
    for line in text.splitlines():
        in_str = esc = False
        for i, ch in enumerate(line):
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
            elif ch == '"':
                in_str = True
            elif ch == "#":
                line = line[:i].rstrip()
                break
        out.append(line)
    return "\n".join(out)


def loads(text: str) -> Any:
    """Parse RSON text (JSON + ``#`` comments)."""
    return json.loads(strip_comments(text))


def load(path: str | os.PathLike[str]) -> Any:
    """Parse an RSON file."""
    with open(path, "r", encoding="utf-8") as fh:
        return loads(fh.read())
