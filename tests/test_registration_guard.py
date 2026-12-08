from datetime import datetime, timedelta, timezone

import mongomock
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from researchmind.auth.integration import install_auth
from researchmind.auth.mongo_store import MongoAuthStore


@pytest.fixture(autouse=True)
def registration_settings(monkeypatch):
    monkeypatch.setenv("RESEARCH_ATOMIC_REGISTRATION", "1")
    monkeypatch.setenv(
        "RESEARCH_REGISTRATION_DAILY_LIMIT", "20"
    )
    monkeypatch.setenv(
        "RESEARCH_ACCOUNT_CAPACITY", "100"
    )


def make_client(database, registration=True):
    app = FastAPI()

    store = MongoAuthStore(
        database, "registration_tests"
    )

    def register_without_transaction(username, password, capacity, invite_hash):
        # This suite isolates the preflight rate limiter. The replica-set
        # suite exercises the actual registration transaction.
        user = store.register(username, password)
        store.users.database["registration_invites"].delete_one({"_id": invite_hash})
        return user

    store.register_with_capacity = register_without_transaction
    install_auth(
        app,
        store=store,
        public_deployment=True,
        public_registration=registration
    )

    return TestClient(
        app, base_url="https://testserver"
    )


def register(client, username):
    store = client.app.state.auth_store
    invite = "fixture-invite-for-" + username
    store.users.database["registration_invites"].insert_one({
        "_id": store.digest(invite),
        "expires_at": datetime.now(timezone.utc) + timedelta(hours=1)
    })
    return client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": "TestOnly-Password-2026!",
            "invite": invite
        }
    )


def test_daily_registration_limit(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_REGISTRATION_DAILY_LIMIT", "2"
    )

    client = make_client(mongomock.MongoClient())

    assert register(client, "alice").status_code == 200
    assert register(client, "bobby").status_code == 200
    assert register(client, "charlie").status_code == 429


def test_registration_limit_persists(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_REGISTRATION_DAILY_LIMIT", "1"
    )

    database = mongomock.MongoClient()

    first = make_client(database)
    assert register(first, "alice").status_code == 200

    second = make_client(database)
    assert register(second, "bobby").status_code == 429


def test_account_capacity(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_ACCOUNT_CAPACITY", "1"
    )

    client = make_client(mongomock.MongoClient())

    assert register(client, "alice").status_code == 200
    assert register(client, "bobby").status_code == 503


def test_disabled_registration():
    client = make_client(
        mongomock.MongoClient(),
        registration=False
    )

    assert register(client, "alice").status_code == 403


def test_public_registration_requires_atomic_mode(monkeypatch):
    monkeypatch.setenv("RESEARCH_ATOMIC_REGISTRATION", "0")
    client = make_client(mongomock.MongoClient())
    assert register(client, "alice").status_code == 403
    assert client.get("/api/auth/config").json()["registration_open"] is False


def test_invalid_registration_limit(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_REGISTRATION_DAILY_LIMIT", "0"
    )

    with pytest.raises(RuntimeError):
        make_client(mongomock.MongoClient())
