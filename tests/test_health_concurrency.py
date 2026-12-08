import asyncio
from concurrent.futures import ThreadPoolExecutor

import pytest

from researchmind.gateway.health import ProviderHealth
from researchmind.gateway.router import ModelGateway
from researchmind.gateway.chat import ChatGateway
import httpx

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





def open_circuit(health):
    lease = health.acquire("groq")
    assert lease is not None
    assert health.failure(lease, http_error(429))


def test_stale_success_cannot_close_open_circuit():
    health = ProviderHealth(clock=Clock())
    old = health.acquire("groq")

    open_circuit(health)

    assert not health.success(old)
    assert health.acquire("groq") is None
    assert health.snapshot()["groq"]["status"] == "open"


def test_stale_release_cannot_release_recovery_probe():
    clock = Clock()
    health = ProviderHealth(clock=clock)
    old = health.acquire("groq")

    open_circuit(health)
    clock.advance(21)

    probe = health.acquire("groq")
    assert probe.probe

    assert not health.release(old)
    assert health.acquire("groq") is None
    assert health.snapshot()["groq"]["probe_active"]


def test_stale_failure_cannot_reopen_recovered_circuit():
    clock = Clock()
    health = ProviderHealth(clock=clock)
    old = health.acquire("groq")

    open_circuit(health)
    clock.advance(21)

    probe = health.acquire("groq")
    assert health.success(probe)

    assert not health.failure(old, http_error(429))
    assert health.snapshot()["groq"]["status"] == "closed"


def test_stale_failure_cannot_disrupt_active_probe():
    clock = Clock()
    health = ProviderHealth(clock=clock)
    old = health.acquire("groq")

    open_circuit(health)
    clock.advance(21)

    probe = health.acquire("groq")

    assert not health.failure(old, http_error(429))
    assert health.snapshot()["groq"]["probe_active"]
    assert health.success(probe)


def test_duplicate_completion_is_ignored():
    health = ProviderHealth()
    lease = health.acquire("groq")

    assert health.failure(lease, ConnectionError())
    assert not health.failure(lease, ConnectionError())
    assert not health.success(lease)

    assert health.snapshot()["groq"]["failures"] == 1


def test_released_lease_cannot_change_health():
    health = ProviderHealth()
    lease = health.acquire("groq")

    assert health.release(lease)
    assert not health.success(lease)
    assert not health.failure(lease, http_error(429))

    assert health.snapshot()["groq"]["status"] == "closed"


def test_old_probe_cannot_release_replacement_probe():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    open_circuit(health)
    clock.advance(21)

    old = health.acquire("groq")
    assert health.release(old)

    replacement = health.acquire("groq")

    assert replacement.identifier != old.identifier
    assert not health.release(old)
    assert health.acquire("groq") is None
    assert health.success(replacement)


def test_lease_cannot_be_used_in_another_health_instance():
    first = ProviderHealth()
    second = ProviderHealth()

    lease = first.acquire("groq")
    other = second.acquire("groq")

    assert not second.failure(lease, http_error(429))
    assert second.success(other)


def test_only_one_thread_can_acquire_recovery_probe():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    open_circuit(health)
    clock.advance(21)

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(
            lambda _: health.acquire("groq"),
            range(64)
        ))

    leases = [item for item in results if item is not None]

    assert len(leases) == 1
    assert leases[0].probe
    assert health.success(leases[0])


def test_concurrent_rate_limits_do_not_extend_stale_cooldown():
    clock = Clock()
    health = ProviderHealth(clock=clock)

    leases = [health.acquire("groq") for _ in range(32)]

    with ThreadPoolExecutor(max_workers=16) as executor:
        results = list(executor.map(
            lambda lease: health.failure(lease, http_error(429)),
            leases
        ))

    assert sum(results) == 1
    assert health.snapshot()["groq"]["retry_after"] == 20


def test_research_cancellation_releases_probe():
    async def run():
        clock = Clock()
        health = ProviderHealth(clock=clock)
        entered = asyncio.Event()

        class Waiting:
            async def generate(self, system, prompt):
                entered.set()
                await asyncio.Event().wait()

        open_circuit(health)
        clock.advance(21)

        gateway = ModelGateway(
            {"groq": Waiting()},
            health=health
        )

        task = asyncio.create_task(
            gateway.generate("system", "prompt")
        )

        await asyncio.wait_for(entered.wait(), timeout=2)

        assert health.snapshot()["groq"]["probe_active"]

        task.cancel()

        with pytest.raises(asyncio.CancelledError):
            await task

        assert not health.snapshot()["groq"]["probe_active"]
        assert health.acquire("groq").probe

    asyncio.run(run())


def test_chat_stream_closure_releases_probe():
    async def run():
        clock = Clock()
        health = ProviderHealth(clock=clock)

        class Streaming:
            async def stream(self, messages):
                yield "Partial answer"
                await asyncio.Event().wait()

        open_circuit(health)
        clock.advance(21)

        gateway = ChatGateway(
            {"groq": Streaming()},
            health=health
        )

        stream = gateway.stream("groq", [])

        assert await anext(stream) == ("groq", "Partial answer")
        assert health.snapshot()["groq"]["probe_active"]

        await stream.aclose()

        assert not health.snapshot()["groq"]["probe_active"]
        assert health.acquire("groq").probe

    asyncio.run(run())


def test_research_and_chat_stale_completion_isolated():
    async def run():
        clock = Clock()
        health = ProviderHealth(clock=clock)
        entered = asyncio.Event()
        finish = asyncio.Event()

        class Provider:
            async def generate(self, system, prompt):
                entered.set()
                await finish.wait()
                return "Older research response"

            async def stream(self, messages):
                raise http_error(429)
                yield ""

        provider = Provider()

        research = ModelGateway(
            {"groq": provider}, health=health
        )

        chat = ChatGateway(
            {"groq": provider}, health=health
        )

        task = asyncio.create_task(
            research.generate("system", "prompt")
        )

        await asyncio.wait_for(entered.wait(), timeout=2)

        from researchmind.gateway.router import GatewayUnavailable

        try:
            with pytest.raises(GatewayUnavailable):
                async for _ in chat.stream("groq", []):
                    pass

            assert health.snapshot()["groq"]["status"] == "open"
        finally:
            finish.set()
            await task

        assert health.snapshot()["groq"]["status"] == "open"

    asyncio.run(run())
