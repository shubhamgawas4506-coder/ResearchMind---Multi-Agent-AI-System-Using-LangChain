
import asyncio

import pytest

from researchmind.gateway.policy import task_routes
from researchmind.gateway.router import ModelGateway
from researchmind.gateway.admission import ProviderBudgetExhausted


class Provider:
    def __init__(self, name):
        self.name = name

    async def generate(self, system, prompt):
        return self.name


class Exhausted:
    async def generate(self, system, prompt):
        raise ProviderBudgetExhausted("Test limit")


@pytest.fixture
def providers():
    return {
        "groq": Provider("groq"),
        "gemini": Provider("gemini"),
        "openrouter": Provider("openrouter")
    }


@pytest.fixture(autouse=True)
def routing_environment(monkeypatch):
    monkeypatch.setenv(
        "RESEARCH_TASK_ROUTING_ENABLED", "1"
    )

    for task in [
        "PLANNING", "WRITING", "REVIEW",
        "REVISION", "GENERAL"
    ]:
        monkeypatch.delenv(
            "RESEARCH_ROUTE_" + task,
            raising=False
        )


@pytest.mark.parametrize("system,expected", [
    ("Research planner", "groq"),
    ("Research writer", "gemini"),
    ("Research reviewer", "groq"),
    ("Report editor", "gemini"),
    ("General assistant", "groq")
])
def test_task_selection(providers, system, expected):
    gateway = ModelGateway(providers)

    result = asyncio.run(
        gateway.generate(system, "Synthetic prompt")
    )

    assert result == expected


def test_disabled_routing(monkeypatch, providers):
    monkeypatch.setenv(
        "RESEARCH_TASK_ROUTING_ENABLED", "0"
    )

    gateway = ModelGateway(providers)

    assert gateway.candidates("writing")[0] == "groq"


def test_missing_provider(providers):
    del providers["gemini"]

    gateway = ModelGateway(providers)

    assert gateway.candidates("writing")[0] == "groq"
    assert "gemini" not in gateway.candidates("writing")


def test_environment_override(monkeypatch, providers):
    monkeypatch.setenv(
        "RESEARCH_ROUTE_WRITING", "openrouter"
    )

    gateway = ModelGateway(providers)

    assert gateway.candidates("writing")[0] == "openrouter"


def test_constructor_override(providers):
    gateway = ModelGateway(
        providers,
        routes={"writing": "groq"}
    )

    assert gateway.candidates("writing")[0] == "groq"


def test_invalid_provider(monkeypatch, providers):
    monkeypatch.setenv(
        "RESEARCH_ROUTE_WRITING", "unknown"
    )

    gateway = ModelGateway(providers)

    assert gateway.candidates("writing")[0] == "groq"


def test_personal_provider_not_auto_selected(
    monkeypatch, providers
):
    providers["openrouter-personal"] = Provider("personal")

    monkeypatch.setenv(
        "RESEARCH_ROUTE_WRITING", "openrouter-personal"
    )

    routes = task_routes(providers, "groq")

    assert routes["writing"] == "groq"


def test_local_primary_preserved(providers):
    providers["ollama"] = Provider("ollama")

    gateway = ModelGateway(
        providers, primary="ollama"
    )

    assert gateway.candidates("writing")[0] == "ollama"


def test_demo_provider_isolation():
    gateway = ModelGateway({
        "groq": Provider("demo")
    })

    assert gateway.candidates("writing") == ["groq"]


def test_preferred_provider_budget_fallback(providers):
    providers["gemini"] = Exhausted()

    gateway = ModelGateway(
        providers, max_attempts=2
    )

    result = asyncio.run(
        gateway.generate("Research writer", "Prompt")
    )

    assert result == "groq"

    stats = gateway.statistics()

    assert stats["attempts"] == 2
    assert stats["failed"] == 1
    assert stats["successful"] == 1

    assert stats["requests"][0]["provider"] == "gemini"
    assert stats["requests"][1]["provider"] == "groq"
    assert (
        stats["requests"][1]["preferred_provider"]
        == "gemini"
    )
