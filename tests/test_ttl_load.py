"""Load TTL: checked whole, copied in, originals archived (2026-11-29)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import TEST_DOMAIN
from cwva_dashboard import ttl_load as tl
from cwva_dashboard.main import create_app
from cwva_dashboard.promotion.driver import PromotionDriver
from cwva_dashboard.promotion.layout import Layout
from cwva_dashboard.promotion.qa_git import QAGit
from cwva_dashboard.promotion.transports import FilesTransport

W = TEST_DOMAIN + "/work/"
G1, G2 = "11111111-1111-4111-8111-111111111111", "22222222-2222-4222-8222-222222222222"
PFX = "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"


def _rec(guid, label="A work"):
    return PFX + f'<{W}{guid}> rdfs:label "{label}" .\n'


def _put(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


@pytest.fixture
def env(tmp_path):
    qa_root, sot, stage = tmp_path / "qa", tmp_path / "sot", tmp_path / "stage"
    qa_root.mkdir(); sot.mkdir(); stage.mkdir()
    layout = Layout.default()
    _put(qa_root, f"{layout.dir('work_ttl')}/{G2}.ttl", _rec(G2, "Old"))
    qa = QAGit.init(qa_root)
    qa.commit("baseline")
    driver = PromotionDriver(qa, FilesTransport(sot), layout=layout)
    app = create_app(domain=TEST_DOMAIN, sandbox_root=qa_root, enforce_landlock=False,
                     audit_path=tmp_path / "audit.jsonl", promotion_driver=driver,
                     ttl_load=str(stage))
    with TestClient(app) as c:
        yield c, qa_root, stage, layout


def _plan(c, stage, qa_root, layout):
    return tl.plan(stage, sandbox_root=qa_root, layout=layout, work_ns=W,
                   uncommitted=QAGit(qa_root).uncommitted_paths())


def test_the_card_is_there_only_when_configured(env, tmp_path):
    c, *_ = env
    assert 'href="ttl-load"' in c.get("/").text
    root = tmp_path / "other"
    root.mkdir()
    bare = create_app(domain=TEST_DOMAIN, sandbox_root=root, enforce_landlock=False,
                      audit_path=tmp_path / "b.jsonl")
    with TestClient(bare) as c2:
        assert 'href="ttl-load"' not in c2.get("/").text
        assert c2.get("/ttl-load").status_code == 404


def test_a_good_load_copies_in_archives_and_stages(env):
    c, qa_root, stage, layout = env
    _put(stage, f"data/{G1}.ttl", _rec(G1))
    _put(stage, f"data/{G2}.ttl", _rec(G2, "New"))
    _put(stage, "tags/notes.ttl", PFX + f'<{W}{G1}> rdfs:comment "x" .\n')
    _put(stage, "vocab/terms.ttl", PFX + '<http://visualartsdna.org/thesaurus/T> rdfs:label "T" .\n')
    page = c.get("/ttl-load").text
    assert "replaces a record" in page and "Load 4 file(s)" in page
    fp = _plan(c, stage, qa_root, layout).fingerprint
    r = c.post("/ttl-load", data={"fingerprint": fp})
    assert r.status_code == 200, r.text
    assert (qa_root / layout.dir("work_ttl") / f"{G1}.ttl").read_text() == _rec(G1)
    assert "New" in (qa_root / layout.dir("work_ttl") / f"{G2}.ttl").read_text()
    assert (qa_root / layout.dir("tags_ttl") / "notes.ttl").is_file()
    assert (qa_root / layout.dir("vocab_ttl") / "terms.ttl").is_file()
    assert not list((stage / "data").iterdir()), "originals left the folder"
    [run] = list((stage / "loaded").iterdir())
    assert (run / "data" / f"{G1}.ttl").read_text() == _rec(G1), "and were kept"
    staged = set(QAGit(qa_root).uncommitted_paths())
    assert f"{layout.dir('work_ttl')}/{G1}.ttl" in staged
    assert c.get("/api/episode").json().get("workflow") == "ttl_load"


@pytest.mark.parametrize("rel, text, says", [
    (f"data/{G1}.ttl", "this is not turtle", "Turtle syntax"),
    (f"data/{G1}.ttl", PFX + f'<{W}{G1}> rdfs:seeAlso <bj.net> .\n', "relative IRI"),
    (f"data/{G1}.ttl", _rec(G1) + f'<{W}other> rdfs:label "B" .\n', "2 named subjects"),
    (f"data/{G1}.ttl", PFX + '<http://elsewhere.org/work/x> rdfs:label "A" .\n', "is not under"),
    ("data/wrongname.ttl", _rec(G1), f"name it {G1}.ttl"),
    ("data/My Work.ttl", _rec(G1), "rename it"),
    ("model/notes.txt", "hello", "only .ttl"),
    ("provenance/p.ttl", _rec(G1), "not one of"),
])
def test_one_bad_file_stops_the_whole_load(env, rel, text, says):
    c, qa_root, stage, layout = env
    _put(stage, "vocab/fine.ttl", PFX + '<http://visualartsdna.org/thesaurus/T> rdfs:label "T" .\n')
    _put(stage, rel, text)
    page = c.get("/ttl-load").text
    assert says in page and "Nothing will be loaded" in page
    p = _plan(c, stage, qa_root, layout)
    assert not p.ok
    r = c.post("/ttl-load", data={"fingerprint": p.fingerprint})
    assert r.status_code == 409
    assert not (qa_root / layout.dir("vocab_ttl") / "fine.ttl").exists()
    assert (stage / "vocab" / "fine.ttl").exists()


def test_a_record_with_a_draft_is_refused(env):
    c, qa_root, stage, layout = env
    (qa_root / layout.dir("work_ttl") / f"{G2}.ttl").write_text(_rec(G2, "Edited here"))
    _put(stage, f"data/{G2}.ttl", _rec(G2, "From the folder"))
    assert "has a draft" in c.get("/ttl-load").text


def test_a_folder_that_changed_since_it_was_shown_is_refused(env):
    c, qa_root, stage, layout = env
    _put(stage, f"data/{G1}.ttl", _rec(G1))
    fp = _plan(c, stage, qa_root, layout).fingerprint
    _put(stage, f"data/{G1}.ttl", _rec(G1, "Changed"))
    assert c.post("/ttl-load", data={"fingerprint": fp}).status_code == 409
    assert not (qa_root / layout.dir("work_ttl") / f"{G1}.ttl").exists()


def test_symlinks_are_refused(env, tmp_path):
    c, qa_root, stage, layout = env
    outside = _put(tmp_path, "secret.ttl", _rec(G1))
    (stage / "data").mkdir()
    os.symlink(outside, stage / "data" / f"{G1}.ttl")
    assert "not a plain file" in c.get("/ttl-load").text


def test_a_failed_write_puts_back_what_it_wrote(tmp_path):
    qa_root, stage = tmp_path / "qa", tmp_path / "stage"
    qa_root.mkdir()
    layout = Layout.default()
    _put(stage, f"data/{G1}.ttl", _rec(G1))
    _put(stage, f"data/{G2}.ttl", _rec(G2))
    p = tl.plan(stage, sandbox_root=qa_root, layout=layout, work_ns=W)

    from cwva_dashboard.sandbox.fileops import FileOps
    from cwva_dashboard.sandbox.paths import Sandbox

    real = FileOps(Sandbox.open(qa_root))

    class Failing:
        def __getattr__(self, n):
            return getattr(real, n)

        def write_bytes(self, rel, data, **kw):
            if G2 in rel:
                raise OSError("disk full")
            return real.write_bytes(rel, data, **kw)

    with pytest.raises(tl.LoadError, match="put back"):
        tl.apply(p, Failing())
    assert not (qa_root / layout.dir("work_ttl") / f"{G1}.ttl").exists()
    assert (stage / "data" / f"{G1}.ttl").exists(), "nothing archived"


@pytest.mark.parametrize("rel, text", [
    (f"data/{G1}.ttl", PFX + f'<{W}{G1}> rdfs:label "Trailing space " .\n'),
    (f"data/{G1}.ttl", PFX + f'<{W}{G1}> rdfs:label "{"x" * 101}" .\n'),
    ("vocab/terms.ttl", PFX + "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
     '<http://visualartsdna.org/thesaurus/T> a skos:Concept ; rdfs:label "a<b" .\n'),
])
def test_a_label_breaking_the_shared_rule_stops_the_load(env, rel, text):
    c, qa_root, stage, layout = env
    _put(stage, rel, text)
    page = c.get("/ttl-load").text
    assert "label" in page and "Nothing will be loaded" in page
