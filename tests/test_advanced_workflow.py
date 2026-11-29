import pytest
import json

from researchmind.research.advanced import AdvancedResearchWorkflow


class FakeLLM:

    async def generate(self, system, prompt):

        if "research planner" in system:
            return '["machine learning"]'

        if "research writer" in system:

            data = json.loads(prompt)

            assert data["evidence"]

            return (
                "Research finding "
                f"[{data['evidence'][0]['id']}]."
            )

        return "Review completed."


class FakeProvider:

    def __init__(self, name):
        self.name = name
        self.calls = 0

    async def search(self, query, limit=4):

        self.calls += 1

        return [{
            "title": "Machine learning research",
            "url": f"https://{self.name}.example.com/paper",
            "content": "Machine learning improves data analysis."
        }]


@pytest.mark.asyncio
async def test_advanced_quick():

    tavily = FakeProvider("tavily")
    arxiv = FakeProvider("arxiv")

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        {"tavily": tavily, "arxiv": arxiv}
    ).run("machine learning")

    assert state.output("writer")
    assert state.output("critic")
    assert state.output("retriever")
    assert tavily.calls == 1
    assert arxiv.calls == 0


@pytest.mark.asyncio
async def test_advanced_deep():

    providers = {
        name: FakeProvider(name)
        for name in ["tavily", "arxiv", "crossref"]
    }

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        providers,
        mode="deep"
    ).run("machine learning")

    assert len(state.output("collector")) == 3
    assert all(p.calls == 1 for p in providers.values())


@pytest.mark.asyncio
async def test_advanced_academic():

    providers = {
        name: FakeProvider(name)
        for name in ["tavily", "arxiv", "crossref"]
    }

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        providers,
        mode="academic"
    ).run("machine learning")

    assert state.output("writer")
    assert providers["tavily"].calls == 0
    assert providers["arxiv"].calls == 1
    assert providers["crossref"].calls == 1


@pytest.mark.asyncio
async def test_document_only(tmp_path):

    path = tmp_path / "research.txt"

    path.write_text(
        "Machine learning uses statistical models."
    )

    provider = FakeProvider("tavily")

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        {"tavily": provider},
        mode="document",
        documents=[path]
    ).run("machine learning")

    assert provider.calls == 0
    assert state.output("writer")
    assert state.output("collector")[0]["page"] == 1


def test_document_mode_requires_file():

    with pytest.raises(ValueError):
        AdvancedResearchWorkflow(
            FakeLLM(), {}, mode="document"
        )


def test_invalid_mode():

    with pytest.raises(ValueError):
        AdvancedResearchWorkflow(
            FakeLLM(), {}, mode="invalid"
        )


@pytest.mark.asyncio
async def test_citation_identity():

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        {"tavily": FakeProvider("tavily")}
    ).run("machine learning")

    valid = {
        source["id"]
        for source in state.output("collector")
    }

    assert all(
        item["id"] in valid
        for item in state.output("retriever")
    )


@pytest.mark.asyncio
async def test_partial_provider_failure():

    class FailedProvider:

        async def search(self, query, limit=4):
            raise RuntimeError("Unavailable")

    state = await AdvancedResearchWorkflow(
        FakeLLM(),
        {
            "tavily": FakeProvider("tavily"),
            "arxiv": FailedProvider()
        },
        mode="deep"
    ).run("machine learning")

    assert state.output("writer")

    assert any(
        event["event"] == "provider_degraded"
        for event in state.events
    )


def test_context_budget():

    workflow = AdvancedResearchWorkflow(
        FakeLLM(), {}
    )

    sources = [{
        "id": f"S{i}",
        "title": "Machine learning",
        "url": "https://example.com",
        "content": "machine learning " * 500
    } for i in range(30)]

    context = workflow.select_context(
        "machine learning", sources
    )

    assert len(context) <= 10

    assert sum(
        len(json.dumps(item, ensure_ascii=False))
        for item in context
    ) <= 9000
