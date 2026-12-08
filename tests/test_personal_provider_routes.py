import base64
import json

import pytest

from fastapi.testclient import TestClient
from researchmind.api.main import create_app
from researchmind.chat import routes

PASSWORD = "Disposable-Provider-Test-Password!"
TOKEN = "synthetic-personal-provider-key-1234"


class FixtureProvider:
    model = "test-model"

    def __init__(self, calls, provider, key=None):
        self.calls = calls
        self.provider = provider
        self.key = key

    async def stream(self, messages):
        self.calls.append((self.provider, self.key))
        yield "Fixture response"


def register(app, username):
    client = TestClient(app, base_url="http://localhost")

    response = client.post("/api/auth/register", json={
        "username": username,
        "password": PASSWORD
    })

    assert response.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies["rm_csrf"]

    return client


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_PUBLIC_ACCESS", "0")
    monkeypatch.setenv("RESEARCH_SECURE_COOKIES", "0")
    monkeypatch.setenv("RESEARCH_CHAT_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_GROQ_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_GEMINI_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_ENCRYPTION_KEY",
        base64.urlsafe_b64encode(b"x" * 32).decode()
    )

    calls = []

    async def validate(provider, key):
        return key == TOKEN

    monkeypatch.setattr(routes, "validate_personal_key", validate)

    monkeypatch.setattr(
        routes,
        "create_personal_provider",
        lambda provider, key: FixtureProvider(calls, provider, key)
    )

    database = tmp_path / "personal.db"
    app = create_app(database)

    app.state.chat_gateway.providers.clear()
    app.state.chat_gateway.providers["ollama"] = FixtureProvider(
        calls, "ollama"
    )

    with register(app, "alice") as first, register(app, "bobby") as second:
        yield first, second, calls, database, app


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_personal_provider_lifecycle(workspace, provider):
    first, second, calls, database, _ = workspace
    path = "/api/chat/keys/" + provider
    model = provider + "-personal"

    assert first.get(path).json() == {"masked": None}

    saved = first.put(path, json={"key": TOKEN, "validation_consent": True})
    assert saved.status_code == 200
    assert saved.json()["masked"].endswith("1234")
    assert TOKEN not in saved.text
    assert TOKEN.encode() not in database.read_bytes()

    assert second.get(path).json() == {"masked": None}

    assert first.put(path, json={
        "key": TOKEN + "invalid", "validation_consent": True
    }).status_code == 400

    assert first.get(path).json() == saved.json()

    assert model in {
        item["id"]
        for item in first.get("/api/chat/config").json()["models"]
    }

    assert model not in {
        item["id"]
        for item in second.get("/api/chat/config").json()["models"]
    }

    payload = {
        "message": "Hello",
        "model": model,
        "consent": True, "billing_consent": True
    }

    assert second.post(
        "/api/chat/temporary", json=payload
    ).status_code == 503

    assert first.post(
        "/api/chat/temporary",
        json={**payload, "consent": False}
    ).status_code == 400

    assert not calls

    auto = first.post("/api/chat/temporary", json={
        "message": "Hello", "model": "auto"
    })

    assert auto.status_code == 200
    assert calls == [("ollama", None)]

    response = first.post("/api/chat/temporary", json=payload)

    assert response.status_code == 200
    events = [json.loads(line) for line in response.text.splitlines()]

    assert events[0]["provider"] == model
    assert events[-1]["type"] == "result"
    assert calls[-1] == (provider, TOKEN)
    assert TOKEN not in response.text

    assert second.delete(path).status_code == 200
    assert first.get(path).json() == saved.json()

    assert first.delete(path).json() == {"masked": None}

    assert first.post(
        "/api/chat/temporary", json=payload
    ).status_code == 503


def test_personal_only_never_enables_auto(workspace):
    first, _, calls, _, app = workspace

    app.state.chat_gateway.providers.clear()

    assert first.put(
        "/api/chat/keys/groq", json={"key": TOKEN, "validation_consent": True}
    ).status_code == 200

    response = first.post("/api/chat/temporary", json={
        "message": "Hello", "model": "auto", "consent": True, "billing_consent": True
    })

    assert response.status_code == 503
    assert not calls


def test_unauthenticated_key_access_rejected(workspace):
    _, _, _, _, app = workspace

    with TestClient(app, base_url="http://localhost") as client:
        for provider in ("groq", "gemini"):
            response = client.get("/api/chat/keys/" + provider)
            assert response.status_code == 401


def test_invalid_key_not_echoed(workspace):
    first, _, _, _, _ = workspace

    secret = "synthetic-secret-" * 30

    response = first.put(
        "/api/chat/keys/groq", json={"key": secret, "validation_consent": True}
    )

    assert response.status_code == 422
    assert secret not in response.text


def test_provider_removal_is_independent(workspace):
    first, _, _, _, _ = workspace

    for provider in ("groq", "gemini"):
        assert first.put(
            "/api/chat/keys/" + provider,
            json={"key": TOKEN, "validation_consent": True}
        ).status_code == 200

    assert first.delete("/api/chat/keys/groq").status_code == 200

    assert first.get("/api/chat/keys/groq").json() == {
        "masked": None
    }

    assert first.get("/api/chat/keys/gemini").json()["masked"]



@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_validation_requires_explicit_consent(workspace, provider):
    first, _, _, _, _ = workspace
    path = "/api/chat/keys/" + provider

    response = first.put(path, json={"key": TOKEN})

    assert response.status_code == 400
    assert first.get(path).json() == {"masked": None}

    response = first.put(path, json={
        "key": TOKEN,
        "validation_consent": "true"
    })

    assert response.status_code == 422


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_personal_generation_requires_billing_consent(workspace, provider):
    first, _, calls, _, _ = workspace

    assert first.put("/api/chat/keys/" + provider, json={
        "key": TOKEN,
        "validation_consent": True
    }).status_code == 200

    payload = {
        "message": "Hello",
        "model": provider + "-personal",
        "consent": True
    }

    assert first.post(
        "/api/chat/temporary", json=payload
    ).status_code == 400

    assert first.post(
        "/api/chat/temporary",
        json={**payload, "billing_consent": "true"}
    ).status_code == 422

    assert not calls


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_disabled_provider_credentials_can_be_removed(
    workspace, provider, monkeypatch
):
    first, _, _, database, _ = workspace

    path = "/api/chat/keys/" + provider

    assert first.put(path, json={
        "key": TOKEN,
        "validation_consent": True
    }).status_code == 200

    monkeypatch.setenv(
        "RESEARCH_BYOK_" + provider.upper() + "_ENABLED", "0"
    )
    monkeypatch.setenv("RESEARCH_BYOK_ENABLED", "0")

    disabled_app = create_app(database)

    with TestClient(
        disabled_app, base_url="http://localhost"
    ) as client:
        client.cookies.update(first.cookies)
        client.headers["X-CSRF-Token"] = first.cookies["rm_csrf"]

        assert client.delete(path).status_code == 200

    assert first.get(path).json() == {"masked": None}
