from researchmind.verification.citations import verify_citations
from researchmind.verification.evidence import evaluate_report


def assess_quality(report, evidence):

    citations = verify_citations(report, evidence)
    claims = evaluate_report(report, evidence)

    score = round(
        40 * int(citations["passed"]) +
        60 * claims["coverage"],
        2
    )

    issues = []

    if citations["unknown"]:
        issues.append("Unknown citation identifiers")

    if not citations["has_citations"]:
        issues.append("No recognized citations")

    if not claims["claims_analyzed"]:
        issues.append("No analyzable claims")

    if claims["coverage"] < 0.6:
        issues.append("Low lexical evidence coverage")

    for finding in claims["findings"]:

        if finding["status"] == "numerical_review_required":

            issues.append(
                "Numerical claim requires review"
            )
            break

    return {
        "score": score,
        "citations": citations,
        "claims": claims,
        "issues": issues,
        "needs_revision": bool(issues),
        "factually_verified": False,
        "score_type": "heuristic_quality_score"
    }
