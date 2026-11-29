"""Delete Record (`record_delete.py`): find, check what mentions it, delete as a
draft. No JavaScript: a search, a list of boxes, a page that says what would be
left pointing at nothing."""

from __future__ import annotations

from .forms import _STYLE, _esc


def render_delete_page(*, query="", found=(), checked=None, result=None,
                       environment="") -> str:
    where = f" &mdash; {_esc(environment)}" if environment else ""
    if result is not None:
        rows = "".join(f'<li class="mono">{_esc(p)}</li>' for p in result["deleted"])
        return _shell(f"""<div class="notice">Deleted from the sandbox, as a draft.</div>
<div class="card"><ul class="files">{rows}</ul>
<div class="note">Nothing has left the collection yet. Preview Staged shows the
deletion and runs the checks; Approve &amp; distribute removes it from the
collection, and Discard puts it back.</div>
<a href="staged/preview" class="button primary">Preview Staged</a>
<a href="/" style="margin-left:1rem">&larr; dashboard</a></div>""", where)

    search = f"""<div class="card"><form method="get" action="delete">
  <label>Find records in the data folder by file name, label or identifier
  <input name="q" value="{_esc(query)}" autofocus></label>
  <button type="submit">Find</button></form></div>"""

    listing = ""
    if query and not found:
        listing = '<div class="card"><div class="note">Nothing matches.</div></div>'
    elif found:
        picked = set((checked or {}).get("paths") or [])
        boxes = "".join(
            f'<li><label><input type="checkbox" name="path" value="{_esc(c["path"])}"'
            f'{" checked" if c["path"] in picked else ""}> <strong>{_esc(c["label"])}</strong> '
            f'<span class="mono">{_esc(c["path"])}</span></label></li>'
            for c in found)
        listing = f"""<div class="card"><form method="post" action="delete">
  <input type="hidden" name="q" value="{_esc(query)}">
  <input type="hidden" name="step" value="check">
  <ul class="files" style="list-style:none;padding-left:0">{boxes}</ul>
  <div class="note">Tick every file to go. A record cited only by another record
  you are deleting can go with it.</div>
  <button type="submit">Check</button></form></div>"""

    verdict = ""
    if checked is not None:
        errs = "".join(f"<li>{_esc(e)}</li>" for e in checked["errors"])
        ment = "".join(
            f'<li><span class="mono">{_esc(m["file"])}</span> {_esc(m["how"])} '
            f'<span class="mono">{_esc(m["subject"])}</span>: '
            f'<span class="mono">{_esc(m["triple"])}</span></li>'
            for m in checked["mentions"][:200])
        more = len(checked["mentions"]) - 200
        names = "".join(f'<li class="mono">{_esc(n)}</li>' for n in checked["names"])
        if checked["ok"]:
            hidden = "".join(f'<input type="hidden" name="path" value="{_esc(p)}">'
                             for p in checked["paths"])
            verdict = f"""<div class="card"><h2 style="margin-top:0;font-size:1rem">Nothing else mentions
{_esc(", ".join(checked["subjects"]))}</h2>
{f'<div class="note">They name these files, which stay in the collection:</div><ul class="files">{names}</ul>' if names else ""}
<form method="post" action="delete"
      onsubmit="return confirm('Delete these as a draft? Nothing leaves the collection until you distribute.')">
  {hidden}<input type="hidden" name="q" value="{_esc(query)}">
  <input type="hidden" name="step" value="delete">
  <button type="submit" class="primary">Delete {len(checked["paths"])} file(s)</button>
</form></div>"""
        else:
            verdict = f"""<div class="err">Not deleted.
{f"<ul>{errs}</ul>" if errs else ""}
{f'Still mentioned by records that stay; change or delete those first:<ul>{ment}</ul>' if ment else ""}
{f"<div>and {more} more.</div>" if more > 0 else ""}</div>"""

    return _shell(search + verdict + listing, where)


def _shell(body: str, where: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Delete Record</title>
<style>{_STYLE}</style></head><body>
<header><h1>Delete Record{where}</h1>
<span class="sub">remove a record, as a draft for review</span>
<span style="margin-left:auto"><a href="/">&larr; dashboard</a></span></header>
<main>{body}</main></body></html>"""

