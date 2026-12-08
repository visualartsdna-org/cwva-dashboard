"""The board's expensive part is remembered, its clock-dependent part is not
(2026-12-08: 6-8 s per hub load on the real collection)."""

from __future__ import annotations

import os
import time
from pathlib import Path

from rdflib import Graph

from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools import workflow_tools as wt
from cwva_dashboard.workflow_state import board as B


def test_a_query_shared_by_two_workflows_runs_once(monkeypatch):
    calls = []
    real = B._hits
    monkeypatch.setattr(B, "_hits", lambda g, q: calls.append(q) or real(g, q))
    step = B.StepDef.from_dict({"id": "annotate", "label": "Annotate",
                                "query": "SELECT ?work WHERE { ?work ?p ?o }"})
    wf = lambda i: B.WorkflowDef(id=i, label=i, members_query="SELECT ?work WHERE { ?work ?p ?o }",
                                 steps=(step,))
    cfg = B.BoardConfig(workflows=(wf("A"), wf("B")))
    B.evaluate_board(cfg, Graph())
    assert calls.count(step.query) == 1


def _old(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    past = time.time_ns() - 10_000_000_000
    os.utime(path, ns=(past, past))


def test_an_unchanged_collection_is_not_requeried_and_a_change_is(tmp_path, monkeypatch):
    rec = '<http://x.org/work/w1> <http://www.w3.org/2000/01/rdf-schema#label> "W" .\n'
    _old(tmp_path / "data" / "w1.ttl", rec)
    ops = FileOps(Sandbox.open(tmp_path))
    calls = []
    real = B._hits
    monkeypatch.setattr(B, "_hits", lambda g, q: calls.append(q) or real(g, q))
    wt._BOARD_MEMO.clear()
    step = B.StepDef.from_dict({"id": "s", "label": "S",
                                "query": "SELECT ?work WHERE { ?work ?p ?o }"})
    cfg = B.BoardConfig(workflows=(B.WorkflowDef(
        id="A", label="A", members_query="SELECT ?work WHERE { ?work ?p ?o }", steps=(step,)),))
    from cwva_dashboard.promotion.layout import Layout

    lay = Layout.from_map({"work_ttl": "data", "entity_ttl": "data", "provenance_ttl": "prov"})
    tool = [t for t in wt.build_board_tools(cfg, layout=lay) if t.name == "workflow.board"][0]
    first = tool.handler(ops)
    tool.handler(ops)
    assert len(calls) == 1, "the second call reused the remembered hits"
    assert first["now"] != tool.handler(ops)["now"], "the clock-dependent part is fresh"
    _old(tmp_path / "data" / "w2.ttl", rec.replace("w1", "w2"))
    tool.handler(ops)
    assert len(calls) == 2, "a new record file means a fresh evaluation"
