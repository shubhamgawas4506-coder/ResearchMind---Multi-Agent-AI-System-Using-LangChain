import re

from researchmind.verification.citations import extract_citations
from researchmind.verification.claims import extract_claims


STOP_WORDS = {
    "the", "and", "for", "with", "that", "this",
    "from", "are", "was", "were", "have", "has",
    "can", "could", "should", "would", "will",
    "into", "than", "their", "which", "been",
    "also", "such", "more", "most"
}


def terms(text):

    text = re.sub(
        r"\bS\d+\b", "", text,
        flags=re.IGNORECASE
    )

    return {
        word
        for word in re.findall(
            r"\b[a-zA-Z]{3,}\b",
            text.lower()
        )
        if word not in STOP_WORDS
    }


def numbers(text):

    text = re.sub(r"\bS\d+\b", "", text)

    return set(
        re.findall(
            r"(?<!\w)\d+(?:[.,]\d+)*(?:%)?",
            text
        )
    )


def evaluate_claim(claim, evidence):

    citations = extract_citations(claim)

    selected = [
        source
        for source in evidence
        if source.get("id") in citations
    ]

    if not citations:

        return {
            "claim": claim,
            "status": "uncited",
            "overlap": 0.0,
            "missing_numbers": []
        }

    if not selected:

        return {
            "claim": claim,
            "status": "unknown_citation",
            "overlap": 0.0,
            "missing_numbers": []
        }

    content = " ".join(
        source.get("content", "")
        for source in selected
    )

    claim_terms = terms(claim)

    overlap = len(
        claim_terms & terms(content)
    ) / max(len(claim_terms), 1)

    missing_numbers = sorted(
        numbers(claim) - numbers(content)
    )

    if missing_numbers:
        status = "numerical_review_required"

    elif overlap < 0.25:
        status = "weak_evidence_match"

    else:
        status = "lexical_match"

    return {
        "claim": claim,
        "status": status,
        "overlap": round(overlap, 4),
        "missing_numbers": missing_numbers
    }


def evaluate_report(report, evidence):

    claims = extract_claims(report)

    findings = [
        evaluate_claim(claim, evidence)
        for claim in claims
    ]

    matched = sum(
        item["status"] == "lexical_match"
        for item in findings
    )

    coverage = matched / max(len(findings), 1)

    return {
        "claims_analyzed": len(findings),
        "lexically_matched": matched,
        "coverage": round(coverage, 4),
        "findings": findings,
        "method": "heuristic_lexical_review",
        "semantic_verification": False
    }
