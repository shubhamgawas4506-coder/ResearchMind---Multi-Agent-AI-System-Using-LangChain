import asyncio

import httpx
import pytest

from researchmind.providers import personal
from researchmind.providers import groq_provider

TOKEN = "synthetic-personal-key-1234"


def test_groq_uses_explicit_key(monkeypatch):
    captured = {}

    def client(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setenv("GROQ_API_KEY", "synthetic-shared-key")
    monkeypatch.setattr(groq_provider, "ChatGroq", client)

    provider = personal.create_personal_provider("groq", TOKEN)

    assert captured["api_key"] == TOKEN
    assert provider.admission is None
    assert provider.model == personal.PERSONAL_MODELS["groq"]


def test_gemini_uses_explicit_key():
    provider = personal.create_personal_provider("gemini", TOKEN)

    assert provider.key == TOKEN
    assert provider.admission is None


@pytest.mark.parametrize("provider", ["groq", "gemini"])
def test_missing_key_rejected(provider):
    with pytest.raises(ValueError):
        personal.create_personal_provider(provider, "")


def test_unknown_provider_rejected():
    with pytest.raises(ValueError):
        personal.create_personal_provider("unknown", TOKEN)


@pytest.mark.parametrize("provider", ["groq", "gemini"])
@pytest.mark.parametrize("status", [200, 401, 403, 404])
def test_validation_uses_metadata_only(monkeypatch, provider, status):
    seen = []

    def handler(request):
        seen.append(request)

        if provider == "groq":
            assert request.headers["Authorization"] == "Bearer " + TOKEN
            data = {
                "data": [
                    {"id": personal.PERSONAL_MODELS["groq"]}
                ]
            }
        else:
            assert request.headers["x-goog-api-key"] == TOKEN
            data = {
                "name": "models/" + personal.PERSONAL_MODELS["gemini"],
                "supportedGenerationMethods": ["generateContent"]
            }

        return httpx.Response(status, json=data)

    original = httpx.AsyncClient

    def client(**kwargs):
        return original(
            transport=httpx.MockTransport(handler),
            **kwargs
        )

    monkeypatch.setattr(personal.httpx, "AsyncClient", client)

    result = asyncio.run(
        personal.validate_personal_key(provider, TOKEN)
    )

    assert result == (status == 200)
    assert len(seen) == 1
    assert seen[0].method == "GET"
    assert TOKEN not in str(seen[0].url)


def test_missing_model_rejected(monkeypatch):
    original = httpx.AsyncClient

    def client(**kwargs):
        return original(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200, json={"data": []}
                )
            ),
            **kwargs
        )

    monkeypatch.setattr(personal.httpx, "AsyncClient", client)

    assert not asyncio.run(
        personal.validate_personal_key("groq", TOKEN)
    )



@pytest.mark.parametrize("provider,payload", [
    ("groq", None),
    ("groq", []),
    ("groq", {"data": None}),
    ("groq", {"data": "invalid"}),
    ("gemini", None),
    ("gemini", []),
    ("gemini", {"supportedGenerationMethods": None}),
    ("gemini", {"supportedGenerationMethods": "generateContent"})
])
def test_malformed_metadata_rejected(monkeypatch, provider, payload):
    original = httpx.AsyncClient

    def client(**kwargs):
        return original(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200, json=payload
                )
            ),
            **kwargs
        )

    monkeypatch.setattr(personal.httpx, "AsyncClient", client)

    with pytest.raises(ValueError):
        asyncio.run(
            personal.validate_personal_key(provider, TOKEN)
        )
