"""Delete records: what may go, and what would be left pointing at nothing.

The promotion channel always carried deletions (law 4); what was missing was a
way to ask for one. Rick, 2026-11-29: retiring `work:CC-4-0` left its record
file and a dataset description nothing used, and there was no way to remove
either but by hand.

**A record is deleted only when nothing else mentions it.** The gates check the
references they know about (`referents.py`), and `schema:license` was not one of
them, so a record can be cited by a property no gate watches. So this does not
ask the gates: it reads every record file in the sandbox and refuses while any
statement outside the files being deleted has one of their subjects as its
object (cites it) or as its subject (says something about it, as a tags file
does). Several files can go together, so a record and the only file that cites
it are deleted in one step.

Only files in the data folder are offered: one record each, or a few named
subjects, as `licenseWorks.ttl` and `license.ttl` are. Whole vocabulary and
model files are left out: deleting a thesaurus file is a different risk, and
nothing has needed it yet.

This module only READS the sandbox. The deletion itself is the `fs.trash`
registry tool (law 10), so the file goes to `.qa/trash`, the review shows it as
deleted, and Discard puts it back.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDFS, SKOS

__all__ = ["Candidate", "Check", "find", "check"]

#: Every folder whose files can mention a record.
_CITING_KINDS = ("work_ttl", "entity_ttl", "provenance_ttl", "tags_ttl",
                 "vocab_ttl", "model_ttl")


@dataclass
class Candidate:
    path: str
    label: str
    subjects: list

    def to_dict(self) -> dict:
        return {"path": self.path, "label": self.label, "subjects": self.subjects}


@dataclass
class Check:
    paths: list
    subjects: list = field(default_factory=list)
    mentions: list = field(default_factory=list)   # (file, how, subject, triple)
    names: list = field(default_factory=list)      # files the records name
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return bool(self.paths) and not self.errors and not self.mentions

    def to_dict(self) -> dict:
        return {"paths": self.paths, "subjects": self.subjects, "ok": self.ok,
                "mentions": self.mentions, "names": self.names,
                "errors": self.errors}


def _named(g: Graph) -> list:
    return sorted({str(s) for s in g.subjects() if not isinstance(s, BNode)})


def _label(g: Graph, subjects: list, fallback: str) -> str:
    for s in subjects:
        for p in (RDFS.label, SKOS.prefLabel):
            v = g.value(URIRef(s), p)
            if isinstance(v, Literal):
                return str(v)
    return fallback


def find(sandbox_root, layout, query: str, *, limit: int = 50) -> list:
    """Data-folder files whose name, label or subject contains ``query``."""
    q = query.strip().lower()
    if not q:
        return []
    root = Path(sandbox_root)
    folder = root / layout.dir("work_ttl")
    out = []
    for f in sorted(folder.glob("*.ttl")):
        text = f.read_text(encoding="utf-8", errors="replace")
        if q not in f.name.lower() and q not in text.lower():
            continue
        try:
            g = Graph().parse(data=text, format="turtle")
        except Exception:
            continue
        subjects = _named(g)
        label = _label(g, subjects, f.name)
        hay = " ".join([f.name, label, *subjects]).lower()
        if q in hay:
            out.append(Candidate(str(f.relative_to(root)), label, subjects))
        if len(out) >= limit:
            break
    return sorted(out, key=lambda c: c.label.lower())


def check(sandbox_root, layout, paths, *, uncommitted=(), file_bases=()) -> Check:
    """Can ``paths`` be deleted together? Reads, never writes."""
    root = Path(sandbox_root)
    data_dir = layout.dir("work_ttl").rstrip("/") + "/"
    chosen = sorted(set(paths))
    out = Check(chosen)
    dirty = set(uncommitted)
    subjects: set[str] = set()
    for rel in chosen:
        f = root / rel
        if not rel.startswith(data_dir) or "/" in rel[len(data_dir):] \
                or not rel.endswith(".ttl") or ".." in rel:
            out.errors.append(f"{rel}: only a record file in {data_dir} can be deleted here")
            continue
        if not f.is_file() or f.is_symlink():
            out.errors.append(f"{rel}: not in the sandbox")
            continue
        if rel in dirty:
            out.errors.append(f"{rel}: has a draft; discard or distribute it first "
                              "(Discard draft removes a record that was never distributed)")
            continue
        try:
            g = Graph().parse(f, format="turtle")
        except Exception as e:
            out.errors.append(f"{rel}: does not parse ({e})")
            continue
        named = _named(g)
        subjects.update(named)
        for o in g.objects():
            if isinstance(o, URIRef) and any(str(o).startswith(b) for b in file_bases if b):
                out.names.append(str(o))
    out.subjects = sorted(subjects)
    out.names = sorted(set(out.names))
    if out.errors or not subjects:
        return out

    # Who else mentions them. A cheap substring screen first (the local part of
    # each IRI), and only the files that pass it are parsed.
    locals_ = {s.rstrip("/").rsplit("/", 1)[-1].rsplit("#", 1)[-1] for s in subjects}
    targets = {URIRef(s) for s in subjects}
    seen_dirs = set()
    for kind in _CITING_KINDS:
        d = layout.dir(kind).rstrip("/")
        if d in seen_dirs:
            continue
        seen_dirs.add(d)
        for f in sorted((root / d).rglob("*.ttl")):
            rel = str(f.relative_to(root))
            if rel in chosen or "/.qa/" in f"/{rel}":
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
            if not any(loc and loc in text for loc in locals_):
                continue
            try:
                g = Graph().parse(data=text, format="turtle")
            except Exception:
                continue
            for s, p, o in g:
                how = ("cites" if o in targets else
                       "describes" if s in targets else None)
                if how:
                    who = str(o if how == "cites" else s)
                    out.mentions.append({"file": rel, "how": how, "subject": who,
                                         "triple": f"{s.n3(g.namespace_manager)} "
                                                   f"{p.n3(g.namespace_manager)} "
                                                   f"{o.n3(g.namespace_manager)}"})
    return out
