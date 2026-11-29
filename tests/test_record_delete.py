"""Delete Record: refused while anything else mentions it (2026-11-29)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from conftest import TEST_DOMAIN
from cwva_dashboard.main import create_app
from cwva_dashboard.promotion.driver import PromotionDriver
from cwva_dashboard.promotion.drafts import DraftIndex
from cwva_dashboard.promotion.layout import Layout
from cwva_dashboard.promotion.qa_git import QAGit
from cwva_dashboard.promotion.transports import FilesTransport

W = TEST_DOMAIN + "/work/"
PFX = ("@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
       "@prefix schema: <https://schema.org/> .\n"
       f"@prefix work: <{W}> .\n")
LAY = Layout.default()
DATA = LAY.dir("work_ttl")


def _put(root, rel, text):
    p = Path(root) / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(PFX + text)


@pytest.fixture
def env(tmp_path):
    qa_root, sot = tmp_path / "qa", tmp_path / "sot"
    qa_root.mkdir(); sot.mkdir()
    _put(qa_root, f"{DATA}/licenseWorks.ttl", 'work:CC-4-0 rdfs:label "Licence" .\n')
    _put(qa_root, f"{DATA}/license.ttl",
         '<http://www.w3.org/2004/02/skos/core#data> rdfs:label "Data" ;\n'
         '  <http://purl.org/dc/terms/license> work:CC-4-0 .\n')
    _put(qa_root, f"{DATA}/w1.ttl", 'work:w1 rdfs:label "Sunset" ;\n'
         f'  schema:image <{TEST_DOMAIN}/images/Sunset.jpg> .\n')
    _put(qa_root, f"{LAY.dir('tags_ttl')}/notes.ttl", 'work:w1 rdfs:comment "a note" .\n')
    qa = QAGit.init(qa_root)
    qa.commit("baseline")
    driver = PromotionDriver(qa, FilesTransport(sot), layout=LAY)
    app = create_app(domain=TEST_DOMAIN, sandbox_root=qa_root, enforce_landlock=False,
                     audit_path=tmp_path / "audit.jsonl", promotion_driver=driver)
    with TestClient(app) as c:
        yield c, qa_root, qa


def _post(c, step, *paths, q="lic"):
    return c.post("/delete", data={"q": q, "step": step, "path": list(paths)})


def test_the_card_and_the_search(env):
    c, *_ = env
    assert 'href="delete"' in c.get("/").text
    page = c.get("/delete", params={"q": "licen"}).text
    assert "licenseWorks.ttl" in page and "license.ttl" in page and "w1.ttl" not in page


def test_a_cited_record_is_refused_and_names_who_cites_it(env):
    c, qa_root, _ = env
    r = _post(c, "delete", f"{DATA}/licenseWorks.ttl")
    assert r.status_code == 409
    assert "license.ttl" in r.text and "cites" in r.text
    assert (qa_root / DATA / "licenseWorks.ttl").exists()


def test_a_record_described_by_a_tags_file_is_refused(env):
    c, *_ = env
    r = _post(c, "check", f"{DATA}/w1.ttl", q="Sunset")
    assert "describes" in r.text and "notes.ttl" in r.text and "Not deleted" in r.text


def test_the_citing_file_and_the_record_go_together_and_come_back(env):
    c, qa_root, qa = env
    both = (f"{DATA}/licenseWorks.ttl", f"{DATA}/license.ttl")
    chk = _post(c, "check", *both)
    assert "Nothing else mentions" in chk.text
    r = _post(c, "delete", *both)
    assert r.status_code == 200 and "Preview Staged" in r.text
    assert not (qa_root / DATA / "licenseWorks.ttl").exists()
    assert set(both) <= set(qa.uncommitted_paths())
    labels = [d["label"] for d in DraftIndex(qa, layout=LAY).list()[0]]
    assert "licenseWorks.ttl (deleted)" in labels
    assert c.post("/episode/abandon").status_code in (200, 303)
    assert (qa_root / DATA / "licenseWorks.ttl").exists(), "Discard puts it back"
    assert not qa.uncommitted_paths()


def test_a_record_with_a_draft_or_outside_the_data_folder_is_refused(env):
    c, qa_root, _ = env
    (qa_root / DATA / "licenseWorks.ttl").write_text(PFX + 'work:CC-4-0 rdfs:label "Edited" .\n')
    assert "has a draft" in _post(c, "check", f"{DATA}/licenseWorks.ttl").text
    for bad in (f"{DATA}/../../x.ttl", f"{LAY.dir('tags_ttl')}/notes.ttl", "/etc/passwd"):
        r = _post(c, "delete", bad)
        assert r.status_code == 409 and "only a record file" in r.text, bad


def test_the_files_a_record_names_are_listed_as_staying(env):
    c, qa_root, _ = env
    (qa_root / LAY.dir("tags_ttl") / "notes.ttl").unlink()
    QAGit(qa_root).commit("drop the note")
    r = _post(c, "check", f"{DATA}/w1.ttl", q="Sunset")
    assert "Sunset.jpg" in r.text and "stay in the collection" in r.text


def test_distributing_the_deletion_removes_it_from_the_collection(env, tmp_path):
    import re

    c, qa_root, qa = env
    sot = tmp_path / "sot"
    import shutil

    for f in qa_root.rglob("*.ttl"):  # the SOT holds what QA was baselined from
        if ".git" not in f.parts and ".qa" not in f.parts:
            dst = sot / f.relative_to(qa_root)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(f, dst)
    both = (f"{DATA}/licenseWorks.ttl", f"{DATA}/license.ttl")
    _post(c, "delete", *both)
    page = c.get("/staged/preview").text
    assert "Deletes from the collection (2)" in page
    assert f"{DATA}/licenseWorks.ttl" in page and f"{DATA}/license.ttl" in page
    token = re.search(r'name="token" value="([^"]+)"', page).group(1)
    r = c.post("/rdf/entry/approve", data={"token": token})
    assert r.status_code == 200, r.text[-500:]
    assert not (sot / DATA / "licenseWorks.ttl").exists()
    assert (sot / DATA / "w1.ttl").exists()
