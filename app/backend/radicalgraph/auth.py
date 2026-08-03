"""Google/Firebase ID token verification (Art. VI least privilege, Art. VII untrusted input).

Every authenticated route requires `Authorization: Bearer <firebase-id-token>`. The token
is a Google Sign-In credential verified against Google's public keys via firebase-admin —
there is no shared secret on our side to leak, and expiry/revocation are handled upstream
by Firebase. This satisfies the gap flagged earlier: RadicalGraph previously had no login
at all, so any caller could read/act on any session.

Local dev escape hatch: set `AUTH_DISABLED=1` to skip verification and run as a fixed dev
user (useful for `uvicorn --reload` without a Firebase project configured). This MUST
NEVER be set in a deployed environment — `deploy/service.yaml` does not set it, and
`deploy/cloudbuild.yaml` should fail the build if it's present in the target env.
"""
from __future__ import annotations
import os
from typing import Optional
from fastapi import Header, HTTPException

_APP = None
DEV_UID = "dev-local-user"


class CurrentUser:
    def __init__(self, uid: str, email: Optional[str] = None):
        self.uid = uid
        self.email = email


def _dev_bypass_enabled() -> bool:
    return os.environ.get("AUTH_DISABLED") == "1"


def _firebase_app():
    global _APP
    if _APP is None:
        import firebase_admin
        # On Cloud Run, Application Default Credentials identify the project; no service
        # account key file is shipped in the image (Art. VI: no static long-lived secret).
        _APP = firebase_admin.initialize_app()
    return _APP


def get_current_user(authorization: Optional[str] = Header(default=None)) -> CurrentUser:
    """FastAPI dependency. Raises 401 on a missing/invalid/expired token.

    `Optional[str]` rather than `str | None`: FastAPI resolves this dependency's signature
    through pydantic at import time, and on the documented runner (`python3` = 3.9) the
    PEP 604 form makes `import radicalgraph.api` raise TypeError. Same constraint as the
    request models in api.py; the check itself is unchanged.
    """
    if _dev_bypass_enabled():
        return CurrentUser(uid=DEV_UID, email="dev@localhost")
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing_bearer_token")
    token = authorization.split(" ", 1)[1].strip()
    try:
        _firebase_app()
        from firebase_admin import auth as fb_auth
        decoded = fb_auth.verify_id_token(token)
    except Exception:
        raise HTTPException(401, "invalid_or_expired_token")
    uid = decoded["uid"]
    email = decoded.get("email")
    _record_login(uid, email)
    return CurrentUser(uid=uid, email=email)


def _record_login(uid: str, email: Optional[str]) -> None:
    """Best-effort upsert of a User row (last_login_at) when DB persistence is enabled."""
    from . import db
    if not db.enabled():
        return
    from .models import User, to_dict, now_iso
    existing = db.load_owned("user", uid)  # owner_id column doubles as the uid lookup key
    created_at = existing[0]["created_at"] if existing else now_iso()
    u = User(uid=uid, email=email, created_at=created_at, last_login_at=now_iso())
    db.upsert("user", uid, to_dict(u), owner_id=uid)
