import re


def compact_evidence(sources, limit=8, chars=600):

    return [
        {
            "id": source["id"],
            "title": source["title"],
            "url": source["url"],
            "content": source["content"][:chars]
        }
        for source in sources[:limit]
    ]


def local_review(report, sources):

    valid = {source["id"] for source in sources}
    cited = set(re.findall(r"\bS[0-9]+\b", report))

    unknown = sorted(cited - valid)
    unused = sorted(valid - cited)

    lines = [
        "LOCAL STRUCTURAL REVIEW",
        "AI critic unavailable. Semantic verification not performed.",
        f"Available sources: {len(valid)}",
        f"Recognized cited sources: {len(cited & valid)}",
        f"Unknown source IDs: {unknown or 'None'}",
        f"Unused source IDs: {unused or 'None'}"
    ]

    if not cited:
        lines.append("WARNING: No source identifiers detected.")

    if unknown:
        lines.append("WARNING: Invalid source identifiers detected.")

    lines.append(
        "Citation existence does not establish factual accuracy."
    )

    return "\n".join(lines)
