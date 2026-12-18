"""Law 13 (Rick, 2026-12-18): a resource is found by its WHOLE IRI.

The dashboard's linked data audit (2026-12-18) found nine places that found a
record or file by the last part of an IRI, or by a file name. Every one gave
the right answer on a collection with one base, and the wrong one as soon as
a second base appears. Each test puts a second IRI with the same last part
beside the real one.
"""

from __future__ import annotations

from rdflib import Graph, URIRef
from rdflib.namespace import RDF, RDFS

from cwva_dashboard.dts.recall import source_document
from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools.edit_tools import list_editable
from cwva_dashboard.tools.record_tools import art_form_names
from cwva_dashboard.tools.report_tools import storage_rows

VAD = "http://visualartsdna.org/model/"
WORK = "http://visualartsdna.org/work/"
ELSEWHERE = "http://example.org/other/"


def test_a_work_is_known_by_its_types_FULL_IRI(tmp_path):
    """D2: a class called `Watercolor` in another vocabulary is not a work."""
    model = Graph()
    model.add((URIRef(VAD + "Watercolor"), RDFS.subClassOf, URIRef(VAD + "ArtForm")))
    forms = art_form_names(model)
    assert VAD + "Watercolor" in forms and "Watercolor" not in forms

    ops = FileOps(Sandbox.open(tmp_path / "stage", create=True))
    for guid, cls in (("mine", VAD + "Watercolor"), ("theirs", ELSEWHERE + "Watercolor")):
        ops.write_text(f"ttl/data/{guid}.ttl",
                       f'<{WORK}{guid}> a <{cls}> ; '
                       f'<http://www.w3.org/2000/01/rdf-schema#label> "{guid}" .\n',
                       make_parents=True)
    got = list_editable(ops, "ttl/data", forms)["records"]
    assert [r["label"] for r in got] == ["mine"]


def test_the_report_shows_the_STATED_thumbnail_or_the_image():
    """D1: no address is made by editing another one's text."""
    g = Graph().parse(data=f"""
        @prefix vad: <{VAD}> . @prefix schema: <https://schema.org/> .
        @prefix work: <{WORK}> .
        <{WORK}a> schema:image <http://visualartsdna.org/images/A.jpg> ;
            schema:thumbnailUrl <http://visualartsdna.org/small/A.jpg> .
        <{WORK}b> schema:image <http://visualartsdna.org/images/B.jpg> .
        work:pa vad:hasArtwork work:a ; vad:dispositionId "2026.1" .
        work:pb vad:hasArtwork work:b ; vad:dispositionId "2026.2" .
        """, format="turtle")
    rows = {r["work"]: r for r in storage_rows(g)}
    assert rows[WORK + "a"]["thumbnail"] == "http://visualartsdna.org/small/A.jpg"
    assert rows[WORK + "b"]["thumbnail"] == "http://visualartsdna.org/images/B.jpg"


def test_a_document_elsewhere_is_not_read_from_this_collections_folder():
    """D8: `<elsewhere>/notes.md` is not the local `notes.md`."""
    base = "http://visualartsdna.org/documents/"
    g = Graph()
    mine, theirs = URIRef(WORK + "e1"), URIRef(WORK + "e2")
    the_md = URIRef("http://visualartsdna.org/thesaurus/mdDocument")
    g.add((mine, the_md, URIRef(base + "notes.md")))
    g.add((theirs, the_md, URIRef(ELSEWHERE + "notes.md")))
    kw = {"docs_base": base, "docs_dir": "content/documents"}
    assert source_document(g, mine, **kw) == "content/documents/notes.md"
    assert source_document(g, theirs, **kw) == ""
