import pytest

from researchmind.evaluation.metrics import (
    retrieval_metrics,
    percentile
)

from researchmind.evaluation.benchmark import (
    benchmark_retrieval,
    benchmark_citations,
    benchmark_claims,
    benchmark_workflow
)


def test_first_rank():

    result = retrieval_metrics(
        [{"id": "S1"}, {"id": "S2"}],
        "S1"
    )

    assert result["hit_at_1"] == 1
    assert result["reciprocal_rank"] == 1


def test_second_rank():

    result = retrieval_metrics(
        [{"id": "S1"}, {"id": "S2"}],
        "S2"
    )

    assert result["hit_at_1"] == 0
    assert result["hit_at_3"] == 1
    assert result["reciprocal_rank"] == 0.5


def test_missing_retrieval():

    result = retrieval_metrics(
        [{"id": "S1"}],
        "S99"
    )

    assert result["hit_at_1"] == 0
    assert result["hit_at_3"] == 0
    assert result["reciprocal_rank"] == 0


def test_percentile():

    assert percentile([1, 2, 3], 0.5) == 2


def test_empty_percentile():

    assert percentile([], 0.95) is None


def test_invalid_percentile():

    with pytest.raises(ValueError):
        percentile([1, 2], 1.5)


def test_retrieval_benchmark():

    result = benchmark_retrieval()

    assert result["cases"] == 12
    assert result["hit_at_3"] >= 0.90


def test_citation_benchmark():

    result = benchmark_citations()

    assert result["accuracy"] == 1


def test_claim_benchmark():

    result = benchmark_claims()

    assert len(result["cases"]) == 3
    assert result["semantic_verification"] is False


@pytest.mark.asyncio
async def test_workflow_benchmark():

    result = await benchmark_workflow(repetitions=2)

    assert result["reports_generated"] == 2
    assert result["live_api_requests"] == 0
    assert result["report_generation_rate"] == 1
