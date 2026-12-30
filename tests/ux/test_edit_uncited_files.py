"""A file an Edit Record save stops citing (Rick, 2026-12-30).

A background's PNG was swapped for a JPG under another name; the PNG stayed in
the sandbox, staged, citing nothing, and Drafts warned it would be distributed.
Never distributed and cited by nothing: trashed with the save, recoverable by
Discard changes. Distributed, or cited elsewhere: kept, and said so.
"""

from __future__ import annotations

import re

import pytest
from fastapi.testclient import TestClient

from cwva_dashboard.inbox import Inbox
from cwva_dashboard.main import create_app
from cwva_dashboard.promotion.driver import PromotionDriver
from cwva_dashboard.promotion.layout import Layout
from cwva_dashboard.promotion.qa_git import QAGit
from cwva_dashboard.promotion.transports import FilesTransport
from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools.record_tools import documents_base, image_base

from conftest import TEST_DOMAIN

IMG = image_base(TEST_DOMAIN)
PATH = "content/ttl/data/e1.ttl"


def _entity(guid, image):
    return f"""@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
@prefix schema: <https://schema.org/> .
@prefix skos: <http://www.w3.org/2004/02/skos/core#> .
@prefix the: <http://visualartsdna.org/thesaurus/> .
<{TEST_DOMAIN}/work/{guid}> a the:Image ;
    rdfs:label "Sunlit {guid}" ;
    the:topic the:Background ;
    skos:definition "A chamber" ;
    skos:inScheme the:entities ;
    schema:image <{IMG}{image}> .
"""


@pytest.fixture
def env(tmp_path):
    root = tmp_path / "qa"
    root.mkdir()
    qa = QAGit.init(root)
    layout = Layout.default()
    data = root / layout.dir("work_ttl")
    data.mkdir(parents=True)
    (data / "e1.ttl").write_text(_entity("e1", "Sunlit.png"))
    ops = FileOps(Sandbox.open(root))
    ops.write_bytes(f"{layout.dir('image')}/Sunlit.png", b"\x89PNGold", make_parents=True)
    drop = tmp_path / "drop"
    drop.mkdir()
    (drop / "Sunlit.jpg").write_bytes(b"\xff\xd8new")
    app = create_app(
        domain=TEST_DOMAIN, sandbox_root=root, enforce_landlock=False,
        audit_path=tmp_path / "audit.jsonl",
        inbox=Inbox(drop, extensions={"image": (".jpg", ".png")}),
        promotion_driver=PromotionDriver(
            qa, FilesTransport(tmp_path / "sot"), layout=layout,
            image_base=IMG, documents_base=documents_base(TEST_DOMAIN)),
    )
    with TestClient(app) as c:
        yield c, qa, root / layout.dir("image")


def _swap(c):
    html = c.get(f"/edit/open?path={PATH}").text
    values = dict(re.findall(
        r'<input type="[^"]*" id="([^"]+)" name="[^"]+" value="([^"]*)"', html))
    values.update({"path": PATH, "https://schema.org/image": "Sunlit.jpg"})
    return c.post("/edit/save", data=values)


def test_a_never_distributed_file_the_save_stops_citing_is_removed(env):
    c, qa, images = env
    r = _swap(c)
    assert r.status_code == 200, r.text[-600:]
    assert "Sunlit.jpg" in (qa.root / PATH).read_text()
    assert not (images / "Sunlit.png").exists()
    assert not (images / "Sunlit.png.ptr").exists()
    assert "no longer cited" in r.text and "removed" in r.text
    # and Discard changes brings it back
    c.post("/episode/abandon")
    assert (images / "Sunlit.png").read_bytes() == b"\x89PNGold"


def test_a_distributed_file_is_kept_and_reported(env):
    c, qa, images = env
    qa.commit("distributed")
    r = _swap(c)
    assert r.status_code == 200
    assert (images / "Sunlit.png").exists()
    assert "already distributed" in r.text


def test_a_file_another_record_cites_is_kept(env):
    c, qa, images = env
    (qa.root / "content/ttl/data/e2.ttl").write_text(_entity("e2", "Sunlit.png"))
    r = _swap(c)
    assert r.status_code == 200
    assert (images / "Sunlit.png").exists()
    assert "another record still cites it" in r.text
