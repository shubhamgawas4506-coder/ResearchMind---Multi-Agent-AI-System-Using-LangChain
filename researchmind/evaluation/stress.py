import asyncio
import json
import statistics
import time

from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from researchmind.rag.retrieval import HybridRetriever
from researchmind.verification.citations import verify_citations
from researchmind.gateway.router import ModelGateway
from researchmind.evaluation.metrics import percentile


def retrieval_stress(size):

    documents = [
        {
            "id": f"S{i+1}",
            "title": f"Synthetic document {i+1}",
            "content": (
                f"Research record identifier{i+1} "
                "contains experimental observations, "
                "statistical measurements and analytical findings."
            )
        }
        for i in range(size)
    ]

    started = time.perf_counter()

    retriever = HybridRetriever().fit(documents)

    indexing = time.perf_counter() - started

    targets = [
        1 + i * (size - 1) // 49
        for i in range(50)
    ]

    def query(target):

        started = time.perf_counter()

        results = retriever.search(
            f"identifier{target}",
            limit=3
        )

        elapsed = (
            time.perf_counter() - started
        ) * 1000

        identifiers = [
            item["id"]
            for item in results
        ]

        return {
            "hit_at_1": bool(
                identifiers
                and identifiers[0] == f"S{target}"
            ),
            "hit_at_3": f"S{target}" in identifiers,
            "latency_ms": elapsed
        }

    started = time.perf_counter()

    with ThreadPoolExecutor(max_workers=4) as executor:

        results = list(
            executor.map(query, targets)
        )

    duration = time.perf_counter() - started

    latencies = [
        item["latency_ms"]
        for item in results
    ]

    return {
        "documents": size,
        "queries": len(results),
        "workers": 4,
        "indexing_seconds": round(indexing, 4),
        "hit_at_1": statistics.mean(
            item["hit_at_1"] for item in results
        ),
        "hit_at_3": statistics.mean(
            item["hit_at_3"] for item in results
        ),
        "median_latency_ms": round(
            statistics.median(latencies), 3
        ),
        "p95_latency_ms": round(
            percentile(latencies, 0.95), 3
        ),
        "queries_per_second": round(
            len(results) / duration, 2
        )
    }


def citation_stress():

    evidence = [
        {"id": f"S{i}"}
        for i in range(1, 101)
    ]

    correct = 0

    started = time.perf_counter()

    for i in range(1, 1001):

        valid = i % 2 == 0

        report = (
            f"Research finding [S{(i % 100) + 1}]."
            if valid else
            "Research finding [S9999]."
        )

        result = verify_citations(
            report, evidence
        )

        correct += int(
            result["passed"] == valid
        )

    return {
        "cases": 1000,
        "correct": correct,
        "accuracy": correct / 1000,
        "duration_seconds": round(
            time.perf_counter() - started, 4
        )
    }


class FailedProvider:

    async def generate(self, system, prompt):

        raise ConnectionError(
            "Simulated provider outage"
        )


class HealthyProvider:

    async def generate(self, system, prompt):

        return "Synthetic fallback response."


async def recovery_stress():

    recovered = 0

    started = time.perf_counter()

    for _ in range(20):

        gateway = ModelGateway(
            {
                "primary": FailedProvider(),
                "fallback": HealthyProvider()
            },
            primary="primary",
            max_attempts=2
        )

        result = await gateway.generate(
            "Research writer",
            "Synthetic benchmark"
        )

        recovered += int(
            result == "Synthetic fallback response."
            and gateway.attempts == 2
        )

    return {
        "simulated_outages": 20,
        "successful_recoveries": recovered,
        "recovery_rate": recovered / 20,
        "duration_seconds": round(
            time.perf_counter() - started, 4
        )
    }


async def main():

    results = {
        "dataset_type": "synthetic stress benchmark",
        "retrieval": [
            retrieval_stress(size)
            for size in [100, 1000, 5000]
        ],
        "citations": citation_stress(),
        "gateway_recovery": await recovery_stress(),
        "live_api_requests": 0
    }

    output = Path("benchmark_results")

    output.mkdir(exist_ok=True)

    destination = output / "stress_benchmark.json"

    destination.write_text(
        json.dumps(results, indent=2),
        encoding="utf-8"
    )

    print("\n=== RETRIEVAL STRESS TEST ===")

    for result in results["retrieval"]:

        print("\nDocuments:", result["documents"])
        print("Queries:", result["queries"])
        print("Concurrent workers:", result["workers"])
        print("Hit@1:", result["hit_at_1"])
        print("Hit@3:", result["hit_at_3"])
        print("Indexing seconds:", result["indexing_seconds"])
        print("P95 latency ms:", result["p95_latency_ms"])
        print("Queries/sec:", result["queries_per_second"])

    print("\n=== CITATION STRESS TEST ===")

    print(json.dumps(
        results["citations"], indent=2
    ))

    print("\n=== GATEWAY RECOVERY TEST ===")

    print(json.dumps(
        results["gateway_recovery"], indent=2
    ))

    print("\nLIVE API REQUESTS: 0")
    print("REPORT:", destination.resolve())

    assert results["citations"]["accuracy"] == 1
    assert results["gateway_recovery"]["recovery_rate"] == 1

    for result in results["retrieval"]:
        assert result["hit_at_3"] >= 0.90


if __name__ == "__main__":
    asyncio.run(main())
