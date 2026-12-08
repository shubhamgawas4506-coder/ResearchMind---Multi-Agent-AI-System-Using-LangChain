import base64
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from researchmind.api.main import create_app
from researchmind.gateway.chat import ChatGateway
from researchmind.gateway.router import GatewayUnavailable
from researchmind.providers.openrouter import OpenRouterProvider


BASE = "/api/chat/conversations"
PASSWORD = "Disposable-Assistant-Password-2026!"


class FixtureModel:
    model = "test-only"

    def __init__(self):
        self.calls = []

    async def stream(self, messages):
        self.calls.append(messages)
        yield "Fixture "
        yield "**answer**"


def register(app, username):
    client = TestClient(app, base_url="http://localhost")
    response = client.post("/api/auth/register", json={"username": username, "password": PASSWORD})
    assert response.status_code == 200
    client.headers["X-CSRF-Token"] = client.cookies["rm_csrf"]
    return client


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_PUBLIC_ACCESS", "0")
    monkeypatch.setenv("RESEARCH_SECURE_COOKIES", "0")
    app = create_app(tmp_path / "chat.db")
    model = FixtureModel()
    app.state.chat_gateway.providers["ollama"] = model
    with register(app, "alice") as first, register(app, "bobby") as second:
        yield first, second, model, app


def complete(client, conversation, message="", **options):
    result = client.post(f"{BASE}/{conversation['id']}/generate", json={
        "revision": conversation["revision"], "message": message, **options
    })
    assert result.status_code == 200
    events = [json.loads(line) for line in result.text.splitlines()]
    assert events[0] == {"type": "model", "provider": "ollama"}
    assert "".join(event["text"] for event in events if event["type"] == "delta") == "Fixture **answer**"
    return events[-1]["conversation"]


def test_conversation_lifecycle_and_owner_isolation(workspace):
    first, second, model, _ = workspace
    conversation = first.post(BASE).json()
    conversation = complete(first, conversation, "First question")
    conversation = complete(first, conversation, "Second question")
    path = f"{BASE}/{conversation['id']}"
    assert conversation["title"] == "First question"
    assert [row["role"] for row in model.calls[-1]] == ["system", "user", "assistant", "user"]
    assert second.get(path).status_code == 404
    assert second.get(path + "/export").status_code == 404
    assert second.delete(path).status_code == 404
    assert second.post(path + "/generate", json={
        "revision": conversation["revision"], "message": "leak"
    }).status_code == 404
    assert second.get(BASE, params={"query": "Second"}).json() == []

    assert first.get(BASE, params={"query": "Fixture **answer**"}).json()[0]["id"] == conversation["id"]
    export = first.get(path + "/export")
    assert export.headers["content-disposition"].startswith("attachment;")
    assert export.json() == conversation

    archived = first.patch(path, json={
        "revision": conversation["revision"], "title": "New title", "archived": True
    }).json()
    assert archived["archived"]
    assert archived["title"] == "New title"
    assert first.get(BASE).json() == []
    assert first.get(BASE, params={"archived": "true"}).json()[0]["id"] == conversation["id"]
    assert first.post(path + "/generate", json={
        "revision": archived["revision"], "message": "Unavailable"
    }).status_code == 409
    assert first.patch(path, json={"revision": 0, "title": "Stale change"}).status_code == 409
    assert first.delete(path).json() == {"deleted": True}


def test_branch_edit_and_regenerate_keep_original(workspace):
    first, _, _, _ = workspace
    original = complete(first, first.post(BASE).json(), "Initial question")
    branched = first.post(f"{BASE}/{original['id']}/branch", json={"through": 2}).json()
    assert branched["id"] != original["id"]
    assert branched["messages"] == original["messages"]
    edited = complete(first, branched, "Updated question", action="edit", index=0)
    rerun = complete(first, edited, action="regenerate")
    assert len(rerun["messages"]) == 2
    assert rerun["messages"][0]["content"] == "Updated question"
    assert first.get(f"{BASE}/{original['id']}").json() == original


def test_temporary_conversations_are_not_stored(workspace):
    first, _, model, _ = workspace
    response = first.post("/api/chat/temporary", json={
        "message": "Follow-up", "history": [
            {"role": "user", "content": "Private first turn"},
            {"role": "assistant", "content": "Prior response"}
        ]
    })
    assert response.status_code == 200
    assert json.loads(response.text.splitlines()[-1])["messages"][-1]["content"] == "Fixture **answer**"
    assert model.calls[-1][1]["content"] == "Private first turn"
    assert first.get(BASE).json() == []


def test_external_models_require_consent(workspace):
    first, _, model, app = workspace
    app.state.chat_gateway.providers["groq"] = model
    result = first.post("/api/chat/temporary", json={"message": "Hello", "model": "auto"})
    assert result.status_code == 400
    assert not model.calls
    result = first.post("/api/chat/temporary", json={"message": "Hello", "model": "ollama"})
    assert result.status_code == 200


def test_validation_errors_do_not_echo_submitted_secrets(workspace):
    first, _, _, _ = workspace
    secret = "private-value" * 20
    response = first.post("/api/auth/login", json={"username": "alice", "password": secret})
    assert response.status_code == 422
    assert secret not in response.text
    assert "password" in response.text


def test_personal_memory_is_opt_in_isolated_and_excluded_from_temporary_chat(workspace):
    first, second, model, _ = workspace
    path = "/api/chat/memory"
    note = "ResearchMind is my active portfolio project"
    assert first.get(path).json() == {"enabled": False, "revision": 0, "notes": []}
    saved = first.put(path, json={"revision": 0, "enabled": True, "notes": [note, note.lower()]})
    assert saved.json()["notes"] == [note]
    assert second.get(path).json()["notes"] == []
    conversation = complete(first, first.post(BASE).json(), "Help with my ResearchMind project")
    assert note in model.calls[-1][0]["content"]
    assert first.get(path + "/export").json() == saved.json()
    assert first.post("/api/chat/temporary", json={"message": "Help with ResearchMind"}).status_code == 200
    assert note not in model.calls[-1][0]["content"]
    assert first.put(path, json={"revision": 0, "enabled": False, "notes": []}).status_code == 409
    assert first.put(path, json={"revision": 1, "enabled": False, "notes": []}).status_code == 200
    complete(first, conversation, "More on ResearchMind")
    assert note not in model.calls[-1][0]["content"]


def test_personal_openrouter_key_is_encrypted_explicit_and_owner_scoped(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_CHAT_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_ENABLED", "1")
    monkeypatch.setenv("RESEARCH_BYOK_ENCRYPTION_KEY", base64.urlsafe_b64encode(b"t" * 32).decode())
    monkeypatch.setenv("RESEARCH_OPENROUTER_ENABLED", "0")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    key = "sk-or-v1-test-do-not-use-abcd"
    invoked = []

    async def validate(provider):
        return provider.key == key

    async def stream(provider, messages):
        invoked.append(provider.key)
        yield "Personal response"

    monkeypatch.setattr(OpenRouterProvider, "validate", validate)
    monkeypatch.setattr(OpenRouterProvider, "stream", stream)
    database = tmp_path / "byok.db"
    app = create_app(database)
    fixture = FixtureModel()
    app.state.chat_gateway.providers["ollama"] = fixture
    path = "/api/chat/keys/openrouter"

    with register(app, "alice") as first, register(app, "bobby") as second:
        result = first.put(path, json={"key": key, "validation_consent": True})
        assert result.json() == {"masked": "••••abcd"}
        assert key.encode() not in database.read_bytes()
        assert second.get(path).json() == {"masked": None}
        assert first.put(path, json={"key": key + "x", "validation_consent": True}).status_code == 400
        assert first.get(path).json() == {"masked": "••••abcd"}
        payload = {"message": "Hello", "model": "openrouter-personal", "consent": True}
        assert second.post("/api/chat/temporary", json=payload).status_code == 503
        assert first.post("/api/chat/temporary", json={**payload, "consent": False}).status_code == 400
        assert first.post("/api/chat/temporary", json={"message": "Hello", "model": "auto"}).status_code == 200
        assert not invoked
        answer = first.post("/api/chat/temporary", json=payload)
        assert json.loads(answer.text.splitlines()[-1])["messages"][-1]["content"] == "Personal response"
        assert invoked == [key]
        assert first.delete(path).json() == {"masked": None}
        assert first.post("/api/chat/temporary", json=payload).status_code == 503


@pytest.mark.asyncio
async def test_auto_fallback_only_before_visible_text():
    class Limit:
        async def stream(self, messages):
            response = httpx.Response(429, headers={"Retry-After": "5"}, request=httpx.Request("POST", "https://example.test"))
            response.raise_for_status()
            yield ""

    class Interrupted:
        async def stream(self, messages):
            yield "Partial answer"
            raise TimeoutError

    fallback = FixtureModel()
    gateway = ChatGateway({"groq": Limit(), "openrouter": fallback})
    assert [chunk async for chunk in gateway.stream("auto", [])] == [
        ("openrouter", "Fixture "), ("openrouter", "**answer**")
    ]
    health = gateway.health.snapshot()["groq"]
    assert health["status"] == "open"
    assert health["last_failure"] == "rate_limit"
    assert health["retry_after"] > 0
    assert not gateway.health.acquire("groq")

    gateway = ChatGateway({"groq": Interrupted(), "openrouter": fallback})
    stream = gateway.stream("auto", [])
    assert await anext(stream) == ("groq", "Partial answer")
    with pytest.raises(GatewayUnavailable):
        await anext(stream)
    assert len(fallback.calls) == 1
