import mongomock
import pytest

from unittest.mock import Mock

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pymongo.errors import OperationFailure

from researchmind.auth.integration import install_auth
from researchmind.auth.mongo_store import MongoAuthStore
from researchmind.auth.deletion import delete_account


PASSWORD = "TestOnly-Password-2026!"


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_SECURE_COOKIES", "1"
    )

    monkeypatch.setenv(
        "RESEARCH_ACCOUNT_DELETION_ENABLED", "1"
    )

    app = FastAPI()

    store = MongoAuthStore(
        mongomock.MongoClient(), "deletion_tests"
    )

    install_auth(
        app,
        store=store,
        public_deployment=True,
        public_registration=False
    )

    alice = store.register("alice", PASSWORD)
    bobby = store.register("bobby", PASSWORD)

    client = TestClient(
        app, base_url="https://testserver"
    )

    return client, store, alice, bobby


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


def test_deletion_disabled_by_default(setup, monkeypatch):
    client, store, alice, bobby = setup
    monkeypatch.delenv(
        "RESEARCH_ACCOUNT_DELETION_ENABLED",
        raising=False
    )

    headers = login(client)

    response = client.post(
        "/api/account/delete",
        json={
            "password": PASSWORD,
            "confirmation": "DELETE"
        },
        headers=headers
    )

    assert response.status_code == 403
    assert store.users.count_documents({}) == 2


def test_deletion_requires_authentication(setup):
    client, store, alice, bobby = setup

    response = client.post(
        "/api/account/delete",
        json={
            "password": PASSWORD,
            "confirmation": "DELETE"
        }
    )

    assert response.status_code == 401


def test_deletion_requires_csrf(setup):
    client, store, alice, bobby = setup
    login(client)

    response = client.post(
        "/api/account/delete",
        json={
            "password": PASSWORD,
            "confirmation": "DELETE"
        }
    )

    assert response.status_code == 403


def test_deletion_requires_confirmation(setup):
    client, store, alice, bobby = setup
    headers = login(client)

    response = client.post(
        "/api/account/delete",
        json={
            "password": PASSWORD,
            "confirmation": "cancel"
        },
        headers=headers
    )

    assert response.status_code == 400
    assert store.users.count_documents({}) == 2


def test_deletion_wrong_password(setup):
    client, store, alice, bobby = setup
    headers = login(client)

    response = client.post(
        "/api/account/delete",
        json={
            "password": "incorrect",
            "confirmation": "DELETE"
        },
        headers=headers
    )

    assert response.status_code == 403
    assert store.users.count_documents({}) == 2


def test_deletion_route_owner_isolation(setup, monkeypatch):
    client, store, alice, bobby = setup
    headers = login(client)

    operation = Mock(return_value=True)

    monkeypatch.setattr(
        "researchmind.auth.deletion.delete_account",
        operation
    )

    response = client.post(
        "/api/account/delete",
        json={
            "password": PASSWORD,
            "confirmation": "DELETE",
            "owner": bobby["id"]
        },
        headers=headers
    )

    assert response.status_code == 200

    operation.assert_called_once_with(
        store, alice["id"], PASSWORD
    )

    assert response.json()["authenticated"] is False
    assert client.cookies.get("rm_session") is None


def test_transaction_failure_returns_503(setup, monkeypatch):
    client, store, alice, bobby = setup

    def unavailable(*args, **kwargs):
        raise OperationFailure("Test transaction failure")

    monkeypatch.setattr(
        store.users.database.client,
        "start_session",
        unavailable
    )

    with pytest.raises(HTTPException) as error:
        delete_account(
            store, alice["id"], PASSWORD
        )

    assert error.value.status_code == 503
    assert store.users.count_documents({}) == 2
