"""Refuse requests that another web page made (R1-10, 2026-12-02).

The dashboard listens on localhost, and that is not a boundary a browser
respects: any page open in the same browser can send requests to
http://localhost:8100. Cross-origin, it cannot read the answers, but it can
CAUSE the actions. A `text/plain` POST to `/api/tool/fs.write` (a "simple"
request, sent without a CORS preflight) wrote a file into the sandbox, and an
`<img>` pointed at `/api/refresh` would have discarded every draft. Approving
needs the review page's token, which another origin cannot read, but a planted
file is staged and goes out with the next approval.

DNS rebinding is the other half (c2, L-0076): a page whose own name resolves
to 127.0.0.1 is SAME-origin to the browser, so it could READ the dashboard's
pages, SPARQL included. Its requests still carry its own name in `Host`.

So, on every request:

1. **Host** must be a loopback name (`localhost`, `127.0.0.1`, `[::1]`, any
   port) or one the deployment lists in `allowed_hosts`. Otherwise 421.
2. For anything but GET, HEAD and OPTIONS: **Sec-Fetch-Site**, when the browser
   sends it, must be `same-origin` or `none`, and **Origin**, when present, must
   be this very origin (scheme, host and port), so the cwva-py view on another
   port is refused too. Otherwise 403.
3. `/api/tool/…` must be `Content-Type: application/json`, which no page can
   send cross-origin without a preflight the dashboard never answers. Otherwise
   415.

Security is enforced here, in code (law 3), and nothing in ordinary use changes:
the dashboard's own pages send same-origin requests. A raw ASGI middleware, not
`BaseHTTPMiddleware`, so it adds nothing to a streamed response.
"""

from __future__ import annotations

import json

__all__ = ["RequestGuard", "LOOPBACK_HOSTS"]

LOOPBACK_HOSTS = ("localhost", "127.0.0.1", "[::1]")
_SAFE = {"GET", "HEAD", "OPTIONS"}


def _hostname(host: str) -> str:
    """`localhost:8100` -> `localhost`; `[::1]:8100` -> `[::1]`."""
    host = host.strip().lower()
    if host.startswith("["):
        return host[: host.find("]") + 1] if "]" in host else host
    return host.rsplit(":", 1)[0] if host.count(":") == 1 else host


class RequestGuard:
    def __init__(self, app, allowed_hosts=()):
        self.app = app
        self.allowed = set(LOOPBACK_HOSTS) | {h.strip().lower() for h in allowed_hosts if h}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1")
                   for k, v in scope.get("headers") or []}
        host = headers.get("host", "")
        refused = self._refusal(scope, headers, host)
        if refused:
            status, message = refused
            body = json.dumps({"ok": False, "error": {"code": "refused",
                                                      "message": message}}).encode()
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.app(scope, receive, send)

    def _refusal(self, scope, headers, host):
        if _hostname(host) not in self.allowed:
            return 421, (f"This dashboard answers only to localhost, not {host!r}. "
                         "If you reach it under another name on purpose, list that "
                         "name in `allowed_hosts` in its configuration.")
        if scope.get("method", "GET").upper() in _SAFE:
            return None
        site = headers.get("sec-fetch-site")
        if site is not None and site not in ("same-origin", "none"):
            return 403, f"Refused a request sent from another site ({site})."
        origin = headers.get("origin")
        if origin is not None:
            own = f"{scope.get('scheme', 'http')}://{host}".lower()
            if origin.strip().lower() != own:
                return 403, f"Refused a request sent from {origin}."
        if scope.get("path", "").startswith("/api/tool/"):
            ctype = headers.get("content-type", "").split(";")[0].strip().lower()
            if ctype != "application/json":
                return 415, "Tool calls must be sent as application/json."
        return None
