import mongomock
import pytest

from researchmind.auth.mongo_store import MongoAuthStore
from researchmind.memory.backend import create_storage


PASSWORD = "Research-Test-Password-123"


@pytest.fixture
def client():
    return mongomock.MongoClient()


@pytest.fixture
def auth(client):
    return MongoAuthStore(client, "test_researchmind")


def test_registration(auth):

    user = auth.register("researcher", PASSWORD)

    assert user["username"] == "researcher"
    assert "password_hash" not in user


def test_duplicate_registration(auth):

    auth.register("researcher", PASSWORD)

    with pytest.raises(ValueError):
        auth.register("RESEARCHER", PASSWORD)


def test_password_validation(auth):

    with pytest.raises(ValueError):
        auth.register("researcher", "short")


def test_invalid_username(auth):

    with pytest.raises(ValueError):
        auth.register("invalid username", PASSWORD)


def test_authentication(auth):

    user = auth.register("researcher", PASSWORD)

    assert auth.authenticate(
        "researcher", PASSWORD
    ) == user


def test_wrong_password(auth):

    auth.register("researcher", PASSWORD)

    assert auth.authenticate(
        "researcher", "wrong"
    ) is None


def test_session(auth):

    user = auth.register("researcher", PASSWORD)

    session = auth.create_session(user["id"])

    assert auth.resolve_session(
        session["token"]
    ) == user


def test_csrf(auth):

    user = auth.register("researcher", PASSWORD)

    session = auth.create_session(user["id"])

    assert auth.verify_csrf(
        session["token"], session["csrf"]
    )

    assert not auth.verify_csrf(
        session["token"], "incorrect"
    )


def test_session_revocation(auth):

    user = auth.register("researcher", PASSWORD)

    session = auth.create_session(user["id"])

    auth.revoke_session(session["token"])

    assert auth.resolve_session(
        session["token"]
    ) is None


def test_expired_session(auth):

    user = auth.register("researcher", PASSWORD)

    auth.SESSION_TTL = -1

    session = auth.create_session(user["id"])

    assert auth.resolve_session(
        session["token"]
    ) is None


def test_hashed_secrets(auth):

    user = auth.register("researcher", PASSWORD)

    session = auth.create_session(user["id"])

    row = auth.sessions.find_one()

    assert row["token_hash"] != session["token"]
    assert row["csrf_hash"] != session["csrf"]

    account = auth.users.find_one()

    assert account["password_hash"] != PASSWORD


def test_persistence_across_store_instances(client):

    first = MongoAuthStore(client, "test_researchmind")

    user = first.register("researcher", PASSWORD)

    session = first.create_session(user["id"])

    second = MongoAuthStore(client, "test_researchmind")

    assert second.authenticate(
        "researcher", PASSWORD
    ) == user

    assert second.resolve_session(
        session["token"]
    ) == user


def test_unified_mongo_storage(client, monkeypatch):

    monkeypatch.setenv(
        "RESEARCH_MEMORY_BACKEND", "mongodb"
    )

    monkeypatch.setenv(
        "MONGODB_DATABASE", "test_researchmind"
    )

    memory, auth = create_storage(
        mongo_client=client
    )

    first = auth.register("first-user", PASSWORD)
    second = auth.register("second-user", PASSWORD)

    memory.save({
        "run_id": "private-run",
        "topic": "Private research",
        "complete": True
    }, owner=first["id"])

    assert memory.get(
        "private-run", owner=first["id"]
    )

    assert memory.get(
        "private-run", owner=second["id"]
    ) is None

    assert memory.history(
        owner=second["id"]
    ) == []

    assert not memory.delete(
        "private-run", owner=second["id"]
    )


def test_explicit_sqlite_database(tmp_path, monkeypatch):

    monkeypatch.setenv(
        "RESEARCH_MEMORY_BACKEND", "mongodb"
    )

    memory, auth = create_storage(
        tmp_path / "isolated.db"
    )

    assert memory.path.exists()

    assert auth.register(
        "researcher", PASSWORD
    )


def test_missing_mongodb_uri(monkeypatch):

    monkeypatch.setenv(
        "RESEARCH_MEMORY_BACKEND", "mongodb"
    )

    monkeypatch.delenv(
        "MONGODB_URI", raising=False
    )

    with pytest.raises(RuntimeError):
        create_storage()
