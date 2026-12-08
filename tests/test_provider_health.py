
import asyncio

import httpx
import pytest

from researchmind.gateway.health import ProviderHealth
from researchmind.gateway.router import ModelGateway, GatewayUnavailable
from researchmind.gateway.chat import ChatGateway
from researchmind.gateway.admission import ProviderBudgetExhausted


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


def http_error(status):
    request = httpx.Request(
        "POST", "https://example.com/test"
    )
    response = httpx.Response(
        status,
        request=request,
        headers={"retry-after": "20"}
    )

    return httpx.HTTPStatusError(
        "Synthetic error",
        request=request,
        response=response
    )


def test_healthy_provider():
    health = ProviderHealth()
    assert health.acquire("groq")
    assert health.snapshot()["groq"]["status"] == "closed"


def test_single_transport_failure():
    health = ProviderHealth()
    health.failure(health.acquire("groq"), ConnectionError())
    assert health.acquire("groq")
    assert health.snapshot()["groq"]["failures"] == 1


def test_repeated_failures_open_circuit():
    health = ProviderHealth()

    health.failure(health.acquire("groq"), ConnectionError())
    health.failure(health.acquire("groq"), ConnectionError())

    assert not health.acquire("groq")
    assert health.snapshot()["groq"]["status"] == "open"


def test_rate_limit_immediate_cooldown():
    health = ProviderHealth(clock=Clock())
    health.failure(health.acquire("groq"), http_error(429))

    assert not health.acquire("groq")
    assert health.snapshot()["groq"]["retry_after"] == 20


def test_configuration_cooldown():
    health = ProviderHealth(clock=Clock())
    health.failure(health.acquire("groq"), http_error(401))

    assert not health.acquire("groq")
    assert health.snapshot()["groq"]["retry_after"] == 60


def test_budget_cooldown():
    health = ProviderHealth(clock=Clock())

    health.failure(
        health.acquire("groq"), ProviderBudgetExhausted("Test budget")
    )

    assert not health.acquire("groq")
    assert health.snapshot()["groq"]["retry_after"] == 60


def test_only_one_recovery_probe():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    health.failure(health.acquire("groq"), http_error(429))
    clock.advance(21)

    assert health.acquire("groq")
    assert not health.acquire("groq")
    assert health.snapshot()["groq"]["status"] == "half_open"


def test_recovery_success():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    health.failure(health.acquire("groq"), http_error(429))
    clock.advance(21)

    lease = health.acquire("groq")
    assert lease

    health.success(lease)

    assert health.acquire("groq")
    assert health.snapshot()["groq"]["failures"] == 0
    assert health.snapshot()["groq"]["status"] == "closed"


def test_recovery_failure():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    health.failure(health.acquire("groq"), http_error(429))
    clock.advance(21)

    lease = health.acquire("groq")
    assert lease

    health.failure(lease, ConnectionError())

    assert not health.acquire("groq")


def test_cancelled_probe_can_be_retried():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    health.failure(health.acquire("groq"), http_error(429))
    clock.advance(21)

    lease = health.acquire("groq")
    assert lease
    health.release(lease)

    assert health.acquire("groq")


def test_unexpected_error_not_counted():
    health = ProviderHealth()
    health.failure(health.acquire("groq"), RuntimeError("Programming error"))

    assert health.snapshot()["groq"]["failures"] == 0
    assert health.acquire("groq")


def test_provider_isolation():
    health = ProviderHealth()
    health.failure(health.acquire("groq"), http_error(429))

    assert not health.acquire("groq")
    assert health.acquire("gemini")


class Failed:
    async def generate(self, system, prompt):
        raise http_error(429)

    async def stream(self, messages):
        raise http_error(429)
        yield ""


class Successful:
    async def generate(self, system, prompt):
        return "Success"

    async def stream(self, messages):
        yield "Success"


def test_research_skips_unhealthy_provider():
    health = ProviderHealth()

    health.failure(health.acquire("groq"), http_error(429))

    gateway = ModelGateway(
        {
            "groq": Failed(),
            "gemini": Successful()
        },
        max_attempts=1,
        health=health
    )

    assert asyncio.run(
        gateway.generate("system", "prompt")
    ) == "Success"

    assert gateway.statistics()["attempts"] == 1


def test_shared_chat_research_health():
    health = ProviderHealth()

    providers = {
        "groq": Failed(),
        "gemini": Successful()
    }

    research = ModelGateway(
        providers, health=health
    )

    chat = ChatGateway(
        providers, health=health
    )

    async def run():
        assert await research.generate(
            "system", "prompt"
        ) == "Success"

        return [
            item async for item in chat.stream("auto", [])
        ]

    assert asyncio.run(run()) == [
        ("gemini", "Success")
    ]

    assert not health.acquire("groq")


def test_explicit_model_respects_open_circuit():
    health = ProviderHealth()
    health.failure(health.acquire("groq"), http_error(429))

    chat = ChatGateway(
        {"groq": Failed(), "gemini": Successful()},
        health=health
    )

    async def run():
        return [
            item async for item in chat.stream("groq", [])
        ]

    with pytest.raises(GatewayUnavailable):
        asyncio.run(run())


def test_personal_gateway_health_isolated():
    shared = ProviderHealth()

    first = ChatGateway(
        {"openrouter-personal": Failed()}
    )

    second = ChatGateway(
        {"openrouter-personal": Successful()}
    )

    first.health.failure(
        first.health.acquire("openrouter-personal"), http_error(401)
    )

    assert not first.health.acquire("openrouter-personal")
    assert second.health.acquire("openrouter-personal")
    assert shared.acquire("openrouter")
