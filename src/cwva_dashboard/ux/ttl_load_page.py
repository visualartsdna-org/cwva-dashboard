"""The Load TTL card and its page (`ttl_load.py`): see what would happen, then
load. The plan is shown first and its fingerprint posted back, so a folder that
changed between the two is refused rather than loaded unseen."""

from __future__ import annotations

from .forms import _STYLE, _esc

_ACTION = {"new": "new", "replace": "replaces a record",
           "unchanged": "unchanged: archived, not written"}


def render_ttl_load_card(on: bool) -> str:
    if not on:
        return ""
    return ('<a href="ttl-load" class="card orange">'
            '<div class="card-title">Load TTL</div>'
            '<div class="card-desc">Turtle files from the staging folder, '
            'into the sandbox as drafts</div></a>')


def render_ttl_load_page(plan: dict, *, result=None, error="", environment="") -> str:
    where = f" &mdash; {_esc(environment)}" if environment else ""
    if result is not None:
        rows = "".join(f'<li class="mono">{_esc(p)}</li>' for p in result["written"])
        kept = (f'<div class="err">Not archived, still in the folder: '
                f'{_esc(", ".join(result["not_archived"]))}. Move them out before '
                "the next load.</div>" if result["not_archived"] else "")
        body = f"""<div class="notice">Loaded {len(result["written"])} file(s) as drafts.</div>{kept}
<div class="card">
  <ul class="files">{rows or '<li>nothing changed</li>'}</ul>
  <div class="note">The originals are in <span class="mono">{_esc(result["archive"])}</span>.
  Delete them once the load has been distributed. Review the drafts and the checks
  with Preview Staged; distributing is the save.</div>
  <a href="staged/preview" class="button primary">Preview Staged</a>
  <a href="drafts" class="button">Drafts</a>
  <a href="/" style="margin-left:1rem">&larr; dashboard</a>
</div>"""
        return _shell(body, where)

    items = plan["items"]
    errs = "".join(f"<li>{_esc(p)}</li>" for p in plan["problems"])
    rows = "".join(
        "<tr>"
        f'<td class="mono">{_esc(i["folder"])}/{_esc(i["name"])}</td>'
        f'<td class="mono">{_esc(i["dest"])}</td>'
        + (f'<td class="err">{"<br>".join(_esc(e) for e in i["errors"])}</td>'
           if i["errors"] else
           f'<td>{_esc(_ACTION.get(i["action"], i["action"]))}, {i["triples"]} triples</td>')
        + "</tr>"
        for i in items
    )
    head = f'<div class="err">{_esc(error)}</div>' if error else ""
    if errs:
        head += f'<div class="err">The folder itself:<ul>{errs}</ul></div>'
    if not items and not errs:
        head += ('<div class="notice">Nothing to load: put .ttl files in '
                 f'<span class="mono">{_esc(plan["root"])}</span>/data, tags, model '
                 "or vocab.</div>")
    elif not plan["ok"]:
        head += ('<div class="err">Nothing will be loaded until every file below '
                 "is fixed.</div>")
    table = (f'<table class="files"><tr><th>File</th><th>Goes to</th><th></th></tr>'
             f"{rows}</table>" if items else "")
    button = (f"""<form method="post" action="ttl-load" style="display:inline">
  <input type="hidden" name="fingerprint" value="{_esc(plan['fingerprint'])}">
  <button type="submit" class="primary">Load {len(items)} file(s)</button>
</form>""" if plan["ok"] and items else "")
    body = f"""{head}
<div class="card">
  <div class="note">From <span class="mono">{_esc(plan["root"])}</span>. Every file
  is checked before any is written. They become drafts, the originals move to
  <span class="mono">loaded/</span> in the same folder, and nothing reaches the
  collection until you approve it at Preview Staged.</div>
  {table}
  {button}
  <a href="ttl-load" class="button">Check again</a>
  <a href="/" style="margin-left:1rem">&larr; dashboard</a>
</div>"""
    return _shell(body, where)


def _shell(body: str, where: str) -> str:
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Load TTL</title>
<style>{_STYLE}</style></head><body>
<header><h1>Load TTL{where}</h1>
<span class="sub">Turtle files from the staging folder, as drafts</span>
<span style="margin-left:auto"><a href="/">&larr; dashboard</a></span></header>
<main>{body}</main></body></html>"""
