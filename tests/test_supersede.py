"""Supersede Entity: the old entity stays, marked, pointing at the new one.

Rick, 2026-12-13: a revised criticism gets a NEW entity with a fresh DTS run,
and the old one is superseded rather than deleted (concept groundings cite it
through `the:srcEntity`, and its IRI is published). Entities only: a revised
work is an edit. cwva-py's notice reads the same triples (ledger L-0111).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import DCTERMS, OWL, SKOS, XSD

from conftest import TEST_DOMAIN
from cwva_dashboard.main import create_app
from cwva_dashboard.promotion.driver import PromotionDriver
from cwva_dashboard.promotion.layout import Layout
from cwva_dashboard.promotion.qa_git import QAGit
from cwva_dashboard.promotion.transports import FilesTransport
from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools.base import ToolError
from cwva_dashboard.tools.edit_tools import is_deprecated
from cwva_dashboard.tools.supersede_tools import build_supersede_tools

W = TEST_DOMAIN + "/work/"
LAY = Layout.default()
DATA = LAY.dir("work_ttl")
PFX = ("@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
       "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
       "@prefix the: <http://visualartsdna.org/thesaurus/> .\n"
       "@prefix schema: <https://schema.org/> .\n"
       "@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
       f"@prefix work: <{W}> .\n")


def _entity(guid, label, date="2026-06-03"):
    return (f'work:{guid} a the:AI ; rdfs:label "{label}" ;\n'
            f'  skos:inScheme the:entities ; the:tag work:w1 ;\n'
            f'  the:mdDocument <{TEST_DOMAIN}/documents/{guid}.md> ;\n'
            f'  schema:datePublished "{date}"^^xsd:date .\n')


FILES = {
    "old": _entity("old", "Swing criticism"),
    "new": _entity("new", "Swing criticism, revised", "2026-12-13"),
    "w1": 'work:w1 a <http://visualartsdna.org/model/Sculpture> ; rdfs:label "Swing" .\n',
}


def _put(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(PFX + text)


@pytest.fixture
def ops(tmp_path):
    fileops = FileOps(Sandbox.open(tmp_path / "stage", create=True))
    for guid, text in FILES.items():
        fileops.write_text(f"{DATA}/{guid}.ttl", PFX + text, make_parents=True)
    return fileops


@pytest.fixture
def supersede():
    (tool,) = build_supersede_tools(TEST_DOMAIN, layout=LAY)
    assert tool.name == "record.supersede"
    return tool.handler


def _graph(fileops, guid):
    return Graph().parse(data=fileops.read_text(f"{DATA}/{guid}.ttl"), format="turtle")


# -- the tool ----------------------------------------------------------------

def test_supersede_writes_the_triples_cwva_py_reads(ops, supersede):
    out = supersede(ops, path=f"{DATA}/old.ttl", replaced_by="work:new",
                    note="revised criticism")
    old, new = URIRef(W + "old"), URIRef(W + "new")
    g = _graph(ops, "old")
    # Typed boolean, an IRI (never a literal), and a note that names the
    # replacement by label so the page reads without following the link.
    assert (old, OWL.deprecated, Literal(True, datatype=XSD.boolean)) in g
    assert (old, DCTERMS.isReplacedBy, new) in g
    note = str(g.value(old, SKOS.historyNote))
    assert "Swing criticism, revised" in note and "revised criticism" in note
    assert (new, DCTERMS.replaces, old) in _graph(ops, "new")
    assert is_deprecated(g, old) and not is_deprecated(_graph(ops, "new"), new)
    assert sorted(out["written"]) == sorted([f"{DATA}/old.ttl", f"{DATA}/new.ttl"])


def test_nothing_the_old_record_said_is_lost(ops, supersede):
    before = _graph(ops, "old")
    supersede(ops, path=f"{DATA}/old.ttl", replaced_by=W + "new")
    after = _graph(ops, "old")
    assert set(before) <= set(after)
    assert len(after) == len(before) + 3


@pytest.mark.parametrize("replaced_by,code", [
    ("work:old", "bad_replacement"),          # itself
    ("work:w1", "bad_replacement"),           # a work, not an entity
    ("work:missing", "not_found"),
    ("http://elsewhere.example/work/new", "bad_replacement"),
    ("work:../w1", "bad_replacement"),
])
def test_the_replacement_must_be_a_current_entity_of_this_collection(
        ops, supersede, replaced_by, code):
    with pytest.raises((ToolError, FileNotFoundError)) as e:
        supersede(ops, path=f"{DATA}/old.ttl", replaced_by=replaced_by)
    if isinstance(e.value, ToolError):
        assert e.value.code == code
    assert not is_deprecated(_graph(ops, "old"), URIRef(W + "old"))


def test_only_entities_are_superseded(ops, supersede):
    with pytest.raises(ToolError) as e:
        supersede(ops, path=f"{DATA}/w1.ttl", replaced_by="work:new")
    assert e.value.code == "not_an_entity"


def test_twice_is_refused_and_a_chain_is_refused(ops, supersede):
    supersede(ops, path=f"{DATA}/old.ttl", replaced_by="work:new")
    with pytest.raises(ToolError) as e:
        supersede(ops, path=f"{DATA}/old.ttl", replaced_by="work:new")
    assert e.value.code == "already_superseded"
    ops.write_text(f"{DATA}/third.ttl", PFX + _entity("third", "Third"))
    with pytest.raises(ToolError) as e:
        supersede(ops, path=f"{DATA}/third.ttl", replaced_by="work:old")
    assert e.value.code == "bad_replacement"


@pytest.mark.parametrize("triples,expected", [
    ('owl:deprecated true', True),
    ('owl:deprecated "true"', True),
    ('owl:deprecated "1"', True),
    ('owl:deprecated false', False),
    ('dct:isReplacedBy work:new', True),   # a replacement alone is enough
])
def test_is_deprecated_is_cwva_pys_rule(triples, expected):
    g = Graph().parse(data=PFX + "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
                      "@prefix dct: <http://purl.org/dc/terms/> .\n"
                      f"work:x rdfs:label \"x\" ; {triples} .\n", format="turtle")
    assert is_deprecated(g, W + "x") is expected


# -- the board and standing queries skip it ----------------------------------

def _board_query(name):
    root = Path(__file__).resolve().parents[1] / "config" / "sparql"
    return (root / name).read_text()


def _store(*texts):
    g = Graph()
    for t in texts:
        g.parse(data=PFX + "@prefix ops: <http://visualartsdna.org/operations/> .\n"
                "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
                "@prefix dct: <http://purl.org/dc/terms/> .\n" + t, format="turtle")
    return g


DONE = ' ; ops:status [ ops:summaryCurated [ ops:at "2026-06-03T00:00:00Z"^^xsd:dateTime ] ] .\n'
STARTED = ' ; ops:status [ ops:derived [ ops:at "2026-12-13T00:00:00Z"^^xsd:dateTime ] ] .\n'


def test_a_superseded_entity_does_not_count_as_the_works_criticism():
    old = _entity("old", "Old").rstrip(" .\n") + " ; dct:isReplacedBy work:new" + DONE
    new = _entity("new", "New").rstrip(" .\n") + STARTED
    g = _store(old, new)
    records = lambda q: {str(r.record) for r in g.query(_board_query(q))}
    assert records("board/criticism_entity.sparql") == {W + "new"}
    assert records("board/dts_started.sparql") == {W + "new"}
    # The finished OLD run must not make the work read "DTS complete" while its
    # replacement is still under way.
    assert records("board/dts_done.sparql") == set()


def test_a_superseded_entity_is_not_pending_extraction():
    g = _store('work:old rdfs:label "Old" ; the:conceptsExtracted false ;'
               ' owl:deprecated true .\n',
               'work:other rdfs:label "Other" ; the:conceptsExtracted false .\n')
    got = {str(r.item) for r in g.query(_board_query("concepts_extracted_false.sparql"))}
    assert got == {W + "other"}


# -- the page ------------------------------------------------------------------

@pytest.fixture
def env(tmp_path):
    qa_root, sot = tmp_path / "qa", tmp_path / "sot"
    qa_root.mkdir(); sot.mkdir()
    for guid, text in FILES.items():
        _put(qa_root, f"{DATA}/{guid}.ttl", text)
    qa = QAGit.init(qa_root)
    qa.commit("baseline")
    driver = PromotionDriver(qa, FilesTransport(sot), layout=LAY)
    app = create_app(domain=TEST_DOMAIN, sandbox_root=qa_root, enforce_landlock=False,
                     audit_path=tmp_path / "audit.jsonl", promotion_driver=driver)
    with TestClient(app) as c:
        yield c, qa_root, qa


def _check(c, old, new, note=""):
    return c.post("/supersede", data={"old": old, "new": new, "note": note,
                                      "step": "check"})


def _shas(page):
    import re
    return {k: re.search(rf'name="{k}" value="([0-9a-f]+)"', page).group(1)
            for k in ("old_sha", "new_sha")}


def _supersede(c, old, new, note=""):
    shas = _shas(_check(c, old, new, note).text)
    return c.post("/supersede", data={"old": old, "new": new, "note": note,
                                      "step": "supersede", **shas})


def test_the_card_and_the_pickers(env):
    c, *_ = env
    assert 'href="supersede"' in c.get("/").text
    page = c.get("/supersede").text
    # Entities only: the work is not offered.
    assert "Swing criticism, revised" in page and f"{DATA}/old.ttl" in page
    assert f"{DATA}/w1.ttl" not in page


def test_supersede_through_the_page_is_a_draft(env):
    c, qa_root, qa = env
    r = _supersede(c, f"{DATA}/old.ttl", f"{DATA}/new.ttl", note="revised")
    assert r.status_code == 200, r.text
    assert "Superseded in the sandbox" in r.text
    g = Graph().parse(qa_root / DATA / "old.ttl")
    assert (URIRef(W + "old"), DCTERMS.isReplacedBy, URIRef(W + "new")) in g
    assert {f"{DATA}/old.ttl", f"{DATA}/new.ttl"} <= set(qa.uncommitted_paths())
    # Once superseded it is no longer offered on either side, and Edit Record
    # still lists it, marked.
    page = c.get("/supersede").text
    assert f'value="{DATA}/old.ttl"' not in page
    assert "(superseded)" in c.get("/edit", params={"kind": "entity"}).text


def test_a_refusal_is_shown_and_writes_nothing(env):
    c, qa_root, qa = env
    r = c.post("/supersede", data={"old": f"{DATA}/old.ttl", "new": f"{DATA}/old.ttl"})
    assert r.status_code == 409 and "same record" in r.text
    assert not qa.uncommitted_paths()


def test_a_path_not_from_the_list_is_refused(env):
    c, _, qa = env
    r = c.post("/supersede", data={"old": f"{DATA}/w1.ttl", "new": f"{DATA}/new.ttl"})
    assert r.status_code == 400
    assert not qa.uncommitted_paths()


def test_a_superseded_entity_leaves_the_dts_queues(env):
    c, *_ = env
    assert "guid=old" in c.get("/dts").text
    _supersede(c, f"{DATA}/old.ttl", f"{DATA}/new.ttl")
    page = c.get("/dts").text
    assert "guid=old" not in page and "guid=new" in page


def test_the_armed_gates_pass_a_supersession(tmp_path):
    """Armed exactly as create_app arms them: a gate that never ran cannot be
    the reason this passes."""
    from cwva_dashboard.tools.record_tools import documents_base, image_base

    qa_root, sot = tmp_path / "qa", tmp_path / "sot"
    qa_root.mkdir(); sot.mkdir()
    for guid, text in FILES.items():
        _put(qa_root, f"{DATA}/{guid}.ttl", text)
        doc = qa_root / LAY.dir("document") / f"{guid}.md"
        doc.parent.mkdir(parents=True, exist_ok=True)
        doc.write_text(f"# {guid}\n")
    qa = QAGit.init(qa_root)
    qa.commit("baseline")
    driver = PromotionDriver(qa, FilesTransport(sot), layout=LAY,
                             image_base=image_base(TEST_DOMAIN),
                             documents_base=documents_base(TEST_DOMAIN))
    ops = FileOps(Sandbox.open(qa_root))
    (tool,) = build_supersede_tools(TEST_DOMAIN, layout=LAY)
    tool.handler(ops, path=f"{DATA}/old.ttl", replaced_by="work:new")
    out = driver.preview(workflow="supersede", description="old -> new")
    assert out["status"] == "previewed", out
    assert out["manifest"] == {"adds": 0, "modifies": 2, "deletes": 0}


# -- the confirmation (Rick, 2026-12-14: two titles one word apart) ----------

def test_check_shows_both_records_in_full_and_writes_nothing(env):
    c, _, qa = env
    page = _check(c, f"{DATA}/old.ttl", f"{DATA}/new.ttl").text
    assert "Superseding this" in page and "with this" in page
    # Both documents, both dates, the shared work, and each WHOLE file.
    assert "old.md" in page and "new.md" in page
    assert "2026-06-03" in page and "2026-12-13" in page
    assert "Swing" in page
    assert "work:old a the:AI" in page and "work:new a the:AI" in page
    # The word the old title lacks is the one that is highlighted.
    assert "<mark>revised</mark>" in page
    assert 'value="supersede"' in page
    assert not qa.uncommitted_paths()


def test_the_picker_names_each_entitys_document(env):
    c, *_ = env
    page = c.get("/supersede").text
    assert "old.md" in page and "new.md" in page


def test_identical_titles_are_called_out(env):
    c, qa_root, _ = env
    _put(qa_root, f"{DATA}/twin.ttl", _entity("twin", "Swing criticism, revised"))
    page = _check(c, f"{DATA}/twin.ttl", f"{DATA}/new.ttl").text
    assert "SAME title" in page


def test_a_record_changed_after_the_check_is_refused(env):
    c, qa_root, qa = env
    shas = _shas(_check(c, f"{DATA}/old.ttl", f"{DATA}/new.ttl").text)
    _put(qa_root, f"{DATA}/new.ttl", _entity("new", "Something else entirely"))
    r = c.post("/supersede", data={"old": f"{DATA}/old.ttl", "new": f"{DATA}/new.ttl",
                                   "step": "supersede", **shas})
    assert r.status_code == 409 and "changed since you checked" in r.text
    assert not is_deprecated(Graph().parse(qa_root / DATA / "old.ttl"), W + "old")


def test_superseding_without_a_check_is_refused(env):
    c, qa_root, _ = env
    r = c.post("/supersede", data={"old": f"{DATA}/old.ttl", "new": f"{DATA}/new.ttl",
                                   "step": "supersede"})
    assert r.status_code == 409
    assert not is_deprecated(Graph().parse(qa_root / DATA / "old.ttl"), W + "old")


def test_a_tag_outside_this_collection_is_shown_by_its_FULL_IRI(env):
    """D5 (law 13): a tag is looked up by its whole IRI. `elsewhere/w1` shares
    its last part with this collection's `w1` ("Swing") and is not it."""
    c, qa_root, _ = env
    other = "http://example.org/elsewhere/w1"
    _put(qa_root, f"{DATA}/foreign.ttl",
         _entity("foreign", "Tagged elsewhere").replace("the:tag work:w1", f"the:tag <{other}>"))
    page = _check(c, f"{DATA}/foreign.ttl", f"{DATA}/new.ttl").text
    assert other in page
    page = _check(c, f"{DATA}/old.ttl", f"{DATA}/new.ttl").text
    assert "Swing" in page
