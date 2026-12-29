"""Several images and videos on one work (Rick, 2026-12-28: "Build multiple
images and videos as 1.1.0").

`schema:image` and `schema:video` are multi-valued in RDF. The dashboard took
one of each: the entry form offered one file, and Edit Record showed only a
record's first video, so editing a record with two would have rebuilt one.
"""

from __future__ import annotations

import pytest
from rdflib import BNode, Graph, Literal, Namespace, URIRef

from conftest import TEST_DOMAIN
from cwva_dashboard.sandbox.fileops import FileOps
from cwva_dashboard.sandbox.paths import Sandbox
from cwva_dashboard.tools.base import ToolError, validate_args
from cwva_dashboard.tools.edit_tools import read_instance, write_instance
from cwva_dashboard.tools.record_tools import build_record_tools

SCHEMA = Namespace("https://schema.org/")
KINDS = {
    "https://schema.org/video": {"kind": "video", "subtree": "images"},
    "https://schema.org/image": {"kind": "image", "subtree": "images"},
}
IMG = f"{TEST_DOMAIN}/images/"
SUBJ = URIRef(f"{TEST_DOMAIN}/work/g1")
VIDEO = "https://schema.org/video"


def _tool():
    return next(t for t in build_record_tools(TEST_DOMAIN) if t.name == "record.new_digital")


BASE = dict(units="inch", guid="g1", type="BlenderComposition", label="Orbit",
            description="d", note="n", has_artist_profile="work:p1",
            recorded_date="2026-09-16", completed_date="2026-09-16",
            height=4, width=3, depth=2)


@pytest.fixture
def ops(tmp_path):
    return FileOps(Sandbox.open(tmp_path / "stage", create=True))


def _graph(ops, path):
    return Graph().parse(data=ops.read_text(path), format="turtle")


def _images(g):
    """file name -> the image object, plain IRI or ImageObject node."""
    out = {}
    for o in g.objects(SUBJ, SCHEMA.image):
        url = g.value(o, SCHEMA.contentUrl) if isinstance(o, BNode) else o
        out[str(url).rsplit("/", 1)[-1]] = o
    return out


def _videos(g):
    return {str(g.value(n, SCHEMA.contentUrl)).rsplit("/", 1)[-1]: n
            for n in g.objects(SUBJ, SCHEMA.video)}


def test_a_work_takes_several_images_and_one_node_per_video(ops):
    res = _tool().handler(ops, **BASE, image=["a.jpg", "b.jpg"],
                          video=["One.mp4", "Two.mp4"],
                          video_durations=["PT10S", ""], video_upload_date="2026-12-01")
    g = _graph(ops, res["path"])
    imgs = _images(g)
    assert set(imgs) == {"a.jpg", "b.jpg"}
    # A work's image is an ImageObject, dated like a video (Rick, 2026-12-28)
    for node in imgs.values():
        assert (node, None, SCHEMA.ImageObject) in g or \
            (node, URIRef("http://www.w3.org/1999/02/22-rdf-syntax-ns#type"), SCHEMA.ImageObject) in g
        assert g.value(node, SCHEMA.uploadDate) is not None
    assert str(g.value(imgs["a.jpg"], SCHEMA.contentUrl)) == IMG + "a.jpg"
    v = _videos(g)
    assert set(v) == {"One.mp4", "Two.mp4"} and all(isinstance(n, BNode) for n in v.values())
    # each node states its own file's duration; an unreadable one states none
    assert str(g.value(v["One.mp4"], SCHEMA.duration)) == "PT10S"
    assert g.value(v["Two.mp4"], SCHEMA.duration) is None
    assert {str(g.value(n, SCHEMA.uploadDate)) for n in v.values()} == {"2026-12-01"}


def test_a_typed_description_cannot_describe_several_videos(ops):
    with pytest.raises(ToolError) as e:
        _tool().handler(ops, **BASE, image="a.jpg", video=["One.mp4", "Two.mp4"],
                        video_description="a turntable")
    assert e.value.code == "several_videos"


def test_one_name_is_still_accepted_where_several_may_be_given():
    """Recorded sessions and older callers send one file name as text."""
    schema = _tool().input_schema
    args = validate_args(schema, {**{k: v for k, v in BASE.items()},
                                  "image": "a.jpg", "video": "One.mp4"})
    assert args["image"] == ["a.jpg"] and args["video"] == ["One.mp4"]


@pytest.fixture
def two_videos(ops):
    res = _tool().handler(ops, **BASE, image="a.jpg", video=["One.mp4", "Two.mp4"],
                          video_upload_date="2026-12-01")
    path = res["path"]
    g = _graph(ops, path)
    v = _videos(g)
    g.set((v["One.mp4"], SCHEMA.description, Literal("first")))
    ops.write_text(path, g.serialize(format="turtle"))
    return ops, path


def _field(ops, path, pred):
    return next(f for f in read_instance(ops, path, KINDS)["fields"] if f["predicate"] == pred)


def _values(ops, path):
    inst = read_instance(ops, path, KINDS)
    out = {}
    for f in inst["fields"]:
        if f["mode"] != "editable":
            continue
        out[f["predicate"]] = f["value"]
        for it in f.get("items") or []:
            out[it["name"]] = it["value"]
        for part in f.get("parts") or []:
            out[part["name"]] = part["value"]
    return out


def test_edit_record_shows_EVERY_video_each_with_its_own_description(two_videos):
    ops, path = two_videos
    f = _field(ops, path, VIDEO)
    files = [it for it in f["items"] if not it.get("add")]
    assert [it["value"] for it in files] == ["One.mp4", "Two.mp4"]
    assert files[0]["parts"][0]["value"] == "first"
    assert [it for it in f["items"] if it.get("add")], "a slot to add a video"


def test_a_save_that_changes_nothing_keeps_both_videos_exactly(two_videos):
    ops, path = two_videos
    before = _graph(ops, path)
    write_instance(ops, path, _values(ops, path), KINDS, image_base=IMG)
    after = _graph(ops, path)
    assert set(_videos(after)) == {"One.mp4", "Two.mp4"}
    for name, node in _videos(after).items():
        old = _videos(before)[name]
        assert set(after.predicate_objects(node)) == set(before.predicate_objects(old))


def test_remove_one_describe_another_and_add_a_third(two_videos):
    ops, path = two_videos
    f = _field(ops, path, VIDEO)
    one, two, add = f["items"]
    values = _values(ops, path)
    values[one["name"]] = ""                         # remove One.mp4
    values[two["parts"][0]["name"]] = "the second"   # describe Two.mp4
    values[add["name"]] = "Three.mp4"                # add a video
    write_instance(ops, path, values, KINDS, image_base=IMG,
                   derived={VIDEO: {"durations": {"Three.mp4": "PT5S"}}})
    g = _graph(ops, path)   # ONE parse: blank nodes differ between parses
    v = _videos(g)
    assert set(v) == {"Two.mp4", "Three.mp4"}
    assert str(g.value(v["Two.mp4"], SCHEMA.description)) == "the second"
    assert str(g.value(v["Two.mp4"], SCHEMA.uploadDate)) == "2026-12-01"  # kept
    assert str(g.value(v["Three.mp4"], SCHEMA.duration)) == "PT5S"


def test_a_second_image_is_added_through_the_add_slot(two_videos):
    ops, path = two_videos
    f = _field(ops, path, "https://schema.org/image")
    add = next(it for it in f["items"] if it.get("add"))
    values = _values(ops, path)
    values[add["name"]] = "b.jpg"
    write_instance(ops, path, values, KINDS, image_base=IMG)
    assert set(_images(_graph(ops, path))) == {"a.jpg", "b.jpg"}


def test_an_existing_works_plain_image_is_kept_and_a_new_one_is_a_node(ops):
    """No conversion (Rick, 2026-12-28): an IRI image stays an IRI through an
    edit, and only a file added in Edit Record becomes an ImageObject."""
    ops.write_text("ttl/data/g1.ttl", f"""
        @prefix schema: <https://schema.org/> . @prefix vad: <http://visualartsdna.org/model/> .
        @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
        <{SUBJ}> a vad:Watercolor ; rdfs:label "Old" ; schema:image <{IMG}old.jpg> .
        """, make_parents=True)
    f = _field(ops, "ttl/data/g1.ttl", "https://schema.org/image")
    assert [it["value"] for it in f["items"]] == ["old.jpg", ""]
    values = _values(ops, "ttl/data/g1.ttl")
    values[f["items"][1]["name"]] = "new.jpg"
    write_instance(ops, "ttl/data/g1.ttl", values, KINDS, image_base=IMG)
    g = _graph(ops, "ttl/data/g1.ttl")
    imgs = _images(g)
    assert imgs["old.jpg"] == URIRef(IMG + "old.jpg")          # unchanged shape
    assert isinstance(imgs["new.jpg"], BNode)                   # the new one
    assert g.value(imgs["new.jpg"], SCHEMA.uploadDate) is not None


def test_the_edit_form_draws_each_video_its_description_remove_and_add(two_videos):
    from cwva_dashboard.ux.forms import _edit_widget
    ops, path = two_videos
    html = _edit_widget(_field(ops, path, VIDEO))
    assert html.count("<select") == 3                  # two videos + add
    assert html.count("<textarea") == 3                # a description each
    assert html.count("&mdash; remove &mdash;") == 2   # only on a filled slot
    assert "Add a video:" in html
    assert ">first</textarea>" in html
