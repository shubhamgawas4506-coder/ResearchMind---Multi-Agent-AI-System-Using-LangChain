import asyncio
import pytest

from researchmind.gateway.router import (
    ModelGateway,
    GatewayUnavailable
)

from researchmind.memory.sqlite_store import ResearchMemory
from researchmind.memory.mongo_store import MongoResearchMemory


class FakeProvider:

    def __init__(self, result="Response", error=None):

        self.result = result
        self.error = error
        self.calls = 0

    async def generate(self, system, prompt):

        self.calls += 1

        if self.error:
            raise self.error

        return self.result


@pytest.mark.asyncio
async def test_primary_provider():

    gateway = ModelGateway({
        "groq": FakeProvider("Primary")
    })

    assert await gateway.generate(
        "general", "test"
    ) == "Primary"


@pytest.mark.asyncio
async def test_fallback_provider():

    gateway = ModelGateway({
        "groq": FakeProvider(
            error=ConnectionError("Unavailable")
        ),
        "ollama": FakeProvider("Fallback")
    })

    assert await gateway.generate(
        "general", "test"
    ) == "Fallback"

    assert gateway.statistics()["attempts"] == 2


@pytest.mark.asyncio
async def test_task_routing():

    groq = FakeProvider("Groq")
    ollama = FakeProvider("Ollama")

    gateway = ModelGateway(
        {"groq": groq, "ollama": ollama},
        routes={"planning": "ollama"}
    )

    assert await gateway.generate(
        "You are a research planner", "test"
    ) == "Ollama"

    assert groq.calls == 0


@pytest.mark.asyncio
async def test_gateway_budget():

    gateway = ModelGateway(
        {"groq": FakeProvider()},
        max_attempts=1
    )

    await gateway.generate("test", "test")

    with pytest.raises(GatewayUnavailable):
        await gateway.generate("test", "test")


@pytest.mark.asyncio
async def test_all_providers_fail():

    gateway = ModelGateway({
        "groq": FakeProvider(
            error=ConnectionError("Unavailable")
        )
    })

    with pytest.raises(GatewayUnavailable):
        await gateway.generate("test", "test")


@pytest.mark.asyncio
async def test_empty_response_fallback():

    gateway = ModelGateway({
        "groq": FakeProvider(""),
        "ollama": FakeProvider("Valid")
    })

    assert await gateway.generate(
        "test", "test"
    ) == "Valid"


@pytest.mark.asyncio
async def test_unexpected_error_not_hidden():

    gateway = ModelGateway({
        "groq": FakeProvider(
            error=ValueError("Invalid configuration")
        )
    })

    with pytest.raises(ValueError):
        await gateway.generate("test", "test")


@pytest.mark.asyncio
async def test_gateway_metrics():

    gateway = ModelGateway({
        "groq": FakeProvider()
    })

    await gateway.generate("research writer", "test")

    metrics = gateway.statistics()

    assert metrics["successful"] == 1
    assert metrics["requests"][0]["task"] == "writing"


@pytest.fixture
def memory(tmp_path):

    return ResearchMemory(tmp_path / "research.db")


def payload(run_id="run1", topic="Machine learning"):

    return {
        "run_id": run_id,
        "topic": topic,
        "mode": "academic",
        "complete": True,
        "report": "Research findings"
    }


def test_memory_save_get(memory):

    memory.save(payload())

    assert memory.get("run1")["topic"] == "Machine learning"


def test_memory_persistence(tmp_path):

    path = tmp_path / "persistent.db"

    ResearchMemory(path).save(payload())

    assert ResearchMemory(path).get("run1")


def test_memory_history(memory):

    memory.save(payload("run1"))
    memory.save(payload("run2"))

    assert len(memory.history()) == 2


def test_memory_search(memory):

    memory.save(payload("run1", "Machine learning"))
    memory.save(payload("run2", "Cooking recipes"))

    assert len(memory.search("machine")) == 1


def test_memory_owner_isolation(memory):

    memory.save(payload(), owner="alice")

    assert memory.get("run1", owner="bob") is None
    assert memory.history(owner="bob") == []
    assert not memory.delete("run1", owner="bob")


def test_memory_update(memory):

    memory.save(payload())

    updated = payload()
    updated["report"] = "Updated report"

    memory.save(updated)

    assert len(memory.history()) == 1
    assert memory.get("run1")["report"] == "Updated report"


def test_memory_delete(memory):

    memory.save(payload())

    assert memory.delete("run1")
    assert memory.get("run1") is None


def test_memory_partial_status(memory):

    data = payload()
    data["complete"] = False

    memory.save(data)

    assert memory.history()[0]["status"] == "partial"


def test_memory_sql_injection(memory):

    memory.save(payload())

    assert memory.search("' OR 1=1 --") == []
    assert memory.get("run1")


def test_mongo_memory():

    import mongomock

    memory = MongoResearchMemory(
        client=mongomock.MongoClient()
    )

    memory.save(payload(), owner="alice")

    assert memory.get("run1", owner="alice")
    assert memory.get("run1", owner="bob") is None
    assert len(memory.search("machine", owner="alice")) == 1
    assert len(memory.history(owner="alice")) == 1
    assert memory.delete("run1", owner="alice")
