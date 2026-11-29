import pytest

from researchmind.auth.passwords import (
    hash_password,
    verify_password
)

from researchmind.auth.store import AuthStore
from researchmind.auth.limiter import RateLimiter
from researchmind.memory.sqlite_store import ResearchMemory


PASSWORD = "Research-Test-Password-123"


@pytest.fixture
def auth(tmp_path):

    return AuthStore(tmp_path / "auth.db")


def test_password_hash():

    encoded = hash_password(PASSWORD)

    assert encoded != PASSWORD
    assert verify_password(PASSWORD, encoded)


def test_wrong_password():

    assert not verify_password(
        "incorrect",
        hash_password(PASSWORD)
    )


def test_unique_password_salts():

    assert hash_password(PASSWORD) != hash_password(PASSWORD)


def test_short_password():

    with pytest.raises(ValueError):
        hash_password("short")


def test_registration(auth):

    user = auth.register("researcher", PASSWORD)

    assert user["username"] == "researcher"
    assert "password_hash" not in user


def test_duplicate_username(auth):

    auth.register("researcher", PASSWORD)

    with pytest.raises(ValueError):
        auth.register("RESEARCHER", PASSWORD)


def test_invalid_username(auth):

    with pytest.raises(ValueError):
        auth.register("invalid username", PASSWORD)


def test_authentication(auth):

    user = auth.register("researcher", PASSWORD)

    assert auth.authenticate(
        "researcher", PASSWORD
    ) == user


def test_failed_authentication(auth):

    auth.register("researcher", PASSWORD)

    assert auth.authenticate(
        "researcher", "incorrect"
    ) is None


def test_unknown_user(auth):

    assert auth.authenticate(
        "unknown", PASSWORD
    ) is None


def test_session(auth):

    user = auth.register("researcher", PASSWORD)
    session = auth.create_session(user["id"])

    assert auth.resolve_session(
        session["token"]
    ) == user


def test_invalid_session(auth):

    assert auth.resolve_session(
        "invalid-token"
    ) is None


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


def test_csrf_validation(auth):

    user = auth.register("researcher", PASSWORD)
    session = auth.create_session(user["id"])

    assert auth.verify_csrf(
        session["token"],
        session["csrf"]
    )


def test_invalid_csrf(auth):

    user = auth.register("researcher", PASSWORD)
    session = auth.create_session(user["id"])

    assert not auth.verify_csrf(
        session["token"],
        "invalid"
    )


def test_session_tokens_are_hashed(auth):

    user = auth.register("researcher", PASSWORD)
    session = auth.create_session(user["id"])

    with auth.connect() as connection:

        row = connection.execute(
            "SELECT * FROM sessions"
        ).fetchone()

    assert row["token_hash"] != session["token"]
    assert row["csrf_hash"] != session["csrf"]


def test_rate_limiting():

    limiter = RateLimiter(limit=2, window=60)

    assert limiter.allow("user")
    assert limiter.allow("user")
    assert not limiter.allow("user")


def test_independent_rate_limits():

    limiter = RateLimiter(limit=1)

    assert limiter.allow("user-a")
    assert not limiter.allow("user-a")
    assert limiter.allow("user-b")


def test_research_owner_isolation(tmp_path, auth):

    first = auth.register("first-user", PASSWORD)
    second = auth.register("second-user", PASSWORD)

    memory = ResearchMemory(tmp_path / "research.db")

    memory.save({
        "run_id": "private-run",
        "topic": "Private research",
        "complete": True
    }, owner=first["id"])

    assert memory.get(
        "private-run",
        owner=first["id"]
    )

    assert memory.get(
        "private-run",
        owner=second["id"]
    ) is None

    assert memory.history(
        owner=second["id"]
    ) == []

    assert not memory.delete(
        "private-run",
        owner=second["id"]
    )
