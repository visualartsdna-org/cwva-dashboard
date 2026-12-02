"""What a label may be: the rule shared with cwva-py (RS-11, RS-22, C2-11).

One regular expression and a length, the same in cwva-py's SHACL and here, so a
label the dashboard accepts is one cwva-py accepts. No leading or trailing
whitespace, no control characters, no "<", 1 to 100 characters, otherwise any
Unicode: accented letters, quotes and punctuation pass. `tests/shared/label.json`
holds the pattern and the cases, byte for byte the same file in both
repositories, and a test checks that PATTERN here is the table's.

100 characters, not more, because labels are listed in galleries and menus
(Rick, RS-22). Production's longest was 69 when the rule was set.
"""

from __future__ import annotations

import re

__all__ = ["PATTERN", "MAX_LENGTH", "problem", "fit"]

PATTERN = r"^[^\s<\x00-\x1f\x7f-\x9f](?:[^<\x00-\x1f\x7f-\x9f]*[^\s<\x00-\x1f\x7f-\x9f])?$"
MAX_LENGTH = 100
_RX = re.compile(PATTERN)


def problem(label) -> str | None:
    """Why ``label`` is not a valid label, in words a person can act on, or None."""
    text = "" if label is None else str(label)
    if not text:
        return "a label is required"
    if len(text) > MAX_LENGTH:
        return f"a label is at most {MAX_LENGTH} characters; this one has {len(text)}"
    if text != text.strip():
        return "a label must not begin or end with a space"
    if "<" in text:
        return 'a label must not contain "<"'
    if not _RX.fullmatch(text):
        return "a label must not contain tabs, line breaks or other control characters"
    return None


def fit(head: str, tail: str = "", *, limit: int = MAX_LENGTH) -> str:
    """``head + tail`` within ``limit``, shortening ``head`` (never ``tail``).

    For labels the dashboard BUILDS, such as `<work> Criticism <source>`, which
    must never fail the rule in the middle of a step (C1-17). The cut falls on a
    word boundary when there is one, and ends in an ellipsis.
    """
    head = " ".join(str(head).split())
    if len(head) + len(tail) <= limit:
        return head + tail
    room = max(limit - len(tail) - 1, 1)
    cut = head[:room]
    if " " in cut[1:]:
        cut = cut[: cut.rfind(" ")]
    return cut.rstrip(" ,;:-") + "…" + tail
