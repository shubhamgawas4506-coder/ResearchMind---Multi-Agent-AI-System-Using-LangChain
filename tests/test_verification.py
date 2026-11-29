import pytest

from researchmind.verification.citations import (
    extract_citations,
    verify_citations
)

from researchmind.verification.evidence import (
    evaluate_claim,
    evaluate_report
)

from researchmind.verification.quality import assess_quality
from researchmind.research.budget import (
    BudgetedLLM,
    BudgetExceeded
)

from researchmind.research.autonomous import (
    AutonomousResearchWorkflow
)


EVIDENCE = [{
    "id": "S1",
    "content": (
        "Machine learning models improve statistical "
        "data analysis using training examples."
    )
}]


def test_single_citation():

    assert extract_citations("Finding [S1]") == ["S1"]


def test_grouped_citations():

    assert extract_citations(
        "Finding [S1, S2]"
    ) == ["S1", "S2"]


def test_unknown_citation():

    result = verify_citations(
        "Finding [S99]", EVIDENCE
    )

    assert result["unknown"] == ["S99"]
    assert not result["passed"]


def test_missing_citation():

    assert not verify_citations(
        "No references", EVIDENCE
    )["passed"]


def test_valid_citation():

    assert verify_citations(
        "Finding [S1]", EVIDENCE
    )["passed"]


def test_uncited_claim():

    result = evaluate_claim(
        "Machine learning models improve data analysis.",
        EVIDENCE
    )

    assert result["status"] == "uncited"


def test_lexical_match():

    result = evaluate_claim(
        "Machine learning models improve data analysis [S1].",
        EVIDENCE
    )

    assert result["status"] == "lexical_match"


def test_weak_match():

    result = evaluate_claim(
        "Cooking recipes require vegetables and spices [S1].",
        EVIDENCE
    )

    assert result["status"] == "weak_evidence_match"


def test_missing_number():

    result = evaluate_claim(
        "Machine learning improves data analysis by 90% [S1].",
        EVIDENCE
    )

    assert result["status"] == "numerical_review_required"
    assert "90%" in result["missing_numbers"]


def test_quality_bounds():

    result = assess_quality(
        "Machine learning models improve data analysis [S1].",
        EVIDENCE
    )

    assert 0 <= result["score"] <= 100
    assert not result["factually_verified"]


def test_empty_report():

    result = assess_quality("", EVIDENCE)

    assert result["needs_revision"]
    assert result["score"] == 0


def test_no_semantic_verification_claim():

    result = evaluate_report(
        "Machine learning models improve data analysis [S1].",
        EVIDENCE
    )

    assert not result["semantic_verification"]


class FakeLLM:

    async def generate(self, system, prompt):

        if "research planner" in system:
            return '["machine learning"]'

        if "research writer" in system:
            return (
                "Machine learning models improve "
                "statistical data analysis by 90% [S99]."
            )

        if "report editor" in system:
            return (
                "Machine learning models improve "
                "statistical data analysis [S1]."
            )

        return "Unsupported numerical claim."


class FakeSearch:

    async def search(self, query, limit=4):

        return [{
            "title": "Machine learning research",
            "url": "https://example.com/research",
            "content": EVIDENCE[0]["content"]
        }]


@pytest.mark.asyncio
async def test_budget_enforcement():

    llm = BudgetedLLM(FakeLLM(), max_calls=1)

    await llm.generate("test", "test")

    with pytest.raises(BudgetExceeded):
        await llm.generate("test", "test")


@pytest.mark.asyncio
async def test_autonomous_revision():

    workflow = AutonomousResearchWorkflow(
        FakeLLM(),
        {"tavily": FakeSearch()}
    )

    state = await workflow.run("machine learning")

    result = state.output("reviser")

    assert result is not None
    assert result["changed"]
    assert result["revisions"] == 1
    assert "[S99]" not in result["report"]
    assert result["quality"]["citations"]["passed"]
    assert result["llm_calls"] <= 5


@pytest.mark.asyncio
async def test_revision_disabled():

    workflow = AutonomousResearchWorkflow(
        FakeLLM(),
        {"tavily": FakeSearch()},
        max_revisions=0
    )

    state = await workflow.run("machine learning")

    assert state.output("reviser")["revisions"] == 0


@pytest.mark.asyncio
async def test_revision_budget_exhausted():

    workflow = AutonomousResearchWorkflow(
        FakeLLM(),
        {"tavily": FakeSearch()},
        max_calls=3
    )

    state = await workflow.run("machine learning")

    result = state.output("reviser")

    assert result["revisions"] == 0
    assert result["llm_calls"] == 3


@pytest.mark.asyncio
async def test_budget_reset_between_runs():

    workflow = AutonomousResearchWorkflow(
        FakeLLM(),
        {"tavily": FakeSearch()}
    )

    first = await workflow.run("machine learning")
    second = await workflow.run("machine learning")

    assert first.output("reviser")["llm_calls"] == 4
    assert second.output("reviser")["llm_calls"] == 4
