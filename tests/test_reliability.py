import pytest

from researchmind.providers.groq_provider import (
    is_rate_limit,
    retry_delay
)

from researchmind.research.review import (
    compact_evidence,
    local_review
)

from researchmind.research.workflow import ResearchWorkflow
from researchmind.core.registry import AgentRegistry, AgentSpec
from researchmind.core.orchestrator import ResearchOrchestrator
from researchmind.core.models import AgentStatus


class RateLimitError(Exception):
    status_code = 429


def test_rate_limit_detection():

    assert is_rate_limit(RateLimitError())
    assert not is_rate_limit(ValueError())


def test_retry_delay():

    class Response:
        headers = {"retry-after": "15"}

    error = RateLimitError()
    error.response = Response()

    assert retry_delay(error, 0) == 15


def test_context_compression():

    sources = [
        {
            "id": f"S{i}",
            "title": "Test",
            "url": "https://example.com",
            "content": "x" * 2000
        }
        for i in range(12)
    ]

    result = compact_evidence(sources)

    assert len(result) == 8
    assert len(result[0]["content"]) == 600


def test_unknown_citations():

    review = local_review(
        "Evidence [S1] and [S99]",
        [{"id": "S1"}]
    )

    assert "S99" in review
    assert "Invalid source identifiers" in review


def test_missing_citations():

    review = local_review(
        "Unsupported statement",
        [{"id": "S1"}]
    )

    assert "No source identifiers detected" in review


@pytest.mark.asyncio
async def test_critic_rate_limit_fallback():

    class LLM:

        async def generate(self, system, prompt):

            if "research planner" in system:
                return '["test"]'

            if "research writer" in system:
                return "Evidence [S1]."

            raise RateLimitError()

    class Search:

        async def search(self, query, limit=4):

            return [{
                "title": "Test",
                "url": "https://example.com",
                "content": "Evidence",
                "score": 0.9
            }]

    state = await ResearchWorkflow(
        LLM(), Search()
    ).run("Test topic")

    assert "LOCAL STRUCTURAL REVIEW" in state.output("critic")

    assert any(
        event["event"] == "critic_degraded"
        for event in state.events
    )


@pytest.mark.asyncio
async def test_reverse_dependency_failure():

    async def fail(state):
        raise RuntimeError("Failure")

    async def handler(state):
        return True

    registry = AgentRegistry()

    registry.register(AgentSpec("c", handler, ("b",)))
    registry.register(AgentSpec("b", handler, ("a",)))
    registry.register(AgentSpec("a", fail, retries=0))

    state = await ResearchOrchestrator(registry).run("Test")

    assert state.results["a"].status == AgentStatus.FAILED
    assert state.results["b"].status == AgentStatus.SKIPPED
    assert state.results["c"].status == AgentStatus.SKIPPED
