def retrieval_metrics(results, expected):

    identifiers = [
        item["id"]
        for item in results
    ]

    rank = (
        identifiers.index(expected) + 1
        if expected in identifiers else None
    )

    return {
        "hit_at_1": int(rank == 1),
        "hit_at_3": int(rank is not None and rank <= 3),
        "reciprocal_rank": 1 / rank if rank else 0
    }


def percentile(values, fraction):

    if not values:
        return None

    if not 0 <= fraction <= 1:
        raise ValueError("Invalid percentile")

    ordered = sorted(values)

    position = (len(ordered) - 1) * fraction

    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)

    weight = position - lower

    return (
        ordered[lower] * (1 - weight)
        + ordered[upper] * weight
    )
