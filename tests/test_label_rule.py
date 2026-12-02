"""The shared label rule, at every place a label enters the dashboard (RS-11)."""

from __future__ import annotations

import pytest

from cwva_dashboard import label_rule
from cwva_dashboard.dts.derive import Proposal, assess
from cwva_dashboard.dts.incipient import Incipient, _label_for
from cwva_dashboard.tools.base import ToolError, validate_args

SCHEMA = {"type": "object", "properties": {"label": {"type": "string", "format": "label"}}}


def test_a_typed_label_is_trimmed_then_checked():
    assert validate_args(SCHEMA, {"label": "  Sunset  "}) == {"label": "Sunset"}
    for bad in ("", "a<b", "x" * 101, "line\nbreak"):
        with pytest.raises(ToolError, match="label"):
            validate_args(SCHEMA, {"label": bad})


def test_every_label_argument_carries_the_format():
    """Offered == enforced: each tool argument that becomes a record's
    rdfs:label declares the shared rule."""
    from conftest import TEST_DOMAIN
    from cwva_dashboard.tools.fileops_tools import build_default_registry

    reg = build_default_registry(domain=TEST_DOMAIN)
    checked = {}
    for s in reg.schemas():
        props = s["inputSchema"]["properties"]
        for key in ("label", "name"):
            spec = props.get(key)
            if spec and "rdfs:label" in str(spec.get("description", "")) or \
                    (spec and s["name"] in ("record.new_artist_profile", "record.edit_artist_profile")):
                checked[(s["name"], key)] = spec.get("format")
    assert checked, "found no label arguments at all"
    assert all(f == "label" for f in checked.values()), {k: v for k, v in checked.items() if v != "label"}


def test_a_generated_criticism_label_always_fits():
    long_title = "A " + "very " * 30 + "long title"
    out = Incipient(document="d.md")
    out.work_label, out.source = long_title, "chatGpt"
    label = _label_for(out, "")
    assert label_rule.problem(label) is None
    assert label.endswith(" Criticism chatGpt"), "the source is never the part cut"
    out.work_label = "Sunset"
    assert _label_for(out, "") == "Sunset Criticism chatGpt"


def test_a_proposed_concept_with_a_bad_label_is_a_finding_not_a_write():
    p = Proposal(label="x" * 120)
    assess([p], document="", label_index={})
    assert p.status == "bad_label" and not p.include_by_default
    assert "100 characters" in p.notes[0]
