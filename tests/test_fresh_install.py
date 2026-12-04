"""What a new user meets first (dashboard 1.0.6, from acceptance on 2026-12-04).

Three faults, each on the documented path, none visible on a developer's machine:
a FastAPI that answered 500 to everything, a copied example config that pointed
outside its folder, and a first sync that could not adopt an empty collection.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _ver(text):
    return tuple(int(p) for p in re.findall(r"\d+", text)[:3])


def test_the_installed_fastapi_is_inside_the_stated_range():
    """FastAPI 0.142+ crashes on every request with the current OpenTelemetry.
    The cap is in pyproject.toml; this fails if an environment escapes it."""
    spec = next(l for l in (ROOT / "pyproject.toml").read_text().splitlines()
                if l.strip().startswith('"fastapi'))
    cap = re.search(r"<\s*([\d.]+)", spec).group(1)
    assert _ver(version("fastapi")) < _ver(cap), (version("fastapi"), cap)


def test_a_copied_example_config_still_finds_its_base(tmp_path):
    """Installing step 3: `cp config/examples/folder.rson config/config.rson`.
    Its "../base.rson" pointed outside config/ from the new place."""
    from cwva_dashboard import config as cfgmod

    copy = ROOT / "config" / "_test_copied_example.rson"
    shutil.copy(ROOT / "config" / "examples" / "folder.rson", copy)
    try:
        cfg = cfgmod.load_config(str(copy))
    finally:
        copy.unlink()
    assert cfg["sandbox"]["stage_root"], "base.rson's settings arrived"
    assert "instances" in cfg and cfg["sot"]["transport"] == "files"


def test_an_empty_collection_is_adopted_as_an_empty_baseline(tmp_path):
    """A brand-new collection holds nothing; the first sync used to stop with
    'nothing to commit' before it fetched the ontology."""
    sot = tmp_path / "collection"
    sot.mkdir()
    cfg = tmp_path / "config.rson"
    cfg.write_text(json.dumps({
        "extends": str(ROOT / "config" / "examples" / "folder.rson"),
        "domain": "http://janedoe-art.com", "host": "http://janedoe-art.com",
        "reference_model": "",
        "sandbox": {"stage_root": str(tmp_path / "sandbox")},
        "sot": {"path": str(sot)},
    }))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GCP_", "CWVA_"))}
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "sync_shadow_to_qa.py"),
                        "--config", str(cfg), "--adopt"],
                       capture_output=True, text=True, env=env, timeout=120)
    assert r.returncode == 0, r.stdout[-800:] + r.stderr[-800:]
    assert "adopted as baseline" in r.stdout


#: Import name -> the distribution that provides it, where they differ.
_DIST = {"PIL": "pillow", "google": "google-cloud-storage", "starlette": "fastapi",
         "uvicorn": "uvicorn"}


def test_every_third_party_import_is_declared():
    """`qrcode` was imported and never declared: a fresh install could not make
    the QR image every new work cites, so no work could be distributed."""
    import ast

    declared = set()
    text = (ROOT / "pyproject.toml").read_text()
    for spec in re.findall(r'"([A-Za-z][A-Za-z0-9_.\-]*)(?:\[[^\]]*\])?\s*(?:[<>=~!]|")', text):
        declared.add(spec.lower().replace("_", "-"))
    used = set()
    for f in (ROOT / "src").rglob("*.py"):
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Import):
                used |= {a.name.split(".")[0] for a in n.names}
            elif isinstance(n, ast.ImportFrom) and n.level == 0 and n.module:
                used.add(n.module.split(".")[0])
    third = {m for m in used if m not in sys.stdlib_module_names and m != "cwva_dashboard"}
    missing = sorted(m for m in third
                     if _DIST.get(m, m).lower().replace("_", "-") not in declared)
    assert not missing, f"imported but not in pyproject.toml: {missing}"
