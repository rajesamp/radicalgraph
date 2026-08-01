"""API auth + ownership enforcement.

Requires fastapi (not part of the zero-dependency core). Uses FastAPI's
`dependency_overrides` to stand in for a verified Firebase token — this exercises the same
ownership-check code paths in api.py without needing a real Firebase project or network
access, which this sandbox doesn't have.
"""
import importlib.util

import pytest

if importlib.util.find_spec("fastapi") is None:
    pytest.skip("fastapi not installed", allow_module_level=True)

from fastapi.testclient import TestClient
from radicalgraph.api import app, get_current_user
from radicalgraph.auth import CurrentUser


def _as(uid):
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(uid=uid, email=f"{uid}@x.test")
    return TestClient(app)


def test_requires_auth_when_no_override():
    app.dependency_overrides.pop(get_current_user, None)
    client = TestClient(app)
    r = client.post("/sessions", json={"prompt": "hello"})
    assert r.status_code == 401


def test_owner_can_read_own_session():
    client = _as("alice")
    r = client.post("/sessions", json={"prompt": "How can AI agents improve cloud security?"})
    assert r.status_code == 201
    sid = r.json()["session_id"]
    r2 = client.post(f"/sessions/{sid}/anchor")
    assert r2.status_code == 200


def test_other_user_cannot_read_session():
    alice = _as("alice")
    r = alice.post("/sessions", json={"prompt": "How can AI agents improve cloud security?"})
    sid = r.json()["session_id"]

    bob = _as("bob")
    r2 = bob.post(f"/sessions/{sid}/anchor")
    assert r2.status_code == 403


def test_project_list_is_scoped_to_owner():
    alice = _as("alice")
    alice.post("/projects", json={"title": "alice-project"})

    bob = _as("bob")
    bob_projects = bob.get("/projects").json()["projects"]
    assert all(p["title"] != "alice-project" for p in bob_projects)


def test_cannot_create_session_under_someone_elses_project():
    alice = _as("alice")
    p = alice.post("/projects", json={"title": "alice-only"}).json()

    bob = _as("bob")
    r = bob.post("/sessions", json={"prompt": "x", "project_id": p["id"]})
    assert r.status_code == 403
