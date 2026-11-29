import asyncio
import json
import platform
import statistics
import time
import tracemalloc

from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from researchmind.evaluation.dataset import (
    EVIDENCE,
    RETRIEVAL_CASES,
    CITATION_CASES
)

from researchmind.evaluation.metrics import (
    retrieval_metrics,
    percentile
)

from researchmind.rag.retrieval import HybridRetriever
from researchmind.verification.citations import verify_citations
from researchmind.verification.evidence import evaluate_claim
from researchmind.api.service import execute_research


def benchmark_retrieval():

    started = time.perf_counter()

    retriever = HybridRetriever().fit(EVIDENCE)

    indexing_ms = (
        time.perf_counter() - started
    ) * 1000

    results = []
    latencies = []

    for query, expected in RETRIEVAL_CASES:

        started = time.perf_counter()

        matches = retriever.search(query, limit=3)

        latencies.append(
            (time.perf_counter() - started) * 1000
        )

        results.append(
            retrieval_metrics(matches, expected)
        )

    return {
        "cases": len(results),
        "indexing_ms": round(indexing_ms, 3),
        "hit_at_1": statistics.mean(
            item["hit_at_1"] for item in results
        ),
        "hit_at_3": statistics.mean(
            item["hit_at_3"] for item in results
        ),
        "mrr_at_3": statistics.mean(
            item["reciprocal_rank"] for item in results
        ),
        "median_latency_ms": round(
            statistics.median(latencies), 3
        ),
        "p95_latency_ms": round(
            percentile(latencies, 0.95), 3
        )
    }


def benchmark_citations():

    correct = 0
    cases = []

    for report, expected in CITATION_CASES:

        result = verify_citations(report, EVIDENCE)

        actual = result["passed"]

        correct += int(actual == expected)

        cases.append({
            "report": report,
            "expected": expected,
            "actual": actual
        })

    return {
        "cases": len(cases),
        "correct": correct,
        "accuracy": correct / len(cases),
        "details": cases
    }


def benchmark_claims():

    from researchmind.verification.evidence import evaluate_report

    cases = [
        {
            "name": "supported numerical claim",
            "report": (
                "The experiment included 200 samples "
                "and achieved 85 percent accuracy [S6]."
            )
        },
        {
            "name": "unsupported numerical claim",
            "report": (
                "The experiment included 900 samples "
                "and achieved 99 percent accuracy [S6]."
            )
        },
        {
            "name": "uncited claim",
            "report": (
                "The experiment included many samples "
                "and achieved excellent classification accuracy."
            )
        }
    ]

    return {
        "method": "heuristic claim analysis",
        "semantic_verification": False,
        "cases": [
            {
                "name": case["name"],
                "assessment": evaluate_report(
                    case["report"], EVIDENCE
                )
            }
            for case in cases
        ]
    }


async def benchmark_workflow(repetitions=5):

    latencies = []
    outcomes = []
    peaks = []

    for _ in range(repetitions):

        options = SimpleNamespace(
            topic="Machine learning",
            mode="quick",
            provider="groq",
            demo=True,
            documents=[],
            max_calls=5,
            max_revisions=1
        )

        tracemalloc.start()

        started = time.perf_counter()

        try:

            result = await execute_research(options)

            latencies.append(
                time.perf_counter() - started
            )

            _, peak = tracemalloc.get_traced_memory()

            peaks.append(peak / 1024 / 1024)

        finally:

            tracemalloc.stop()

        outcomes.append({
            "report_generated": bool(result.get("report")),
            "sources": len(result.get("sources", [])),
            "agent_events": len(result.get("events", [])),
            "complete": result.get("complete", False),
            "demo": result.get("demo", False)
        })

    return {
        "repetitions": repetitions,
        "reports_generated": sum(
            item["report_generated"]
            for item in outcomes
        ),
        "report_generation_rate": statistics.mean(
            item["report_generated"]
            for item in outcomes
        ),
        "median_latency_seconds": round(
            statistics.median(latencies), 4
        ),
        "p95_latency_seconds": round(
            percentile(latencies, 0.95), 4
        ),
        "peak_python_memory_mb": round(max(peaks), 3),
        "live_api_requests": 0,
        "outcomes": outcomes
    }


async def main():

    report = {
        "project": "ResearchMind",
        "benchmark_version": "1.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "processor": platform.processor()
        },
        "dataset_type": "synthetic offline evaluation",
        "retrieval": benchmark_retrieval(),
        "citations": benchmark_citations(),
        "claims": benchmark_claims(),
        "workflow": await benchmark_workflow(),
        "live_api_requests": 0
    }

    output = Path("benchmark_results")

    output.mkdir(exist_ok=True)

    destination = output / "offline_benchmark.json"

    destination.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    retrieval = report["retrieval"]
    citations = report["citations"]
    workflow = report["workflow"]

    print("\n=== RESEARCHMIND OFFLINE BENCHMARK ===")

    print("Retrieval cases:", retrieval["cases"])

    print(
        "Hit@1:",
        f'{retrieval["hit_at_1"]:.2%}'
    )

    print(
        "Hit@3:",
        f'{retrieval["hit_at_3"]:.2%}'
    )

    print(
        "MRR@3:",
        round(retrieval["mrr_at_3"], 4)
    )

    print(
        "Retrieval P95:",
        retrieval["p95_latency_ms"],
        "ms"
    )

    print(
        "Citation accuracy:",
        f'{citations["accuracy"]:.2%}'
    )

    print(
        "Workflow report generation:",
        f'{workflow["report_generation_rate"]:.2%}'
    )

    print(
        "Workflow median latency:",
        workflow["median_latency_seconds"],
        "seconds"
    )

    print(
        "Peak traced Python memory:",
        workflow["peak_python_memory_mb"],
        "MB"
    )

    print("LIVE API REQUESTS: 0")
    print("BENCHMARK REPORT:", destination.resolve())

    if citations["accuracy"] != 1:
        raise SystemExit("Citation benchmark failed")

    if retrieval["hit_at_3"] < 0.90:
        raise SystemExit("Retrieval benchmark below target")

    if workflow["report_generation_rate"] != 1:
        raise SystemExit("Workflow benchmark failed")


if __name__ == "__main__":
    asyncio.run(main())
