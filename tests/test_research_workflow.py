import pytest

from researchmind.research.workflow import ResearchWorkflow
from researchmind.core.models import AgentStatus


class FakeLLM:

    async def generate(self, system, prompt):

        if "research planner" in system:
            return '["AI research", "AI systems"]'

        if "research writer" in system:
            return "Research finding supported by [S1]."

        return "Review completed."


class FakeSearch:

    async def search(self, query, limit=4):

        return [{
            "title": "Test evidence",
            "url": "https://example.com/research",
            "content": "Research evidence",
            "score": 0.9
        }]


@pytest.mark.asyncio
async def test_full_workflow():

    workflow = ResearchWorkflow(FakeLLM(), FakeSearch())

    state = await workflow.run("Artificial intelligence")

    assert all(
        result.status == AgentStatus.COMPLETED
        for result in state.results.values()
    )

    assert state.output("writer")
    assert state.output("critic")


@pytest.mark.asyncio
async def test_source_deduplication():

    workflow = ResearchWorkflow(FakeLLM(), FakeSearch())

    state = await workflow.run("AI")

    sources = state.output("collector")

    assert len(sources) == 1
    assert sources[0]["id"] == "S1"


@pytest.mark.asyncio
async def test_invalid_topic():

    workflow = ResearchWorkflow(FakeLLM(), FakeSearch())

    with pytest.raises(ValueError):
        await workflow.run("")


@pytest.mark.asyncio
async def test_empty_evidence():

    class EmptySearch:

        async def search(self, query, limit=4):
            return []

    workflow = ResearchWorkflow(FakeLLM(), EmptySearch())

    state = await workflow.run("AI")

    assert state.results["collector"].status == AgentStatus.FAILED
    assert state.results["writer"].status == AgentStatus.SKIPPED
    assert state.results["critic"].status == AgentStatus.SKIPPED


@pytest.mark.asyncio
async def test_invalid_plan_fallback():

    class InvalidPlanner(FakeLLM):

        async def generate(self, system, prompt):

            if "research planner" in system:
                return "Invalid JSON"

            return await super().generate(system, prompt)

    workflow = ResearchWorkflow(
        InvalidPlanner(),
        FakeSearch()
    )

    state = await workflow.run("AI")

    assert state.output("planner") == ["AI"]
    assert state.output("writer")
