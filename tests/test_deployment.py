import mongomock
import pytest

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from researchmind.api.deployment import DeploymentConfig
from researchmind.api.quota import DailyQuota


@pytest.fixture
def collection():
    return mongomock.MongoClient().researchmind.quotas


@pytest.fixture
def public_config(monkeypatch):

    monkeypatch.setenv("RESEARCH_PUBLIC_ACCESS", "1")
    monkeypatch.setenv("RESEARCH_SECURE_COOKIES", "1")
    monkeypatch.setenv("RESEARCH_MEMORY_BACKEND", "mongodb")
    monkeypatch.setenv(
        "RESEARCH_PUBLIC_ORIGIN",
        "https://researchmind.example.com"
    )


def test_local_default(monkeypatch):

    monkeypatch.setenv("RESEARCH_PUBLIC_ACCESS", "0")

    assert not DeploymentConfig().public


def test_public_config(public_config):

    config = DeploymentConfig()

    assert config.public
    assert config.host == "researchmind.example.com"


def test_public_requires_https(public_config, monkeypatch):

    monkeypatch.setenv(
        "RESEARCH_PUBLIC_ORIGIN",
        "http://researchmind.example.com"
    )

    with pytest.raises(RuntimeError):
        DeploymentConfig()


def test_public_requires_secure_cookies(
    public_config, monkeypatch
):

    monkeypatch.setenv("RESEARCH_SECURE_COOKIES", "0")

    with pytest.raises(RuntimeError):
        DeploymentConfig()


def test_public_requires_cloud_storage(
    public_config, monkeypatch
):

    monkeypatch.setenv("RESEARCH_MEMORY_BACKEND", "sqlite")

    with pytest.raises(RuntimeError):
        DeploymentConfig()


def test_invalid_quota(monkeypatch):

    monkeypatch.setenv("RESEARCH_GLOBAL_DAILY_LIMIT", "0")

    with pytest.raises(RuntimeError):
        DeploymentConfig()


def test_user_quota(collection):

    quota = DailyQuota(collection, 20, 3)

    owner = str(uuid4())

    assert quota.reserve(owner)
    assert quota.reserve(owner)
    assert quota.reserve(owner)
    assert not quota.reserve(owner)


def test_global_quota(collection):

    quota = DailyQuota(collection, 2, 3)

    assert quota.reserve(str(uuid4()))
    assert quota.reserve(str(uuid4()))
    assert not quota.reserve(str(uuid4()))


def test_anonymous_denied(collection):

    quota = DailyQuota(collection)

    assert not quota.reserve("")
    assert not quota.reserve("local")


def test_quota_persistence(collection):

    owner = str(uuid4())

    first = DailyQuota(collection, 20, 1)
    second = DailyQuota(collection, 20, 1)

    assert first.reserve(owner)
    assert not second.reserve(owner)


def test_concurrent_global_quota(collection):

    quota = DailyQuota(collection, 10, 3)

    with ThreadPoolExecutor(max_workers=8) as executor:

        results = list(executor.map(
            quota.reserve,
            [str(uuid4()) for _ in range(50)]
        ))

    assert sum(results) == 10


def test_concurrent_user_quota(collection):

    quota = DailyQuota(collection, 100, 3)

    owner = str(uuid4())

    with ThreadPoolExecutor(max_workers=8) as executor:

        results = list(executor.map(
            quota.reserve,
            [owner] * 30
        ))

    assert sum(results) == 3
