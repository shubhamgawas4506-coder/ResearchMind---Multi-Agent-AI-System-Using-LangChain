import mongomock
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from researchmind.auth.integration import install_auth
from researchmind.auth.mongo_store import MongoAuthStore


OLD = "TestOnly-Password-2026!"
NEW = "NewTestOnly-Password-2026!"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_SECURE_COOKIES", "1"
    )

    app = FastAPI()

    store = MongoAuthStore(
        mongomock.MongoClient(), "account_tests"
    )

    install_auth(
        app,
        store=store,
        public_deployment=True,
        public_registration=False
    )

    user = store.register("alice", OLD)
    other = store.register("bobby", OLD)

    client = TestClient(
        app, base_url="https://testserver"
    )

    return client, store, user, other


def login(client):
    response = client.post(
        "/api/auth/login",
        json={
            "username": "alice",
            "password": OLD
        }
    )

    assert response.status_code == 200

    return {
        "X-CSRF-Token": client.cookies.get("rm_csrf")
    }


def test_password_change(setup):
    client, store, user, other = setup
    headers = login(client)

    previous = store.create_session(user["id"])
    other_session = store.create_session(other["id"])

    response = client.post(
        "/api/account/password",
        json={
            "current_password": OLD,
            "new_password": NEW
        },
        headers=headers
    )

    assert response.status_code == 200
    assert store.authenticate("alice", OLD) is None
    assert store.authenticate("alice", NEW) == user
    assert store.resolve_session(previous["token"]) is None
    assert store.resolve_session(other_session["token"]) == other


def test_wrong_password(setup):
    client, store, user, other = setup
    headers = login(client)

    response = client.post(
        "/api/account/password",
        json={
            "current_password": "incorrect",
            "new_password": NEW
        },
        headers=headers
    )

    assert response.status_code == 403
    assert store.authenticate("alice", OLD) == user


def test_password_change_requires_csrf(setup):
    client, store, user, other = setup
    login(client)

    response = client.post(
        "/api/account/password",
        json={
            "current_password": OLD,
            "new_password": NEW
        }
    )

    assert response.status_code == 403


def test_revoke_all_sessions(setup):
    client, store, user, other = setup
    headers = login(client)

    previous = store.create_session(user["id"])
    other_session = store.create_session(other["id"])

    response = client.post(
        "/api/account/sessions/revoke",
        json={"password": OLD},
        headers=headers
    )

    assert response.status_code == 200
    assert store.resolve_session(previous["token"]) is None
    assert store.resolve_session(other_session["token"]) == other


def test_unauthenticated_account_access(setup):
    client, store, user, other = setup

    response = client.post(
        "/api/account/password",
        json={
            "current_password": OLD,
            "new_password": NEW
        }
    )

    assert response.status_code == 401


def test_short_password_rejected(setup):
    client, store, user, other = setup
    headers = login(client)

    response = client.post(
        "/api/account/password",
        json={
            "current_password": OLD,
            "new_password": "short"
        },
        headers=headers
    )

    assert response.status_code == 422
