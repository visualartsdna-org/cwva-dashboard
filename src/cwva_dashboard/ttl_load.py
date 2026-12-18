"""Load Turtle files from a staging folder into the sandbox, as drafts.

A second door through the drop folder (law 12), for records written outside the
forms: `<root>/{data,tags,model,vocab}/*.ttl` land in the sandbox folders the
placement map names, and wait at the review stop like any other change. Rick's
proposal, 2026-11-29, with three amendments agreed:

- **Copied, then archived; never moved.** A loaded file is a NEW draft, and both
  discards delete a created record outright (`promotion/episode.py`), which is
  right for a form's record and would lose the only copy of this one. So the
  files are copied in, and only once every one is written are the originals
  moved to `<root>/loaded/<time>/`, still in the user's own folder.
- **All or nothing.** Every file is read and checked before any is written,
  so a load either happens whole or not at all.
- **The photos the files cite come with them** (Rick, 2026-12-15), from the drop
  folder and matched by name: `ttl_photos.py`.
- **A file may replace a record, but not one with a draft.** Replacing a
  distributed record is half the point, and the review shows the change. A
  record with uncommitted edits would have them silently merged with the file.

Like `inbox.py`, this is TRUSTED-ORCHESTRATOR machinery, never a registry tool:
the confined worker cannot read outside the sandbox at all. It writes through
`FileOps`, and it treats the folder as hostile (law 3): bare names only,
symlinks refused, `.ttl` only, every file parsed before anything is believed.

Configured by `ttl_load.path`; absent, there is no card and no route.
"""

from __future__ import annotations

import hashlib
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from rdflib import BNode, Graph, URIRef
from rdflib.namespace import RDF, RDFS, SKOS

from . import label_rule, ttl_photos
from .inbox import normalize_filename

__all__ = ["FOLDERS", "LoadPlan", "LoadError", "plan", "apply"]

#: staging subfolder -> placement-map kind. Provenance is deliberately absent:
#: its records carry identifiers the provenance gate keeps unique, and they
#: belong to a form that does not exist yet.
FOLDERS: dict[str, str] = {
    "data": "work_ttl",
    "tags": "tags_ttl",
    "model": "model_ttl",
    "vocab": "vocab_ttl",
}
ARCHIVE = "loaded"

#: A base no real IRI starts with (`.invalid` is reserved). A relative IRI,
#: even `<../x>`, resolves to this host, which is
#: how one is found: rdflib accepts `<bj.net>` and a record carrying it parses
#: one way for the gates and fails another way for the preview (2026-09-17).
_PROBE = "http://relative.cwva-ttl-load.invalid/"


class LoadError(Exception):
    pass


@dataclass
class Item:
    folder: str          # data | tags | model | vocab
    name: str
    dest: str            # sandbox-relative
    action: str = ""     # new | replace | unchanged
    errors: list = field(default_factory=list)
    subject: str = ""
    triples: int = 0
    data: bytes = b""

    def to_dict(self) -> dict:
        return {"folder": self.folder, "name": self.name, "dest": self.dest,
                "action": self.action, "errors": list(self.errors),
                "subject": self.subject, "triples": self.triples}


@dataclass
class LoadPlan:
    root: str
    items: list
    problems: list            # about the folder itself, not one file
    photos: list = field(default_factory=list)   # ttl_photos.Photo, to come with them
    notes: list = field(default_factory=list)    # said, not refused

    @property
    def ok(self) -> bool:
        return not self.problems and not any(
            i.errors for i in [*self.items, *self.photos])

    @property
    def fingerprint(self) -> str:
        """What was shown, so the load refuses if the folder changed since."""
        h = hashlib.sha256()
        for i in self.items:
            h.update(f"{i.folder}/{i.name}\0{i.action}\0".encode())
            h.update(hashlib.sha256(i.data).digest())
        for p in self.photos:
            h.update(f"{p.dest}\0".encode())
            h.update(hashlib.sha256(p.data).digest())
        return h.hexdigest()[:16]

    def to_dict(self) -> dict:
        return {"root": self.root, "ok": self.ok, "fingerprint": self.fingerprint,
                "problems": list(self.problems),
                "items": [i.to_dict() for i in self.items],
                "photos": [p.to_dict() for p in self.photos],
                "notes": list(self.notes)}


def plan(root, *, sandbox_root, layout, work_ns: str, uncommitted=(),
         max_bytes: int = 50 * 1024 * 1024, image_base: str = "",
         inbox=None) -> LoadPlan:
    """Read and check everything under ``root``; write nothing anywhere.

    ``image_base`` arms the photo check (`ttl_photos.py`), and ``inbox`` is the
    drop folder it takes photos from.
    """
    base = Path(root).expanduser()
    sandbox = Path(sandbox_root)
    dirty = set(uncommitted)
    items: list[Item] = []
    problems: list[str] = []
    if base.is_symlink() or not base.is_dir():
        return LoadPlan(str(base), [], [f"{base} is not a folder"])

    for entry in sorted(base.iterdir()):
        if entry.name.startswith(".") or entry.name == ARCHIVE:
            continue
        if entry.name not in FOLDERS:
            problems.append(f"{entry.name}: not one of {', '.join(FOLDERS)}; "
                            "move it out of the folder")
    for folder, kind in FOLDERS.items():
        sub = base / folder
        if not sub.exists():
            continue
        if sub.is_symlink() or not sub.is_dir():
            problems.append(f"{folder}: not a folder")
            continue
        dest_dir = layout.dir(kind).rstrip("/")
        for entry in sorted(sub.iterdir(), key=lambda p: p.name.lower()):
            if entry.name.startswith("."):
                continue
            item = Item(folder, entry.name, f"{dest_dir}/{entry.name}")
            items.append(item)
            _check(item, entry, sandbox, folder, work_ns, dirty, max_bytes)

    seen: dict[str, Item] = {}
    for i in items:
        key = i.dest.lower()  # one file on Windows, which CE targets
        if key in seen:
            i.errors.append(f"same name as {seen[key].folder}/{seen[key].name}")
        seen[key] = i
    photos, notes = [], []
    if image_base:
        photos, notes = ttl_photos.match(
            items, sandbox=sandbox, image_dir=layout.dir("image"),
            image_base=image_base, inbox=inbox, dirty=dirty, max_bytes=max_bytes)
    return LoadPlan(str(base), items, problems, photos, notes)


def _check(item: Item, path: Path, sandbox: Path, folder: str, work_ns: str,
           dirty: set, max_bytes: int) -> None:
    if path.is_symlink() or not path.is_file():
        item.errors.append("not a plain file")
        return
    if path.suffix != ".ttl":
        item.errors.append("only .ttl files are loaded")
        return
    if normalize_filename(path.name) != path.name:
        item.errors.append(f"rename it {normalize_filename(path.name)}: a name "
                           "becomes part of an address, so no spaces or symbols")
        return
    if path.stat().st_size > max_bytes:
        item.errors.append(f"larger than {max_bytes // (1024 * 1024)} MB")
        return
    item.data = path.read_bytes()
    try:
        text = item.data.decode("utf-8")
    except UnicodeDecodeError as e:
        item.errors.append(f"not UTF-8: {e}")
        return
    g = Graph()
    try:
        g.parse(data=text, format="turtle", publicID=_PROBE)
    except Exception as e:  # rdflib raises several kinds; all are a syntax error here
        item.errors.append(f"Turtle syntax: {e}")
        return
    item.triples = len(g)
    relative = sorted({str(t) for t in _terms(g)
                       if isinstance(t, URIRef) and str(t).startswith(_PROBE)})
    if relative:
        item.errors.append("relative IRI " + ", ".join(
            f"<{r[len(_PROBE):]}>" for r in relative[:3])
            + ": write the whole address, with http:// or https://")
    # The shared label rule (label_rule.py), on the labels cwva-py's shapes check:
    # a record's own label in data/, a concept's in vocab/ (RS-11). Loading is
    # the one route that writes text nobody typed into a form, so it applies
    # here too.
    if folder in ("data", "vocab"):
        subjects = ([s for s in g.subjects() if not isinstance(s, BNode)]
                    if folder == "data" else list(g.subjects(RDF.type, SKOS.Concept)))
        bad = sorted({f"{s}: {why}" for s in set(subjects)
                      for o in g.objects(s, RDFS.label)
                      if (why := label_rule.problem(str(o)))})
        if bad:
            item.errors.append("label " + "; ".join(bad[:3])
                               + (f"; and {len(bad) - 3} more" if len(bad) > 3 else ""))
    if folder == "data":
        named = sorted({str(s) for s in g.subjects() if not isinstance(s, BNode)})
        if len(named) != 1:
            item.errors.append(f"{len(named)} named subjects: a data file holds "
                               "exactly one record, which the editors need")
        else:
            item.subject = named[0]
            if not named[0].startswith(work_ns):
                item.errors.append(f"{named[0]} is not under {work_ns}, this "
                                   "collection's domain")
            elif named[0][len(work_ns):] + ".ttl" != path.name:
                item.errors.append(f"name it {named[0][len(work_ns):]}.ttl, after "
                                   "the record it holds")

    target = sandbox / item.dest
    if item.dest in dirty:
        item.errors.append("this record has a draft: distribute or discard it first")
    elif target.is_file():
        item.action = "unchanged" if target.read_bytes() == item.data else "replace"
    else:
        item.action = "new"


def _terms(g: Graph):
    for s, p, o in g:
        yield s
        yield p
        yield o


def apply(load: LoadPlan, fileops, *, now: float | None = None) -> dict:
    """Write every file into the sandbox, then archive the originals.

    Refuses a plan with any error. If a write fails part way, what this load
    wrote is put back, so the sandbox holds all of it or none of it.
    """
    if not load.ok:
        raise LoadError("the load has errors; nothing was written")
    written: list = []           # (Item or Photo, the bytes it replaced or None)
    current = None
    try:
        # Photos first, so no moment exists where a record cites a missing one.
        for p in load.photos:
            current = p
            fileops.write_bytes(p.dest, p.data, make_parents=True)
            written.append((p, None))
        for i in load.items:
            if i.action == "unchanged":
                continue
            current = i
            before = fileops.read_bytes(i.dest) if i.action == "replace" else None
            fileops.write_bytes(i.dest, i.data, make_parents=True)
            written.append((i, before))
    except Exception as e:
        for i, before in reversed(written):
            try:
                if before is None:
                    fileops.trash(i.dest)
                else:
                    fileops.write_bytes(i.dest, before)
            except Exception:
                pass
        raise LoadError(f"writing {current.dest} failed ({e}); this load's other "
                        "files were put back") from e

    stamp = time.strftime("%Y-%m-%dT%H%M%S", time.localtime(now))
    archive = Path(load.root) / ARCHIVE / stamp
    archived, left = [], []
    for i in load.items:
        src = Path(load.root) / i.folder / i.name
        dst = archive / i.folder / i.name
        try:
            dst.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, dst)
            archived.append(f"{i.folder}/{i.name}")
        except OSError:
            left.append(f"{i.folder}/{i.name}")
    return {"written": [i.dest for i, _ in written if isinstance(i, Item)],
            "photos": [p.dest for p in load.photos],
            "unchanged": [i.dest for i in load.items if i.action == "unchanged"],
            "archive": str(archive), "archived": archived, "not_archived": left}
