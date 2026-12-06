import mongomock
import pytest

from researchmind.auth.mongo_store import MongoAuthStore


PASSWORD = "Disposable-Test-Password-2026!"


def make_store():
    return MongoAuthStore(
        mongomock.MongoClient(),
        "lifecycle_tests"
    )


def test_missing_account_cannot_create_session():
    store = make_store()

    with pytest.raises(ValueError):
        store.create_session("missing-user")

    assert store.sessions.count_documents({}) == 0


def test_deleted_account_cannot_create_session():
    store = make_store()
    user = store.register("alice", PASSWORD)

    store.users.delete_one({"id": user["id"]})

    with pytest.raises(ValueError):
        store.create_session(user["id"])

    assert store.sessions.count_documents({}) == 0


def test_deletion_during_session_creation(monkeypatch):
    store = make_store()
    user = store.register("alice", PASSWORD)

    original = store.sessions.insert_one

    def insert_then_delete(*args, **kwargs):
        result = original(*args, **kwargs)

        store.users.delete_one({
            "id": user["id"]
        })

        return result

    monkeypatch.setattr(
        store.sessions,
        "insert_one",
        insert_then_delete
    )

    with pytest.raises(ValueError):
        store.create_session(user["id"])

    assert store.sessions.count_documents({}) == 0


def test_existing_account_session_works():
    store = make_store()
    user = store.register("alice", PASSWORD)

    session = store.create_session(user["id"])

    assert store.resolve_session(
        session["token"]
    ) == user


def test_deleted_account_session_cannot_authenticate():
    store = make_store()
    user = store.register("alice", PASSWORD)

    session = store.create_session(user["id"])

    store.users.delete_one({"id": user["id"]})

    assert store.resolve_session(
        session["token"]
    ) is None
