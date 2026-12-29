"""The photos a Load TTL brings with it: matched to the Turtle by name.

Rick, 2026-12-15: a new pigment is an updated `palette.ttl` plus one photo of
its swatch. The Turtle had a way in and the photo had none, short of inventing
an entity to carry it, which none of the other 64 swatches has. And loading the
Turtle alone PASSED: a thesaurus term's missing image is reported by the asset
gate, never required, so the pigment would have been published with a broken
picture.

So the Turtle says which photo it needs. An image a staged file cites and the
collection lacks is looked for in the DROP FOLDER under exactly that name, and
goes in with the Turtle or not at all. Nothing comes in that nothing cites.

- **A citation this load ADDS must be satisfied**, or the load is refused. One
  the file already made, and which was already missing, is only noted: it is not
  this load's doing, though a photo waiting in the folder does mend it.
- **The name must match exactly.** The cited name is the address it is published
  at, so a near miss is named in the error rather than guessed at.
- **Not a duplicate**: not a name the collection has in another case (one file
  on Windows), not the same picture under another name, and not a picture
  another term in the file already uses, which is what a pigment copied from its
  neighbour looks like when the image line was not changed.

The drop folder keeps its files (law 12): copied from, never moved or renamed.
Read-only here; `ttl_load.apply` does the writing.
"""

from __future__ import annotations

import base64
import hashlib
import io
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps
from rdflib import BNode, Graph, URIRef

from .inbox import InboxError, normalize_filename
from .sandbox.pointers import Pointer, pointer_path_of

__all__ = ["Photo", "match"]

_IMAGE = URIRef("https://schema.org/image")
_CONTENT_URL = URIRef("https://schema.org/contentUrl")
#: Accepted by the drop folder but not readable by Pillow alone, so "is this a
#: picture" cannot be asked of them.
_UNREADABLE = (".hdr", ".heic")


@dataclass
class Photo:
    name: str
    dest: str                    # sandbox-relative
    cited_by: list = field(default_factory=list)   # "vocab/palette.ttl: the term"
    errors: list = field(default_factory=list)
    size: tuple = ()
    thumb: str = ""              # data: URI, for the page
    data: bytes = b""

    def to_dict(self) -> dict:
        return {"name": self.name, "dest": self.dest, "cited_by": list(self.cited_by),
                "errors": list(self.errors), "size": list(self.size),
                "thumb": self.thumb, "bytes": len(self.data)}


def _citations(g: Graph, base: str) -> set:
    """(subject, file name) for every image a file cites under ``base``, as a
    plain IRI or as an ImageObject's contentUrl (1.1.0)."""
    out = set()
    for s, o in g.subject_objects(_IMAGE):
        if isinstance(o, BNode):
            o = g.value(o, _CONTENT_URL)
        if o is not None and str(o).startswith(base):
            out.add((str(s), str(o)[len(base):]))
    return out


def _parse(data: bytes) -> Graph | None:
    try:
        return Graph().parse(data=data, format="turtle")
    except Exception:
        return None


def _short(iri: str) -> str:
    return iri.rstrip("/").rsplit("/", 1)[-1]


def match(items, *, sandbox: Path, image_dir: str, image_base: str, inbox,
          dirty=frozenset(), max_bytes: int) -> tuple[list, list]:
    """``(photos, notes)`` for the staged ``items``. Appends to an item's
    ``errors`` where the fault is in the Turtle rather than in a photo."""
    images = sandbox / image_dir
    held = {}                                   # lowercased name -> real name
    if images.is_dir():
        for p in images.iterdir():
            real = p.name[:-4] if p.name.endswith(".ptr") else p.name
            held[real.lower()] = real
    waiting = {f.name for f in inbox.list("image")} if inbox is not None else set()
    photos: dict[str, Photo] = {}
    notes: list[str] = []
    cited: set[str] = set()

    for item in items:
        if item.errors:
            continue
        g = _parse(item.data)
        if g is None:
            continue
        now = _citations(g, image_base)
        target = sandbox / item.dest
        old = _parse(target.read_bytes()) if target.is_file() else None
        before = _citations(old, image_base) if old is not None else set()
        users: dict[str, list] = {}
        for s, name in now:
            users.setdefault(name.lower(), []).append(s)

        for s, name in sorted(now):
            cited.add(name)
            added = (s, name) not in before
            others = sorted(_short(x) for x in users[name.lower()] if x != s)
            if added and others:
                item.errors.append(f"{_short(s)} cites {name}, the picture of "
                                   f"{', '.join(others)}: each needs its own")
                continue
            if held.get(name.lower()) == name:
                if name in waiting and not _same(inbox, name, images / name):
                    if added:
                        item.errors.append(
                            f"{_short(s)} cites {name}, but the collection already has "
                            "a different picture of that name: give the new one another")
                    else:
                        notes.append(f"{name} in the drop folder differs from the "
                                     "collection's copy, which is kept: Load TTL adds "
                                     "photos and does not replace them")
                continue
            if not added and name not in waiting:
                notes.append(f"{name}, cited by {_short(s)}, was already missing "
                             "from the collection and is not in the drop folder")
                continue
            photo = photos.get(name)
            if photo is None:
                photo = photos[name] = Photo(name, f"{image_dir.strip('/')}/{name}")
                _check(photo, inbox, waiting, held, dirty, max_bytes)
            photo.cited_by.append(f"{item.folder}/{item.name}: {_short(s)}")

    found = [p for _, p in sorted(photos.items())]
    _refuse_copies(found, images)
    spare = sorted(n for n in waiting - cited if normalize_filename(n).lower() not in held)
    if items and spare:
        notes.append("In the drop folder but cited by no file here, so not loaded: "
                     + ", ".join(spare[:10])
                     + (f" and {len(spare) - 10} more" if len(spare) > 10 else ""))
    return found, notes


def _check(photo: Photo, inbox, waiting, held, dirty, max_bytes: int) -> None:
    name = photo.name
    if name.lower() in held:
        photo.errors.append(f"the collection has {held[name.lower()]}, the same name "
                            "but for capitals: cite that one, or choose another name")
        return
    # "/" first: normalizing is for a bare name, and this one becomes a path.
    if not name or "/" in name or "\\" in name or normalize_filename(name) != name:
        photo.errors.append("not a usable file name: letters, digits, - and _ only, "
                            "with a lowercase extension, in the file and in the Turtle")
        return
    if photo.dest in dirty or f"{photo.dest}.ptr" in dirty:
        photo.errors.append("this photo has a draft: distribute or discard it first")
        return
    if name not in waiting:
        near = sorted(n for n in waiting
                      if normalize_filename(n).lower() == name.lower()
                      or Path(n).stem.lower() == Path(name).stem.lower())
        where = f"the drop folder ({inbox.root})" if inbox is not None else "a drop folder"
        photo.errors.append(
            f"not in the collection and not in {where}"
            + (f"; it has {', '.join(near)}: rename the file or correct the Turtle, "
               "so that they match exactly" if near else ""))
        return
    try:
        path = inbox.resolve(name, "image")
        if path.stat().st_size > max_bytes:
            photo.errors.append(f"larger than {max_bytes // (1024 * 1024)} MB")
            return
        photo.data = path.read_bytes()
    except (InboxError, OSError) as e:
        photo.errors.append(str(e))
        return
    if not photo.data:
        photo.errors.append("the file is empty")
        return
    if Path(name).suffix.lower() in _UNREADABLE:
        return
    try:
        with Image.open(io.BytesIO(photo.data)) as im:
            photo.size = im.size
            small = ImageOps.exif_transpose(im).convert("RGB")
            small.thumbnail((160, 160))
            out = io.BytesIO()
            small.save(out, "JPEG", quality=80)
        photo.thumb = ("data:image/jpeg;base64,"
                       + base64.b64encode(out.getvalue()).decode("ascii"))
    except Exception:  # Pillow raises many kinds for a file that is no picture
        photo.errors.append("not a picture that can be read")


def _refuse_copies(photos: list, images: Path) -> None:
    """The same picture twice: in the collection already, or twice in this load."""
    by_sha: dict[str, str] = {}
    if any(p.data for p in photos) and images.is_dir():
        for side in images.glob("*.ptr"):
            try:
                sha = Pointer.from_json(side.read_text(encoding="utf-8")).sha256
            except Exception:
                continue
            by_sha[sha] = side.name[:-4]
    for p in photos:
        if not p.data:
            continue
        sha = hashlib.sha256(p.data).hexdigest()
        if sha in by_sha:
            p.errors.append(f"the same picture as {by_sha[sha]}")
        by_sha.setdefault(sha, p.name)


def _same(inbox, name: str, asset: Path) -> bool:
    """Is the drop folder's file the one the collection holds? By the sidecar
    when there is one, since that is what is tracked."""
    try:
        sha = hashlib.sha256(inbox.resolve(name, "image").read_bytes()).hexdigest()
        side = pointer_path_of(asset)
        if side.is_file():
            return Pointer.from_json(side.read_text(encoding="utf-8")).sha256 == sha
        return hashlib.sha256(asset.read_bytes()).hexdigest() == sha
    except (InboxError, OSError, ValueError, KeyError):
        return True
