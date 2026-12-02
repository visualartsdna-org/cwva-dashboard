"""Requests another web page made are refused (R1-10, 2026-12-02).

Every case here is a request a page on another site, or a rebinding page, could
make from the user's own browser. Before this guard each one was obeyed.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from conftest import TEST_DOMAIN
from cwva_dashboard.main import create_app

HOME = "http://localhost:8100"


@pytest.fixture
def c(tmp_path):
    root = tmp_path / "qa"
    root.mkdir()
    app = create_app(domain=TEST_DOMAIN, sandbox_root=root, enforce_landlock=False,
                     audit_path=tmp_path / "audit.jsonl", allowed_hosts=[])
    with TestClient(app, base_url=HOME) as client:
        client.root = root
        yield client


WRITE = '{"path": "planted.ttl", "text": "x"}'


def test_a_text_plain_tool_call_from_another_site_writes_nothing(c):
    """The exact request that wrote a file before the guard."""
    r = c.post("/api/tool/fs.write", content=WRITE,
               headers={"Content-Type": "text/plain", "Origin": "http://evil.example"})
    assert r.status_code == 403
    assert not (c.root / "planted.ttl").exists()


def test_a_tool_call_must_be_json_even_without_an_origin(c):
    r = c.post("/api/tool/fs.write", content=WRITE, headers={"Content-Type": "text/plain"})
    assert r.status_code == 415
    assert not (c.root / "planted.ttl").exists()


@pytest.mark.parametrize("headers", [
    {"Sec-Fetch-Site": "cross-site"},
    {"Sec-Fetch-Site": "same-site"},           # the cwva-py view, another localhost port
    {"Origin": "http://localhost:8091"},        # likewise, named by its origin
    {"Origin": "http://evil.example"},
    {"Origin": "null"},                          # a sandboxed iframe or a file:// page
])
@pytest.mark.parametrize("path", ["/refresh", "/api/refresh", "/delete", "/ttl-load",
                                  "/episode/abandon", "/wip/discard"])
def test_a_state_changing_request_from_elsewhere_is_refused(c, path, headers):
    assert c.post(path, headers=headers).status_code == 403


def test_refresh_no_longer_answers_a_get(c):
    """An <img src=".../api/refresh"> on any page would have discarded every draft."""
    assert c.get("/api/refresh").status_code == 405


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8100", "192.168.1.5:8100",
                                  "localhost.evil.example:8100"])
def test_a_rebinding_host_is_refused_even_for_reading(c, host):
    r = c.get("/", headers={"Host": host})
    assert r.status_code == 421 and "allowed_hosts" in r.text


@pytest.mark.parametrize("host", ["localhost:8100", "127.0.0.1:8100", "[::1]:8100",
                                  "LOCALHOST:8100"])
def test_the_dashboard_still_answers_to_its_own_names(c, host):
    assert c.get("/", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["localhost", "localhost:8102", "127.0.0.1:80"])
def test_its_own_names_on_another_port_or_none_are_refused(c, host):
    """The port is the served one (tests/shared/host.json, settled in L-0083)."""
    assert c.get("/", headers={"Host": host}).status_code == 421


def test_its_own_pages_still_work(c):
    """Same-origin, as the browser sends them: nothing in ordinary use changes."""
    own = {"Origin": HOME, "Sec-Fetch-Site": "same-origin"}
    r = c.post("/api/tool/fs.write", json={"path": "mine.ttl", "text": "x"}, headers=own)
    assert r.status_code == 200 and (c.root / "mine.ttl").exists()
    assert c.post("/delete", data={"step": "check", "path": "x"},
                  headers=own).status_code != 403
    # A request with neither header (curl, a script on this machine) is not a browser
    # page on another site, and is allowed.
    assert c.post("/api/tool/fs.list", json={"path": "."}).status_code == 200


def test_a_listed_name_is_allowed(tmp_path):
    root = tmp_path / "qa"
    root.mkdir()
    app = create_app(domain=TEST_DOMAIN, sandbox_root=root, enforce_landlock=False,
                     audit_path=tmp_path / "audit.jsonl", allowed_hosts=["dash.lan"])
    with TestClient(app, base_url="http://dash.lan:8100") as client:
        assert client.get("/").status_code == 200
