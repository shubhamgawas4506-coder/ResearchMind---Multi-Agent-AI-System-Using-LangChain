import json

import mongomock
import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient

from researchmind.auth.integration import install_auth
from researchmind.auth.mongo_store import MongoAuthStore
from researchmind.memory.mongo_store import MongoResearchMemory


PASSWORD = "TestOnly-Password-2026!"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_SECURE_COOKIES", "1"
    )

    database = mongomock.MongoClient()
    store = MongoAuthStore(database, "export_tests")

    memory = MongoResearchMemory(
        client=database,
        database="export_tests"
    )

    app = FastAPI()

    install_auth(
        app,
        store=store,
        public_deployment=True,
        public_registration=False
    )

    alice = store.register("alice", PASSWORD)
    bobby = store.register("bobby", PASSWORD)

    memory.save({
        "run_id": "alice-run",
        "topic": "Machine learning",
        "report": "Alice private report",
        "complete": True,
        "api_key": "private-test-secret"
    }, owner=alice["id"])

    memory.save({
        "run_id": "bobby-run",
        "topic": "Private topic",
        "report": "Bobby private report",
        "complete": True
    }, owner=bobby["id"])

    client = TestClient(
        app, base_url="https://testserver"
    )

    return client, store


def login(client):
    response = client.post(
        "/api/auth/login",
        json={
            "username": "alice",
            "password": PASSWORD
        }
    )

    assert response.status_code == 200

    return {
        "X-CSRF-Token": client.cookies.get("rm_csrf")
    }


def test_export_success(setup):
    client, store = setup
    headers = login(client)

    response = client.post(
        "/api/account/export",
        json={"password": PASSWORD},
        headers=headers
    )

    assert response.status_code == 200

    data = response.json()

    assert data["account"]["username"] == "alice"
    assert data["research_count"] == 1
    assert data["research"][0]["run_id"] == "alice-run"
    assert "Alice private report" in response.text
    assert "attachment" in response.headers["Content-Disposition"]
    assert "no-store" in response.headers["Cache-Control"]


def test_export_excludes_secrets(setup):
    client, store = setup
    headers = login(client)

    response = client.post(
        "/api/account/export",
        json={"password": PASSWORD},
        headers=headers
    )

    assert response.status_code == 200

    data = json.dumps(response.json())

    for secret in [
        "password_hash",
        "token_hash",
        "csrf_hash",
        "private-test-secret",
        PASSWORD
    ]:
        assert secret not in data


def test_export_user_isolation(setup):
    client, store = setup
    headers = login(client)

    response = client.post(
        "/api/account/export",
        json={"password": PASSWORD},
        headers=headers
    )

    assert response.status_code == 200
    assert "bobby-run" not in response.text
    assert "Bobby private report" not in response.text


def test_export_wrong_password(setup):
    client, store = setup
    headers = login(client)

    response = client.post(
        "/api/account/export",
        json={"password": "incorrect"},
        headers=headers
    )

    assert response.status_code == 403


def test_export_requires_authentication(setup):
    client, store = setup

    response = client.post(
        "/api/account/export",
        json={"password": PASSWORD}
    )

    assert response.status_code == 401


def test_export_requires_csrf(setup):
    client, store = setup
    login(client)

    response = client.post(
        "/api/account/export",
        json={"password": PASSWORD}
    )

    assert response.status_code == 403
