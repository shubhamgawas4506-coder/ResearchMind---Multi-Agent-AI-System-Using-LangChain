import pytest

from researchmind.api.policy import PublicPolicy


def test_registration_disabled(monkeypatch):

    monkeypatch.setenv("RESEARCH_PUBLIC_REGISTRATION", "0")

    assert not PublicPolicy().registration


def test_registration_enabled(monkeypatch):

    monkeypatch.setenv("RESEARCH_PUBLIC_REGISTRATION", "1")

    assert PublicPolicy().registration


def test_live_default_denied(monkeypatch):
    monkeypatch.setenv("RESEARCH_LIVE_PUBLIC", "0")

    monkeypatch.setenv("RESEARCH_LIVE_USERS", "")

    assert not PublicPolicy().live_allowed("test-user")


def test_live_allowlist(monkeypatch):
    monkeypatch.setenv("RESEARCH_LIVE_PUBLIC", "0")

    monkeypatch.setenv(
        "RESEARCH_LIVE_USERS", "alice, Bob"
    )

    policy = PublicPolicy()

    assert policy.live_allowed("alice")
    assert policy.live_allowed("bob")
    assert not policy.live_allowed("charlie")


def test_report_size(monkeypatch):

    monkeypatch.setenv(
        "RESEARCH_REPORT_MAX_BYTES", "1024"
    )

    policy = PublicPolicy()

    assert policy.report_fits({"report": "small"})
    assert not policy.report_fits({"report": "x" * 2000})


@pytest.mark.parametrize("key", [
    "RESEARCH_DEMO_GLOBAL_LIMIT",
    "RESEARCH_DEMO_USER_LIMIT",
    "RESEARCH_REPORT_LIMIT",
    "RESEARCH_REPORT_MAX_BYTES"
])
def test_invalid_policy(monkeypatch, key):

    monkeypatch.setenv(key, "0")

    with pytest.raises(RuntimeError):
        PublicPolicy()


def test_public_live_access_enabled(monkeypatch):
    monkeypatch.setenv("RESEARCH_LIVE_PUBLIC", "1")
    monkeypatch.setenv("RESEARCH_LIVE_USERS", "")

    policy = PublicPolicy()

    assert policy.live_allowed("alice")
    assert policy.live_allowed("bob")


def test_public_live_access_requires_username(monkeypatch):
    monkeypatch.setenv("RESEARCH_LIVE_PUBLIC", "1")

    policy = PublicPolicy()

    assert not policy.live_allowed(None)
    assert not policy.live_allowed("")
    assert not policy.live_allowed("   ")


def test_public_live_access_disabled(monkeypatch):
    monkeypatch.setenv("RESEARCH_LIVE_PUBLIC", "0")
    monkeypatch.setenv("RESEARCH_LIVE_USERS", "admin")

    policy = PublicPolicy()

    assert policy.live_allowed("admin")
    assert not policy.live_allowed("new-user")
