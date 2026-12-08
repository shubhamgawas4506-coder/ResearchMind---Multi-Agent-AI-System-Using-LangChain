
import asyncio
from types import SimpleNamespace

import httpx
import pytest

from researchmind.gateway.router import ModelGateway, GatewayUnavailable
from researchmind.gateway.admission import ProviderBudgetExhausted
from researchmind.providers.openrouter import OpenRouterProvider
from researchmind.providers.response import InvalidModelResponse
from researchmind.api import service


class SuccessfulProvider:
    async def generate(self, system, prompt):
        return "Fallback response"


class ExhaustedProvider:
    async def generate(self, system, prompt):
        raise ProviderBudgetExhausted("Budget exhausted")


class NetworkFailure:
    async def generate(self, system, prompt):
        raise httpx.ConnectError("Network unavailable")


@pytest.mark.parametrize("primary", [
    ExhaustedProvider(),
    NetworkFailure()
])
def test_recoverable_provider_fallback(primary):
    gateway = ModelGateway({
        "groq": primary,
        "openrouter": SuccessfulProvider()
    }, max_attempts=2)

    assert asyncio.run(
        gateway.generate("research writer", "test")
    ) == "Fallback response"

    stats = gateway.statistics()
    assert stats["attempts"] == 2
    assert stats["failed"] == 1
    assert stats["successful"] == 1


def test_fallback_respects_attempt_budget():
    gateway = ModelGateway({
        "groq": ExhaustedProvider(),
        "openrouter": SuccessfulProvider()
    }, max_attempts=1)

    with pytest.raises(GatewayUnavailable):
        asyncio.run(gateway.generate("system", "prompt"))


def test_openrouter_generate(monkeypatch):
    provider = OpenRouterProvider("test-only-key")

    async def stream(messages):
        assert messages[0]["role"] == "system"
        assert messages[1]["role"] == "user"
        yield "Research "
        yield "response"

    monkeypatch.setattr(provider, "stream", stream)

    assert asyncio.run(
        provider.generate("system", "prompt")
    ) == "Research response"


def test_openrouter_empty_response(monkeypatch):
    provider = OpenRouterProvider("test-only-key")

    async def stream(messages):
        yield " "

    monkeypatch.setattr(provider, "stream", stream)

    with pytest.raises(InvalidModelResponse):
        asyncio.run(provider.generate("system", "prompt"))


@pytest.mark.parametrize("enabled,confirmed,expected", [
    ("0", "1", False),
    ("1", "0", False),
    ("1", "1", True)
])
def test_research_fallback_configuration(
    monkeypatch, enabled, confirmed, expected, tmp_path
):
    monkeypatch.setenv("RESEARCH_OPENROUTER_ENABLED", "1")
    monkeypatch.setenv(
        "RESEARCH_OPENROUTER_RESEARCH_FALLBACK", enabled
    )
    monkeypatch.setenv(
        "RESEARCH_SHARED_FREE_KEYS_CONFIRMED", confirmed
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-key")

    monkeypatch.setattr(
        service, "GroqProvider",
        lambda **kwargs: SuccessfulProvider()
    )

    document = tmp_path / "research.txt"
    document.write_text(
        "Synthetic research evidence for offline testing.",
        encoding="utf-8"
    )

    admission = object()
    options = SimpleNamespace(
        demo=False,
        provider="groq",
        mode="document",
        documents=[document],
        max_calls=5,
        max_revisions=1,
        provider_admission=admission
    )

    _, gateway = service.create_workflow(options)

    assert ("openrouter" in gateway.providers) == expected
    if expected:
        assert gateway.providers["openrouter"].admission is admission


def test_demo_does_not_use_external_fallback(monkeypatch):
    monkeypatch.setenv("RESEARCH_OPENROUTER_ENABLED", "1")
    monkeypatch.setenv(
        "RESEARCH_OPENROUTER_RESEARCH_FALLBACK", "1"
    )
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-only-key")

    options = SimpleNamespace(
        demo=True,
        provider="groq",
        mode="quick",
        documents=[],
        max_calls=5,
        max_revisions=1
    )

    _, gateway = service.create_workflow(options)
    assert list(gateway.providers) == ["groq"]
