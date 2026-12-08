"""End-to-end transaction checks against an isolated MongoDB replica set."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Event
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient, timeout
from pymongo.uri_parser import parse_uri

from researchmind.api.main import create_app
from researchmind.gateway.admission import ProviderAdmission, ProviderBudgetExhausted

PASSWORD = "Disposable-Password-2026!"
NEW_PASSWORD = "New-Disposable-Password-2026!"
ORIGIN = "https://researchmind.test"


@pytest.fixture
def replica(monkeypatch):
    uri = os.getenv("RESEARCHMIND_TEST_MONGO_URI")
    if not uri:
        pytest.skip("Set RESEARCHMIND_TEST_MONGO_URI to a local replica set")

    if not uri.startswith("mongodb://"):
        pytest.fail("Integration tests require an explicit loopback MongoDB URI")

    parsed = parse_uri(uri)
    if (len(parsed["nodelist"]) != 1
        or parsed["nodelist"][0][0] != "127.0.0.1"
        or parsed["username"]
        or parsed["database"]
        or parsed["options"].get("directConnection") is not True):
        pytest.fail("Integration tests require one loopback node and directConnection=true")

    with MongoClient(uri, serverSelectionTimeoutMS=3000) as client:
        with timeout(5):
            hello = client.admin.command("hello")
        assert hello.get("setName") == "researchmind_test"
        assert hello["isWritablePrimary"]
        database = f"rm_ci_{uuid4().hex[:20]}"
        for name, value in {
            "RESEARCH_PUBLIC_ACCESS": "1",
            "RESEARCH_PUBLIC_ORIGIN": ORIGIN,
            "RESEARCH_SECURE_COOKIES": "1",
            "RESEARCH_MEMORY_BACKEND": "mongodb",
            "MONGODB_URI": uri,
            "MONGODB_DATABASE": database,
            "RESEARCH_PUBLIC_REGISTRATION": "1",
            "RESEARCH_ATOMIC_REGISTRATION": "1",
            "RESEARCH_ACCOUNT_CAPACITY": "6",
            "RESEARCH_REGISTRATION_DAILY_LIMIT": "20",
            "RESEARCH_ACCOUNT_DELETION_ENABLED": "1",
            "RESEARCH_DEMO_GLOBAL_LIMIT": "2",
            "RESEARCH_DEMO_USER_LIMIT": "1",
            "RESEARCH_LIVE_ENABLED": "0"
        }.items():
            monkeypatch.setenv(name, value)
        try:
            yield create_app(), client[database]
        finally:
            client.drop_database(database)


def browser(app):
    return TestClient(app, base_url=ORIGIN)


def sign_in(client, username="alice", password=PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def signup(client, username, invite):
    return client.post("/api/auth/register", json={
        "username": username, "password": PASSWORD, "invite": invite
    })


def csrf(client):
    return {"X-CSRF-Token": client.cookies["rm_csrf"]}


def seed_invite(app, db, expires=None):
    token = uuid4().hex
    db.registration_invites.insert_one({
        "_id": app.state.auth_store.digest(token),
        "expires_at": expires or (datetime.now(timezone.utc) + timedelta(hours=1))
    })
    return token


def test_atomic_account_capacity_under_concurrent_http_requests(replica):
    app, db = replica
    store = app.state.auth_store
    existing = store.register("existing", PASSWORD)
    requests = [(f"applicant{i}", seed_invite(app, db)) for i in range(12)]

    def register(pair):
        with browser(app) as client:
            return signup(client, *pair).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(register, requests))

    assert statuses.count(200) == 5
    assert statuses.count(503) == 7
    assert db.users.count_documents({}) == 6
    assert db.sessions.count_documents({}) == 5
    assert db.registration_invites.count_documents({}) == 7
    assert db.users.find_one({"id": existing["id"]})


def test_admin_invite_and_transaction_rollback(replica):
    app, db = replica
    store = app.state.auth_store
    admin = store.register("adminuser", PASSWORD)
    store.register("alice", PASSWORD)
    db.users.update_one({"id": admin["id"]}, {"$set": {"role": "admin"}})

    with browser(app) as alice, browser(app) as operator, browser(app) as entrant:
        assert alice.get("/admin", follow_redirects=False).status_code == 303
        assert sign_in(alice).status_code == 200
        assert alice.get("/admin").status_code == 403
        assert alice.post("/api/admin/invites", headers=csrf(alice)).status_code == 403

        assert sign_in(operator, "adminuser").status_code == 200
        assert operator.get("/admin").status_code == 200
        assert operator.post("/api/admin/invites").status_code == 403
        result = operator.post("/api/admin/invites", headers=csrf(operator))
        assert result.status_code == 201
        token = result.json()["invite"]
        assert db.registration_invites.find_one({"_id": token}) is None

        assert signup(entrant, "alice", token).status_code == 400
        assert db.registration_invites.count_documents({}) == 1

        expired = seed_invite(app, db, datetime.now(timezone.utc) - timedelta(minutes=1))
        assert signup(entrant, "expired", expired).status_code == 403
        assert signup(entrant, "valid", token).status_code == 200
        assert signup(entrant, "replay", token).status_code == 403
        assert operator.get("/api/admin/overview").json()["accounts"] == 3


def test_account_deletion_isolated_from_other_users_and_quota(replica):
    app, db = replica
    store = app.state.auth_store
    alice = store.register("alice", PASSWORD)
    bob = store.register("bobby", PASSWORD)

    with browser(app) as first, browser(app) as second, browser(app) as stale:
        assert sign_in(first).status_code == 200
        assert sign_in(stale).status_code == 200
        assert sign_in(second, "bobby").status_code == 200
        first_chat = first.post("/api/chat/conversations", headers=csrf(first))
        second_chat = second.post("/api/chat/conversations", headers=csrf(second))
        assert first_chat.status_code == second_chat.status_code == 201
        assert first.put("/api/chat/memory", headers=csrf(first), json={
            "revision": 0, "enabled": True, "notes": ["Local test workspace note"]
        }).status_code == 200
        assert second.get("/api/chat/memory").json()["notes"] == []
        export = first.post("/api/account/export", headers=csrf(first), json={"password": PASSWORD})
        assert export.status_code == 200
        assert [item["id"] for item in export.json()["conversations"]] == [first_chat.json()["id"]]
        assert export.json()["memory"]["notes"] == ["Local test workspace note"]
        run = first.post("/api/research", json={"topic": "Test deterministic evidence"},
                         headers=csrf(first))
        assert run.status_code == 200
        run_url = f"/api/history/{run.json()['run_id']}"
        assert second.get(run_url).status_code == 404
        assert first.post("/api/research", json={"topic": "Second demo attempt"},
                          headers=csrf(first)).status_code == 429
        other = second.post("/api/research", json={"topic": "Other user's research"},
                            headers=csrf(second))
        assert other.status_code == 200
        assert first.post("/api/account/delete", headers=csrf(first), json={
            "password": PASSWORD, "confirmation": "DELETE"
        }).status_code == 200
        assert stale.get("/api/auth/me").status_code == 401
        assert db.research_runs.count_documents({"owner": alice["id"]}) == 0
        assert db.sessions.count_documents({"user_id": alice["id"]}) == 0
        assert db.research_runs.count_documents({"owner": bob["id"]}) == 1
        assert db.conversations.count_documents({"owner": alice["id"]}) == 0
        assert db.conversations.count_documents({"owner": bob["id"]}) == 1
        quota = db.demo_daily_quotas.find_one()
        assert quota["total"] == 2
        assert f"user:{alice['id']}" not in quota["users"]
        assert f"user:{bob['id']}" in quota["users"]


def test_password_change_blocks_in_flight_old_password_login(replica, monkeypatch):
    app, _ = replica
    store = app.state.auth_store
    store.register("alice", PASSWORD)
    read, release = Event(), Event()
    authenticate = store.authenticate_for_session

    def pause_after_password_verification(username, password):
        result = authenticate(username, password)
        read.set()
        assert release.wait(10)
        return result

    with browser(app) as current, browser(app) as racing, ThreadPoolExecutor(1) as pool:
        assert sign_in(current).status_code == 200
        with monkeypatch.context() as patch:
            patch.setattr(store, "authenticate_for_session", pause_after_password_verification)
            pending = pool.submit(sign_in, racing)
            try:
                assert read.wait(10)
                assert current.post("/api/account/password", headers=csrf(current), json={
                    "current_password": PASSWORD, "new_password": NEW_PASSWORD
                }).status_code == 200
            finally:
                release.set()
            assert pending.result(timeout=10).status_code == 401

        assert racing.get("/api/auth/me").status_code == 401
        assert sign_in(racing, password=NEW_PASSWORD).status_code == 200


def test_provider_budget_is_shared_and_atomic(replica, monkeypatch):
    _, db = replica
    monkeypatch.setenv("RESEARCH_OPENROUTER_DAILY_CALLS", "7")
    controllers = [ProviderAdmission(db.provider_usage) for _ in range(2)]

    def reserve(index):
        try:
            controllers[index % 2].reserve("openrouter")
            return True
        except ProviderBudgetExhausted:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(reserve, range(30))) == 7

    assert db.provider_usage.find_one({"provider": "openrouter"})["attempts"] == 7
