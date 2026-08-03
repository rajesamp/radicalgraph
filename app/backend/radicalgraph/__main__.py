"""Container entrypoint — Cloud Run sets $PORT (default 8080).

distroless has no shell, so we read PORT in Python rather than via shell expansion.
Run: python -m radicalgraph

Bind host defaults to 127.0.0.1. A non-loopback bind happens only if $HOST is set
explicitly — nothing here or in Cloud Run supplies it implicitly, so the container
image sets `ENV HOST=0.0.0.0` in deploy/Dockerfile (mirrored in deploy/service.yaml).
Fails closed: a non-loopback bind (0.0.0.0, ::, anything not loopback) while the auth
bypass is active exits 2 before uvicorn starts. The container path is allowed because
it sets HOST with auth enforced, not because 0.0.0.0 is safe by default.

Known limits of the guard, so nobody reads more protection into it than exists:
  * it covers this entrypoint only — `uvicorn radicalgraph.api:app --host 0.0.0.0`
    never runs this module and bypasses the check entirely;
  * hostnames are not resolved, so anything other than the literal "localhost" (e.g. an
    /etc/hosts alias pointing at 127.0.0.1) is treated as non-loopback. Fail-closed, but
    surprising.
"""
from __future__ import annotations
import ipaddress
import os
import sys
import uvicorn

from . import config   # loads .env before we read HOST/AUTH_DISABLED below
from .auth import _dev_bypass_enabled


def _is_loopback(host: str) -> bool:
    """Anything we cannot parse as a loopback IP counts as world-facing — refuse rather
    than resolve a name and guess."""
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return host.lower().rstrip(".") == "localhost"


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1").strip()
    if not _is_loopback(host) and _dev_bypass_enabled():
        print(f"refusing to bind host '{host}': AUTH_DISABLED=1 leaves every route unauthenticated, "
              f"so this bind would expose the app to the network — unset AUTH_DISABLED or "
              f"set HOST=127.0.0.1", file=sys.stderr)
        raise SystemExit(2)
    uvicorn.run("radicalgraph.api:app", host=host,
                port=int(os.environ.get("PORT", "8080")), workers=1)
