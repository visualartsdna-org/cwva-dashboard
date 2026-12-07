"""The hub cards' memo: same answer while the folder is unchanged, a fresh one
the moment a file changes, and never one remembered from a racy moment."""

from __future__ import annotations

import os
import time

from cwva_dashboard import dir_memo
from cwva_dashboard.dir_memo import DirMemo


def _old(path, text):
    path.write_text(text)
    past = time.time_ns() - 10 * dir_memo.RACY_NS
    os.utime(path, ns=(past, past))


def test_an_unchanged_folder_is_not_recomputed(tmp_path):
    _old(tmp_path / "a.ttl", "a")
    calls = []
    memo = DirMemo()
    for _ in range(3):
        assert memo.get("k", tmp_path, lambda: calls.append(1) or len(calls)) == 1
    assert len(calls) == 1


def test_a_changed_added_or_deleted_file_recomputes(tmp_path):
    _old(tmp_path / "a.ttl", "a")
    calls = []
    memo = DirMemo()
    get = lambda: memo.get("k", tmp_path, lambda: calls.append(1) or len(calls))
    get()
    _old(tmp_path / "a.ttl", "changed")          # size changes
    assert get() == 2
    _old(tmp_path / "b.ttl", "b")                 # added
    assert get() == 3
    (tmp_path / "b.ttl").unlink()                 # deleted
    assert get() == 4
    (tmp_path / "c.txt").write_text("other")      # not a .ttl: ignored
    assert get() == 4


def test_nothing_is_remembered_while_a_file_is_racily_fresh(tmp_path):
    (tmp_path / "a.ttl").write_text("just written")
    calls = []
    memo = DirMemo()
    memo.get("k", tmp_path, lambda: calls.append(1))
    memo.get("k", tmp_path, lambda: calls.append(1))
    assert len(calls) == 2, "a timestamp this fresh is not trusted"


def test_a_tool_calls_duration_reaches_the_audit_log(tmp_path):
    """The hub took 8 s in production and nothing recorded where (2026-12-07)."""
    import json

    from fastapi.testclient import TestClient

    from conftest import TEST_DOMAIN
    from cwva_dashboard.main import create_app

    root = tmp_path / "qa"
    root.mkdir()
    audit = tmp_path / "audit.jsonl"
    app = create_app(domain=TEST_DOMAIN, sandbox_root=root, enforce_landlock=False,
                     audit_path=audit)
    with TestClient(app) as c:
        c.post("/api/tool/fs.list", json={"path": "."})
    recs = [json.loads(l) for l in audit.read_text().splitlines()]
    tool = [r for r in recs if r["op"] == "fs.list"]
    assert tool and isinstance(tool[-1].get("elapsed_ms"), int)
    from cwva_dashboard.audit import verify

    assert verify(audit).ok, "the extra field is inside the hash chain"
