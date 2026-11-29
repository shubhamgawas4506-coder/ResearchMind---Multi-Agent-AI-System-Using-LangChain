import asyncio
import pytest

from researchmind.core.models import AgentStatus
from researchmind.core.registry import AgentRegistry, AgentSpec
from researchmind.core.orchestrator import ResearchOrchestrator


@pytest.mark.asyncio
async def test_dependency_execution():

    async def search(state):
        return ["source-1", "source-2"]

    async def writer(state):
        return len(state.output("search"))

    registry = AgentRegistry()

    registry.register(AgentSpec("search", search))
    registry.register(
        AgentSpec("writer", writer, ("search",))
    )

    state = await ResearchOrchestrator(registry).run("AI")

    assert state.output("writer") == 2
    assert state.results["writer"].status == AgentStatus.COMPLETED


@pytest.mark.asyncio
async def test_failure_propagation():

    async def fail(state):
        raise RuntimeError("Test failure")

    async def dependent(state):
        return "should not execute"

    registry = AgentRegistry()

    registry.register(AgentSpec("search", fail, retries=0))
    registry.register(
        AgentSpec("writer", dependent, ("search",))
    )

    state = await ResearchOrchestrator(registry).run("AI")

    assert state.results["search"].status == AgentStatus.FAILED
    assert state.results["writer"].status == AgentStatus.SKIPPED


@pytest.mark.asyncio
async def test_retry_recovery():

    attempts = 0

    async def unstable(state):
        nonlocal attempts
        attempts += 1

        if attempts == 1:
            raise RuntimeError("Temporary failure")

        return "recovered"

    registry = AgentRegistry()
    registry.register(AgentSpec("search", unstable, retries=1))

    state = await ResearchOrchestrator(registry).run("AI")

    assert state.output("search") == "recovered"
    assert state.results["search"].attempts == 2


@pytest.mark.asyncio
async def test_parallel_execution():

    first_started = asyncio.Event()
    second_started = asyncio.Event()

    async def first(state):
        first_started.set()
        await second_started.wait()
        return "first"

    async def second(state):
        second_started.set()
        await first_started.wait()
        return "second"

    registry = AgentRegistry()
    registry.register(AgentSpec("first", first, timeout=2, retries=0))
    registry.register(AgentSpec("second", second, timeout=2, retries=0))

    state = await ResearchOrchestrator(
        registry,
        max_concurrency=2
    ).run("AI")

    assert state.output("first") == "first"
    assert state.output("second") == "second"


def test_circular_dependency():

    async def handler(state):
        return True

    registry = AgentRegistry()
    registry.register(AgentSpec("a", handler, ("b",)))
    registry.register(AgentSpec("b", handler, ("a",)))

    with pytest.raises(ValueError):
        ResearchOrchestrator(registry)


def test_missing_dependency():

    async def handler(state):
        return True

    registry = AgentRegistry()
    registry.register(AgentSpec("a", handler, ("missing",)))

    with pytest.raises(ValueError):
        ResearchOrchestrator(registry)


@pytest.mark.asyncio
async def test_timeout():

    async def slow(state):
        await asyncio.sleep(2)

    registry = AgentRegistry()

    registry.register(
        AgentSpec("slow", slow, retries=0, timeout=0.05)
    )

    state = await ResearchOrchestrator(registry).run("AI")

    assert state.results["slow"].status == AgentStatus.FAILED
    assert state.results["slow"].error == "TimeoutError"


@pytest.mark.asyncio
async def test_event_logging():

    async def handler(state):
        return "done"

    registry = AgentRegistry()
    registry.register(AgentSpec("test", handler))

    state = await ResearchOrchestrator(registry).run("AI")

    events = [event["event"] for event in state.events]

    assert "research_started" in events
    assert "agent_started" in events
    assert "agent_completed" in events
    assert "research_finished" in events
