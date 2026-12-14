"""Supersede an entity: the old record stays, marked, and points at the new one.

Rick, 2026-12-13: a criticism was revised after its entity had been through
DTS. Re-running DTS on the old entity drags its baggage along (concepts whose
groundings cite it through `the:srcEntity`, the run's evidence), and deleting it
is refused for the same reason and would break an IRI that is already
published. "This is just an update, it's not wrong." So the revised document
gets a NEW entity with a fresh DTS run, and the old one is superseded:

    work:<old>  owl:deprecated true ;
                dct:isReplacedBy work:<new> ;
                skos:historyNote "Superseded on <date> by <new label>. …" .
    work:<new>  dct:replaces work:<old> .

**Nothing is hidden and nothing is deleted.** The graph stays whole: every
concept grounding still resolves, and cwva-py puts a notice at the top of the
old record's page with a link to the replacement (cwva-py's side, agreed on the
collaboration ledger, L-0108..L-0111). The dashboard's own queues and the
workflow board skip a deprecated entity, so it is not reported as work to do.

**Entities only** (Rick, 2026-12-13). A revised work is an edit, and nobody has
needed a superseded work yet. The refusal is here, in the tool, so the agent is
bound by it as well as the form.
"""

from __future__ import annotations

from datetime import date

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.namespace import DCTERMS, OWL, RDFS, SKOS, XSD

from .base import Tool, ToolError
from .edit_tools import ENTITIES, group_of, is_deprecated
from .record_tools import bind_standard, work_namespace

__all__ = ["build_supersede_tools", "is_deprecated"]


def _load(fileops, path: str) -> Graph:
    g = Graph()
    try:
        g.parse(data=fileops.read_text(path), format="turtle")
    except FileNotFoundError:
        raise ToolError("not_found", f"no record at {path}")
    return g


def _one_subject(g: Graph, path: str) -> URIRef:
    named = {s for s in g.subjects() if not isinstance(s, BNode)}
    if len(named) != 1:
        raise ToolError("not_one_record",
                        f"{path} holds {len(named)} named subjects, not one record")
    return next(iter(named))


def _supersede(fileops, path=None, replaced_by=None, note="", *, data_dir: str,
               work_ns: Namespace) -> dict:
    if not (path and replaced_by):
        raise ToolError("missing_required", "path and replaced_by are required")

    if not str(path).startswith(data_dir.rstrip("/") + "/"):
        raise ToolError("bad_path", f"{path} is not in the data folder {data_dir}")
    old_g = _load(fileops, path)
    old = _one_subject(old_g, path)
    if group_of(old_g, old) != ENTITIES:
        raise ToolError("not_an_entity",
                        f"{old} is not an entity; only entities are superseded "
                        "(a revised work is an edit)")
    if is_deprecated(old_g, old):
        raise ToolError("already_superseded", f"{old} is already deprecated")

    # The replacement, by IRI or `work:` CURIE, and ALWAYS a record in this
    # collection's own data folder: the link a reader follows must land on
    # something this collection publishes.
    ref = str(replaced_by).strip()
    if ref.startswith("work:"):
        ref = str(work_ns) + ref[len("work:"):]
    if not ref.startswith(str(work_ns)):
        raise ToolError("bad_replacement",
                        f"{replaced_by} is not a record of this collection ({work_ns})")
    guid = ref[len(str(work_ns)):]
    if not guid or "/" in guid or guid.startswith("."):
        raise ToolError("bad_replacement", f"{replaced_by} names no record")
    new = URIRef(ref)
    if new == old:
        raise ToolError("bad_replacement", "a record cannot replace itself")
    new_path = f"{data_dir.rstrip('/')}/{guid}.ttl"
    new_g = _load(fileops, new_path)
    if _one_subject(new_g, new_path) != new:
        raise ToolError("bad_replacement", f"{new_path} is not the record {new}")
    if group_of(new_g, new) != ENTITIES:
        raise ToolError("bad_replacement", f"{new} is not an entity")
    if is_deprecated(new_g, new):
        # A chain is legal RDF and a dead end for a reader: point at the
        # current record instead.
        raise ToolError("bad_replacement",
                        f"{new} is itself deprecated; name the record that replaced it")

    new_label = str(new_g.value(new, RDFS.label) or guid)
    history = f"Superseded on {date.today().isoformat()} by “{new_label}”."
    extra = " ".join(str(note or "").split())
    if extra:
        history = f"{history} {extra}"

    old_g.add((old, OWL.deprecated, Literal(True, datatype=XSD.boolean)))
    old_g.add((old, DCTERMS.isReplacedBy, new))
    old_g.add((old, SKOS.historyNote, Literal(history)))
    new_g.add((new, DCTERMS.replaces, old))

    written = []
    for p, g in ((path, old_g), (new_path, new_g)):
        bind_standard(g, work_ns)
        g.bind("owl", OWL, override=True)
        g.bind("dct", DCTERMS, override=True)
        written.append(fileops.write_text(p, g.serialize(format="turtle")).path)
    return {"superseded": str(old), "replaced_by": str(new), "history_note": history,
            "written": written}


def build_supersede_tools(domain: str, layout=None) -> list:
    data_dir = layout.dir("work_ttl") if layout is not None else "content/ttl/data"
    work_ns = work_namespace(domain)

    def handler(fileops, path=None, replaced_by=None, note=""):
        return _supersede(fileops, path=path, replaced_by=replaced_by, note=note,
                          data_dir=data_dir, work_ns=work_ns)

    return [
        Tool(
            name="record.supersede",
            description=("Mark an entity as superseded by another entity: the old "
                         "record gets owl:deprecated, dct:isReplacedBy and a history "
                         "note, the new one dct:replaces. Nothing is deleted. "
                         "Entities only."),
            input_schema={
                "type": "object",
                "properties": {
                    "path": {"type": "string",
                             "description": f"The OLD entity's TTL, under {data_dir}."},
                    "replaced_by": {"type": "string",
                                    "description": "The new entity: IRI or work: CURIE."},
                    "note": {"type": "string",
                             "description": "Why, appended to the history note."},
                },
                "required": ["path", "replaced_by"],
                "additionalProperties": False,
            },
            handler=handler,
        ),
    ]
