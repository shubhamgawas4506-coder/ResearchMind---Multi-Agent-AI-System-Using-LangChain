from collections import Counter


def calculate_analytics(memory, owner="local"):

    history = memory.history(
        owner=owner,
        limit=100
    )

    records = []

    for item in history:

        record = memory.get(
            item["run_id"],
            owner=owner
        )

        if record:
            records.append(record)

    demo = [
        record for record in records
        if record.get("demo")
    ]

    actual = [
        record for record in records
        if not record.get("demo")
    ]

    completed = sum(
        bool(record.get("complete"))
        for record in actual
    )

    scores = []

    for record in actual:

        score = (
            record.get("quality") or {}
        ).get("score")

        if isinstance(score, (int, float)):
            scores.append(score)

    modes = Counter(
        record.get("mode", "unknown")
        for record in actual
    )

    return {
        "sample_limit": 100,
        "total_records": len(records),
        "demo_runs": len(demo),
        "actual_runs": len(actual),
        "completed_runs": completed,
        "partial_runs": len(actual) - completed,
        "completion_rate": (
            round(completed / len(actual) * 100, 2)
            if actual else None
        ),
        "average_quality": (
            round(sum(scores) / len(scores), 2)
            if scores else None
        ),
        "research_modes": dict(modes),
        "quality_is_heuristic": True
    }
