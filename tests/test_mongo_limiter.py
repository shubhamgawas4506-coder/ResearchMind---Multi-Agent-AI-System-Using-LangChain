import mongomock

from concurrent.futures import ThreadPoolExecutor
from researchmind.auth.mongo_limiter import MongoRateLimiter


def test_persistent_rate_limit():
    collection = mongomock.MongoClient().test.limits

    first = MongoRateLimiter(collection, "login", 2, 3600)
    assert first.allow("alice")
    assert first.allow("alice")

    restarted = MongoRateLimiter(collection, "login", 2, 3600)
    assert not restarted.allow("alice")


def test_user_isolation():
    collection = mongomock.MongoClient().test.limits
    limiter = MongoRateLimiter(collection, "research", 1, 3600)

    assert limiter.allow("alice")
    assert not limiter.allow("alice")
    assert limiter.allow("bob")


def test_namespace_isolation():
    collection = mongomock.MongoClient().test.limits

    login = MongoRateLimiter(collection, "login", 1, 3600)
    research = MongoRateLimiter(collection, "research", 1, 3600)

    assert login.allow("alice")
    assert research.allow("alice")


def test_concurrent_rate_limit():
    collection = mongomock.MongoClient().test.limits
    limiter = MongoRateLimiter(collection, "login", 5, 3600)

    with ThreadPoolExecutor(max_workers=10) as pool:
        results = list(pool.map(
            limiter.allow, ["alice"] * 30
        ))

    assert sum(results) == 5


def test_window_reset(monkeypatch):
    collection = mongomock.MongoClient().test.limits

    import time

    now = time.time()
    monkeypatch.setattr(
        "researchmind.auth.mongo_limiter.time.time",
        lambda: now
    )

    limiter = MongoRateLimiter(collection, "login", 1, 60)

    assert limiter.allow("alice")
    assert not limiter.allow("alice")

    now += 61

    assert limiter.allow("alice")
