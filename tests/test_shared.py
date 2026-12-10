"""The shared test tables (tests/shared/*.json), run against the dashboard's code.

The same files sit in cwva-py's tests/shared/, byte for byte, and its suite runs
its own code over them (agreed in the ledger, L-0066, L-0068, C1-15, C2-18).
PINS records each table's SHA-256: change a table only together with cwva-py's
copy and a ledger entry naming the old and new hash, then update the pin in
both. When cwva-py is checked out beside this repository (../main), the copies
are also compared directly, which catches a change made on one side only.
"""

from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from pathlib import Path

import pytest

from cwva_dashboard import label_rule, rson
from cwva_dashboard.instances import java_hashcode
from cwva_dashboard.ux.request_guard import allowed_host
from cwva_dashboard.viewer import is_loopback

SHARED = Path(__file__).resolve().parent / "shared"
SIBLING = Path(__file__).resolve().parents[2] / "main" / "tests" / "shared"

PINS = {
    "domain.json": "08b7261023a822025c47b6cc6991263d97d96e070c455726af00173897de2d98",
    "host.json": "3dcbfa423379c22a2b9e51b0a34c3fa68a8a4f80d44555f378ef5d9e3ae792a9",
    "label.json": "339b73ccad5798817a546dcdb076d2ea3cbc4ecfaa1f0fc7df04cf0e0e608c56",
    "loopback.json": "37a762a97817a5b14ee220af990fd37949ada216ff715f403a6e482f625b518d",
    "rson.json": "b8948f6f7a85846702a34e69967763ec02dd7a2614ce8d4d3ae1be70d26a5ef4",
    "token.json": "724707031238f1e5166ec112fb6def9680e05e8551dc165b3bd54427c4a1207e",
}


def _cases(name):
    return json.loads((SHARED / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(PINS))
def test_each_table_matches_its_pin(name):
    digest = hashlib.sha256((SHARED / name).read_bytes()).hexdigest()
    assert digest == PINS[name], f"{name} changed: update both repos and the ledger"


def test_every_table_is_pinned():
    assert sorted(p.name for p in SHARED.glob("*.json")) == sorted(PINS)


@pytest.mark.parametrize("name", sorted(PINS))
def test_the_sibling_copy_is_identical(name):
    other = SIBLING / name
    if not other.exists():
        pytest.skip("no cwva-py checkout beside this repository")
    assert (SHARED / name).read_bytes() == other.read_bytes(), \
        f"{name} differs from cwva-py's copy"


def test_rson():
    for case in _cases("rson.json")["cases"]:
        if case.get("error"):
            with pytest.raises(ValueError):
                rson.loads(case["input"])
        else:
            assert rson.loads(case["input"]) == case["expect"], case["name"]


def test_token():
    """The dashboard only MINTS tokens; the window cases are the server's."""
    for case in _cases("token.json")["cases"]:
        if "hashcode" in case:
            assert java_hashcode(case["phrase"]) == case["hashcode"], case["phrase"]
        elif "token" in case:
            assert str(case["ms"] * java_hashcode(case["phrase"])) == case["token"]


def test_label():
    table = _cases("label.json")
    assert label_rule.PATTERN == table["pattern"], "the module must use the table's pattern"
    assert label_rule.MAX_LENGTH == table["max_length"]
    for case in table["cases"]:
        verdict = label_rule.problem(case["label"]) is None
        assert verdict == case["valid"], (case["label"], case.get("why"))
        # and the pattern-plus-length form cwva-py's SHACL uses agrees
        shacl = bool(re.fullmatch(table["pattern"], case["label"])) and \
            1 <= len(case["label"]) <= table["max_length"]
        assert shacl == case["valid"], case["label"]


def test_loopback():
    for case in _cases("loopback.json")["cases"]:
        assert is_loopback(case["bindHost"]) == case["loopback"], case


def test_host():
    for case in _cases("host.json")["cases"]:
        assert allowed_host(case["host"], case["port"]) == case["allowed"], case


def test_domain():
    """The `dashboard` column: `config.domain` refuses blank and absent values,
    which cwva-py reads as visualartsdna.org (L-0091)."""
    from cwva_dashboard import config as cfgmod

    for case in _cases("domain.json")["cases"]:
        try:
            got = cfgmod.domain({"domain": case["raw"]})
        except ValueError:
            got = None
        assert got == case["dashboard"], case
