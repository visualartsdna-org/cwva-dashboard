"""Load TTL brings the photos its files cite, matched by name (2026-12-15).

Rick's case: a new pigment in `palette.ttl` and one photo of its swatch. Loaded
without the photo the Turtle PASSES the gates (a thesaurus term's image is
reported, not required), so the match has to be made here.
"""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from conftest import TEST_DOMAIN
from cwva_dashboard import ttl_load as tl
from cwva_dashboard.inbox import Inbox
from cwva_dashboard.main import create_app
from cwva_dashboard.promotion.driver import PromotionDriver
from cwva_dashboard.promotion.layout import Layout
from cwva_dashboard.promotion.qa_git import QAGit
from cwva_dashboard.promotion.transports import FilesTransport
from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools.record_tools import documents_base, image_base

LAY = Layout.default()
IMG, VOCAB = LAY.dir("image"), LAY.dir("vocab_ttl")
BASE = image_base(TEST_DOMAIN)
PFX = ("@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
       "@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
       "@prefix schema: <https://schema.org/> .\n"
       "@prefix the: <http://visualartsdna.org/thesaurus/> .\n")


def _pigment(term, image):
    return (f'the:{term} a skos:Concept ; rdfs:label "{term}" ;\n'
            f"  schema:image <{BASE}{image}> .\n")


def _jpeg(colour):
    out = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(out, "JPEG")
    return out.getvalue()


RED, YELLOW, BLUE = _jpeg("red"), _jpeg("yellow"), _jpeg("blue")
OLD = PFX + _pigment("Vermilion", "VermilionDD.jpg")


class Env:
    def __init__(self, tmp):
        self.qa, self.sot = tmp / "qa", tmp / "sot"
        self.stage, self.drop = tmp / "stage", tmp / "drop"
        for d in (self.qa, self.sot, self.stage / "vocab", self.drop):
            d.mkdir(parents=True)
        ops = FileOps(Sandbox.open(self.qa))
        ops.write_text(f"{VOCAB}/palette.ttl", OLD, make_parents=True)
        ops.write_bytes(f"{IMG}/VermilionDD.jpg", RED, make_parents=True)
        self.git = QAGit.init(self.qa)
        self.git.commit("baseline")
        # Armed as create_app arms it: a gate that never ran proves nothing.
        self.driver = PromotionDriver(self.git, FilesTransport(self.sot), layout=LAY,
                                      image_base=BASE,
                                      documents_base=documents_base(TEST_DOMAIN))
        self.app = create_app(
            domain=TEST_DOMAIN, sandbox_root=self.qa, enforce_landlock=False,
            audit_path=tmp / "audit.jsonl", promotion_driver=self.driver,
            ttl_load=str(self.stage), inbox=Inbox(self.drop))

    def palette(self, text):
        (self.stage / "vocab" / "palette.ttl").write_text(text)

    def photo(self, name, data=YELLOW):
        (self.drop / name).write_bytes(data)

    def plan(self):
        return tl.plan(self.stage, sandbox_root=self.qa, layout=LAY,
                       work_ns=TEST_DOMAIN + "/work/", image_base=BASE,
                       inbox=Inbox(self.drop),
                       uncommitted=self.git.uncommitted_paths())

    def load(self):
        return self.c.post("/ttl-load", data={"fingerprint": self.plan().fingerprint})


@pytest.fixture
def env(tmp_path):
    e = Env(tmp_path)
    with TestClient(e.app) as c:
        e.c = c
        yield e


NEW = OLD + _pigment("IndianYellowKP", "IndianYellowKP.jpg")


def test_the_pigment_and_its_photo_go_in_together(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    page = env.c.get("/ttl-load").text
    assert "Load 1 file(s) and 1 photo(s)" in page
    assert "data:image/jpeg;base64," in page and "vocab/palette.ttl: IndianYellowKP" in page
    r = env.load()
    assert r.status_code == 200, r.text
    # Two files, each named once (Rick saw three: the photo was listed twice).
    assert "Loaded 2 file(s)" in r.text
    assert r.text.count(f"{IMG}/IndianYellowKP.jpg") == 1
    assert (env.qa / IMG / "IndianYellowKP.jpg").read_bytes() == YELLOW
    # The sidecar is what makes it visible to promotion at all (law 12).
    assert (env.qa / IMG / "IndianYellowKP.jpg.ptr").is_file()
    assert (env.drop / "IndianYellowKP.jpg").read_bytes() == YELLOW, "the folder keeps its own"
    out = env.driver.preview(workflow="ttl_load")
    assert out["status"] == "previewed", out
    assert out["manifest"] == {"adds": 1, "modifies": 1, "deletes": 0}


def test_distributing_publishes_the_photo(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    assert env.load().status_code == 200
    out = env.driver.approve(env.driver.preview(workflow="ttl_load")["token"])
    assert (env.sot / IMG / "IndianYellowKP.jpg").read_bytes() == YELLOW, out


def _refused(env, says):
    page = env.c.get("/ttl-load").text
    assert says in page and "Nothing will be loaded" in page
    assert env.load().status_code == 409
    assert (env.qa / VOCAB / "palette.ttl").read_text() == OLD
    assert not env.git.uncommitted_paths()


def test_without_its_photo_the_turtle_is_refused(env):
    env.palette(NEW)
    _refused(env, "not in the collection and not in the drop folder")


@pytest.mark.parametrize("waiting", ["indianyellowkp.jpg", "Indian Yellow KP.jpg",
                                     "IndianYellowKP.png"])
def test_a_near_miss_is_named_not_guessed_at(env, waiting):
    env.palette(NEW)
    env.photo(waiting)
    _refused(env, f"it has {waiting}")


def test_the_same_picture_under_another_name_is_refused(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg", RED)
    _refused(env, "the same picture as VermilionDD.jpg")


def test_one_picture_twice_in_a_load_is_refused(env):
    env.palette(NEW + _pigment("Ochre", "OchreKP.jpg"))
    env.photo("IndianYellowKP.jpg")
    env.photo("OchreKP.jpg")
    _refused(env, "the same picture as IndianYellowKP.jpg")


def test_a_pigment_still_citing_the_one_it_was_copied_from_is_refused(env):
    env.palette(OLD + _pigment("IndianYellowKP", "VermilionDD.jpg"))
    env.photo("IndianYellowKP.jpg")
    _refused(env, "the picture of Vermilion")


def test_a_name_differing_only_in_capitals_is_refused(env):
    env.palette(OLD + _pigment("Other", "vermilionDD.jpg"))
    env.photo("vermilionDD.jpg")
    _refused(env, "each needs its own")
    env.palette(PFX + _pigment("Other", "vermilionDD.jpg"))
    _refused(env, "the same name but for capitals")


def test_a_name_taken_by_a_different_picture_is_refused(env):
    env.palette(PFX + _pigment("Other", "VermilionDD.jpg"))
    env.photo("VermilionDD.jpg", BLUE)
    _refused(env, "already has a different picture of that name")


@pytest.mark.parametrize("name,data,says", [
    ("IndianYellowKP.jpg", b"", "the file is empty"),
    ("IndianYellowKP.jpg", b"not a picture", "not a picture that can be read"),
])
def test_a_file_that_is_no_picture_is_refused(env, name, data, says):
    env.palette(NEW)
    env.photo(name, data)
    _refused(env, says)


@pytest.mark.parametrize("name", ["../../etc/x.jpg", "sub/x.jpg", "Two%20Words.jpg", "X.JPG"])
def test_an_unusable_name_is_refused_before_it_is_a_path(env, name):
    env.palette(OLD + _pigment("Bad", name))
    _refused(env, "not a usable file name")


def test_a_photo_nothing_cites_is_mentioned_and_left(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    env.photo("Holiday.jpg", BLUE)
    page = env.c.get("/ttl-load").text
    assert "cited by no file here, so not loaded: Holiday.jpg" in page
    assert env.load().status_code == 200
    assert not (env.qa / IMG / "Holiday.jpg").exists()


def test_a_retaken_swatch_is_noted_not_swapped(env):
    env.palette(OLD + "the:X rdfs:label \"x\" .\n")
    env.photo("VermilionDD.jpg", BLUE)
    assert "does not replace them" in env.c.get("/ttl-load").text
    assert env.load().status_code == 200
    assert (env.qa / IMG / "VermilionDD.jpg").read_bytes() == RED


def test_a_photo_already_missing_does_not_block_but_is_mended(env):
    FileOps(Sandbox.open(env.qa)).write_text(f"{VOCAB}/palette.ttl", NEW)
    env.git.commit("a swatch published without its photo")
    env.palette(NEW)
    p = env.plan()
    assert p.ok and "already missing" in " ".join(p.notes)
    env.photo("IndianYellowKP.jpg")
    assert env.load().status_code == 200
    assert (env.qa / IMG / "IndianYellowKP.jpg").read_bytes() == YELLOW


def test_a_photo_changed_after_it_was_shown_is_refused(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    fp = env.plan().fingerprint
    env.photo("IndianYellowKP.jpg", BLUE)
    assert env.c.post("/ttl-load", data={"fingerprint": fp}).status_code == 409
    assert not (env.qa / IMG / "IndianYellowKP.jpg").exists()


def test_a_failed_write_takes_the_photo_back_out(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    real = FileOps(Sandbox.open(env.qa))

    class Failing:
        def __getattr__(self, n):
            return getattr(real, n)

        def write_bytes(self, rel, data, **kw):
            if rel.endswith(".ttl"):
                raise OSError("disk full")
            return real.write_bytes(rel, data, **kw)

    with pytest.raises(tl.LoadError, match="put back"):
        tl.apply(env.plan(), Failing())
    assert not (env.qa / IMG / "IndianYellowKP.jpg").exists()
    assert not (env.qa / IMG / "IndianYellowKP.jpg.ptr").exists()
    assert (env.stage / "vocab" / "palette.ttl").exists(), "nothing archived"


def test_discarding_the_review_takes_out_both(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    assert env.load().status_code == 200
    assert env.c.post("/episode/abandon").status_code in (200, 303)
    assert (env.qa / VOCAB / "palette.ttl").read_text() == OLD
    assert not (env.qa / IMG / "IndianYellowKP.jpg").exists()


# -- the photo belongs to the draft that cites it (Rick, 2026-12-15) ----------

def _load_pigment(env):
    env.palette(NEW)
    env.photo("IndianYellowKP.jpg")
    assert env.load().status_code == 200


def test_drafts_shows_the_photo_with_its_palette(env):
    _load_pigment(env)
    page = env.c.get("/drafts").text
    assert "with IndianYellowKP.jpg" in page
    assert "Not attributable to a record" not in page


@pytest.mark.parametrize("previewed", [False, True])
def test_discarding_the_palette_draft_takes_its_photo(env, previewed):
    _load_pigment(env)
    if previewed:                 # a preview stages the tree, which changes git's view
        env.driver.preview(workflow="ttl_load")
    r = env.c.post("/drafts/discard", data={"guid": "palette"})
    assert r.status_code in (200, 303), r.text
    assert (env.qa / VOCAB / "palette.ttl").read_text() == OLD
    assert not (env.qa / IMG / "IndianYellowKP.jpg").exists()
    assert not env.git.uncommitted_paths(), "nothing left to ride along"
    assert (env.qa / IMG / "VermilionDD.jpg").read_bytes() == RED


def test_a_photo_two_drafts_cite_belongs_to_neither(env):
    _load_pigment(env)
    FileOps(Sandbox.open(env.qa)).write_text(
        f"{VOCAB}/second.ttl", PFX + _pigment("Other", "IndianYellowKP.jpg"))
    env.c.post("/drafts/discard", data={"guid": "second"})
    assert (env.qa / IMG / "IndianYellowKP.jpg").exists()
