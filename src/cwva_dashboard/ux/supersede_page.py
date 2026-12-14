"""Supersede Entity (`tools/supersede_tools.py`): the old entity stays, marked,
pointing at the new one. Two pickers and a note; no JavaScript."""

from __future__ import annotations

from urllib.parse import urlencode

from .forms import _STYLE, _esc


def _options(records, selected: str, exclude_superseded: bool = True) -> str:
    rows = [r for r in records if not (exclude_superseded and r.get("superseded"))]
    # Newest first: the replacement is normally the entity just made.
    rows.sort(key=lambda r: (str(r.get("published") or ""), str(r["label"]).lower()),
              reverse=True)
    return '<option value="">choose…</option>' + "".join(
        f'<option value="{_esc(r["value"])}"'
        + (" selected" if r["value"] == selected else "")
        + f'>{_esc(r["label"])}'
        + (f' &mdash; {_esc(r["published"])}' if r.get("published") else "")
        + (f' &mdash; {_esc(r["document"])}' if r.get("document") else "")
        + "</option>"
        for r in rows)


def _marked_label(label: str, other: str) -> str:
    """The label with every word the OTHER label lacks highlighted: two titles
    one word apart are the case this page exists for (Rick, 2026-12-14)."""
    theirs = {w.lower() for w in other.split()}
    return " ".join(f"<mark>{_esc(w)}</mark>" if w.lower() not in theirs else _esc(w)
                    for w in label.split()) or "<em>no label</em>"


def _side(title: str, role: str, rec: dict, other: dict) -> str:
    rows = [("Document", rec["document"]), ("Published", rec["published"]),
            ("DTS status", rec["status"]), ("Tagged to", ", ".join(rec["tags"])),
            ("Identifier", rec["subject"]), ("File", rec["path"])]
    facts = "".join(
        f'<tr><th>{_esc(k)}</th><td class="{"mono" if k in ("Identifier", "File", "Document") else ""}">'
        f'{_esc(v) if v else "&mdash;"}</td></tr>' for k, v in rows)
    return f"""<div class="card" style="flex:1 1 28rem;min-width:0">
<div class="note" style="text-transform:uppercase;letter-spacing:.05em">{_esc(title)}</div>
<h2 style="margin:.3rem 0 .2rem;font-size:1.25rem">{_marked_label(rec["label"], other["label"])}</h2>
<div class="note">{_esc(role)}</div>
<table style="margin:.6rem 0;border-collapse:collapse">{facts}</table>
<details open><summary>The whole record ({_esc(rec["path"].rsplit("/", 1)[-1])})</summary>
<pre class="mono" style="max-height:28rem;overflow:auto;white-space:pre-wrap">{_esc(rec["text"])}</pre>
</details></div>"""


def _confirm(old: dict, new: dict, note: str) -> str:
    warn = ""
    if old["label"].strip().lower() == new["label"].strip().lower():
        warn = ('<div class="err">These two entities have the SAME title. Tell them '
                'apart by the document and the date before you go on.</div>')
    elif old["document"] and old["document"] == new["document"]:
        warn = '<div class="err">These two entities cite the SAME document.</div>'
    shared = set(old["tags"]) & set(new["tags"])
    if not shared:
        warn += ('<div class="err">These two entities are not tagged to the same '
                 'work. A replacement normally is.</div>')
    back = _esc("supersede?" + urlencode({"old": old["path"], "new": new["path"]}))
    return f"""{warn}
<div class="card"><h2 style="margin-top:0;font-size:1.1rem">Superseding
&ldquo;{_marked_label(old["label"], new["label"])}&rdquo; with
&ldquo;{_marked_label(new["label"], old["label"])}&rdquo;</h2>
<div class="note">Check both records below. Highlighted words are the ones the other
title does not have.{f" Your note: {_esc(note)}" if note else ""}</div></div>
<div style="display:flex;gap:1rem;flex-wrap:wrap;align-items:flex-start">
{_side("Superseding this", "the OLD entity: it will be marked deprecated and point to the new one", old, new)}
{_side("with this", "the NEW entity: its replacement", new, old)}
</div>
<div class="card"><form method="post" action="supersede">
  <input type="hidden" name="old" value="{_esc(old["path"])}">
  <input type="hidden" name="new" value="{_esc(new["path"])}">
  <input type="hidden" name="note" value="{_esc(note)}">
  <input type="hidden" name="old_sha" value="{_esc(old["sha"])}">
  <input type="hidden" name="new_sha" value="{_esc(new["sha"])}">
  <input type="hidden" name="step" value="supersede">
  <button type="submit" class="primary">Supersede &ldquo;{_esc(old["label"])}&rdquo;</button>
  <a href="{back}" style="margin-left:1rem">&larr; choose again</a>
</form>
<div class="note">Written to the sandbox as a draft. Nothing leaves the collection
until you distribute.</div></div>"""


def render_supersede_page(*, records=(), old="", new="", note="", error="",
                          result=None, confirm=None, environment="") -> str:
    where = f" &mdash; {_esc(environment)}" if environment else ""
    if result is not None:
        files = "".join(f'<li class="mono">{_esc(p)}</li>' for p in result["written"])
        return _shell(f"""<div class="notice">Superseded in the sandbox, as a draft.</div>
<div class="card">
<p><span class="mono">{_esc(result["superseded"])}</span> is now marked deprecated and
points at <span class="mono">{_esc(result["replaced_by"])}</span>.</p>
<div class="note">History note: {_esc(result["history_note"])}</div>
<ul class="files">{files}</ul>
<div class="note">Nothing has left the collection yet. Preview Staged shows both
records and runs the checks; Approve &amp; distribute publishes them, and Discard
puts them back. Nothing is deleted: the old record keeps its page, which tells a
reader it was replaced and links to the new one.</div>
<a href="staged/preview" class="button primary">Preview Staged</a>
<a href="/" style="margin-left:1rem">&larr; dashboard</a></div>""", where)

    err = f'<div class="err">{_esc(error)}</div>' if error else ""
    if confirm is not None:
        return _shell(err + _confirm(confirm["old"], confirm["new"], note), where)
    body = f"""{err}<div class="card"><form method="post" action="supersede">
  <input type="hidden" name="step" value="check">
  <div class="field wide"><label>Old entity, the one being replaced
  <select name="old" required>{_options(records, old)}</select></label></div>
  <div class="field wide"><label>New entity, its replacement
  <select name="new" required>{_options(records, new)}</select></label>
  <div class="note">Make the new entity first (DTS, from the revised document) and
  tag it to the same work. It does not need to have finished DTS.</div></div>
  <div class="field wide"><label>Why (optional, added to the history note)
  <input name="note" value="{_esc(note)}" placeholder="e.g. revised criticism"></label></div>
  <button type="submit" class="primary">Check</button>
  <span class="note">Shows both records in full; nothing is written yet.</span>
</form>
<div class="note">The old entity is kept, with <span class="mono">owl:deprecated</span>,
<span class="mono">dct:isReplacedBy</span> the new one and a history note; the new one
gets <span class="mono">dct:replaces</span>. Concepts derived from the old document
keep citing it, so nothing they point at disappears. Entities only: a revised work
is an edit.</div></div>"""
    return _shell(body, where)


def _shell(body: str, where: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Supersede Entity</title>
<style>{_STYLE}</style></head><body>
<header><h1>Supersede Entity{where}</h1>
<span class="sub">replace an entity with a revised one, keeping the old record</span>
<span style="margin-left:auto"><a href="/">&larr; dashboard</a></span></header>
<main>{body}</main></body></html>"""
