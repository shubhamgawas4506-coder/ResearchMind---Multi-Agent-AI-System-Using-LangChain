import re


def extract_citations(text):

    identifiers = []

    for group in re.findall(r"\[([^\[\]]+)\]", text):

        if re.fullmatch(
            r"S\d+(?:\s*,\s*S\d+)*",
            group.strip()
        ):

            identifiers.extend(
                re.findall(r"\bS\d+\b", group)
            )

    return list(dict.fromkeys(identifiers))


def verify_citations(report, evidence):

    valid = {
        item["id"]
        for item in evidence
        if item.get("id")
    }

    cited = set(extract_citations(report))

    return {
        "valid": sorted(cited & valid),
        "unknown": sorted(cited - valid),
        "unused": sorted(valid - cited),
        "has_citations": bool(cited),
        "passed": bool(cited) and not (cited - valid)
    }
