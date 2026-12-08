
import asyncio
from types import SimpleNamespace

import httpx
import pytest

from researchmind.providers.gemini import (
    GeminiProvider, create_gemini_provider
)
from researchmind.providers.response import (
    InvalidModelResponse, TruncatedModelResponse
)
from researchmind.gateway.router import ModelGateway
from researchmind.gateway.chat import ChatGateway
from researchmind.gateway.admission import ProviderBudgetExhausted
from researchmind.api import service


def valid_response():
    return {
        "candidates": [{
            "finishReason": "STOP",
            "content": {
                "parts": [
                    {"text": "Hidden", "thought": True},
                    {"text": "Valid answer"}
                ]
            }
        }],
        "usageMetadata": {
            "promptTokenCount": 10,
            "candidatesTokenCount": 5,
            "thoughtsTokenCount": 2
        }
    }


def test_payload():
    result = GeminiProvider.payload([
        {"role": "system", "content": "Instructions"},
        {"role": "user", "content": "Question"},
        {"role": "assistant", "content": "Answer"},
        {"role": "user", "content": "Follow up"}
    ], 100)

    assert result["systemInstruction"]["parts"][0]["text"] == "Instructions"
    assert [x["role"] for x in result["contents"]] == [
        "user", "model", "user"
    ]
    assert result["generationConfig"]["maxOutputTokens"] == 100


def test_visible_text_only():
    assert GeminiProvider.extract(valid_response()) == "Valid answer"


@pytest.mark.parametrize("reason,error", [
    ("MAX_TOKENS", TruncatedModelResponse),
    ("SAFETY", InvalidModelResponse),
    ("RECITATION", InvalidModelResponse),
    (None, InvalidModelResponse)
])
def test_incomplete_response(reason, error):
    response = valid_response()
    response["candidates"][0]["finishReason"] = reason

    with pytest.raises(error):
        GeminiProvider.extract(response)


def test_missing_candidate():
    with pytest.raises(InvalidModelResponse):
        GeminiProvider.extract({})


@pytest.fixture
def enabled(monkeypatch):
    for name in [
        "RESEARCH_GEMINI_ENABLED",
        "RESEARCH_GEMINI_FREE_CONFIRMED",
        "RESEARCH_GEMINI_DATA_POLICY_CONFIRMED",
        "RESEARCH_SHARED_FREE_KEYS_CONFIRMED"
    ]:
        monkeypatch.setenv(name, "1")

    monkeypatch.setenv("GEMINI_API_KEY", "test-only-key")


@pytest.mark.parametrize("flag", [
    "RESEARCH_GEMINI_ENABLED",
    "RESEARCH_GEMINI_FREE_CONFIRMED",
    "RESEARCH_GEMINI_DATA_POLICY_CONFIRMED",
    "RESEARCH_SHARED_FREE_KEYS_CONFIRMED"
])
def test_configuration_fail_closed(enabled, monkeypatch, flag):
    monkeypatch.setenv(flag, "0")
    assert create_gemini_provider(object()) is None


def test_enabled_provider(enabled):
    admission = object()
    provider = create_gemini_provider(admission)
    assert provider.admission is admission


class Admission:
    def __init__(self):
        self.calls = []
        self.tokens = []

    async def admit(self, name):
        self.calls.append(name)
        return "test-reservation"

    async def record_tokens(self, key, input_tokens, output_tokens):
        self.tokens.append((key, input_tokens, output_tokens))


def test_http_generation(monkeypatch):
    admission = Admission()
    original_client = httpx.AsyncClient

    def handler(request):
        assert request.headers["x-goog-api-key"] == "test-only-key"
        assert "test-only-key" not in str(request.url)
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path.endswith(":generateContent")
        return httpx.Response(200, json=valid_response())

    monkeypatch.setattr(
        httpx, "AsyncClient",
        lambda **kwargs: original_client(
            transport=httpx.MockTransport(handler), **kwargs
        )
    )

    provider = GeminiProvider("test-only-key", admission)

    assert asyncio.run(
        provider.generate("system", "question")
    ) == "Valid answer"

    assert admission.calls == ["gemini"]
    assert admission.tokens == [("test-reservation", 10, 7)]


def test_budget_exhaustion_blocks_http(monkeypatch):
    class Exhausted:
        async def admit(self, provider):
            raise ProviderBudgetExhausted("Daily limit")

    def blocked(**kwargs):
        pytest.fail("HTTP must not be called after budget exhaustion")

    monkeypatch.setattr(httpx, "AsyncClient", blocked)

    provider = GeminiProvider("test-only-key", Exhausted())

    with pytest.raises(ProviderBudgetExhausted):
        asyncio.run(provider.generate("system", "question"))


def test_chat_adapter(monkeypatch):
    provider = GeminiProvider("test-only-key")

    async def complete(messages, max_tokens):
        return "Chat answer"

    monkeypatch.setattr(provider, "complete", complete)

    async def collect():
        gateway = ChatGateway({"gemini": provider})
        return [
            item async for item in gateway.stream(
                "gemini",
                [{"role": "user", "content": "Hello"}]
            )
        ]

    assert asyncio.run(collect()) == [("gemini", "Chat answer")]


@pytest.mark.parametrize("mode,expected", [
    ("academic", True),
    ("document", False)
])
def test_research_integration(
    enabled, monkeypatch, tmp_path, mode, expected
):
    monkeypatch.setenv("RESEARCH_GEMINI_RESEARCH_FALLBACK", "1")
    monkeypatch.setenv("RESEARCH_OPENROUTER_RESEARCH_FALLBACK", "0")

    monkeypatch.setattr(
        service, "GroqProvider", lambda **kwargs: object()
    )

    document = tmp_path / "sample.txt"
    document.write_text("Synthetic evidence", encoding="utf-8")

    options = SimpleNamespace(
        demo=False,
        provider="groq",
        mode=mode,
        documents=[document] if mode == "document" else [],
        max_calls=5,
        max_revisions=1,
        provider_admission=object()
    )

    _, gateway = service.create_workflow(options)
    assert ("gemini" in gateway.providers) == expected
