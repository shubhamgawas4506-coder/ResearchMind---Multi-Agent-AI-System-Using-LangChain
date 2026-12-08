"""Trace report claims to actual retrieved excerpts without a model call."""

from researchmind.verification.citations import extract_citations
from researchmind.verification.evidence import terms


def claim_trace(findings, context):
    evidence = {}
    for item in context:
        evidence.setdefault(item["id"], []).append(item)

    trace = []
    for finding in findings[:12]:
        claim = finding["claim"]
        claim_words = terms(claim)
        cited = list(dict.fromkeys(extract_citations(claim)))
        excerpts = []
        for source in cited:
            passages = evidence.get(source)
            if not passages:
                continue
            result = max(passages, key=lambda item: len(claim_words & terms(item["content"])))
            excerpts.append({
                "source": source,
                "page": result.get("page"),
                "excerpt": result["content"][:240]
            })
            if len(excerpts) == 3:
                break

        trace.append({
            "claim": claim[:600],
            "status": finding["status"],
            "citations": cited[:12],
            "unknown_citations": [source for source in cited if source not in evidence][:12],
            "missing_numbers": finding["missing_numbers"][:12],
            "excerpts": excerpts
        })
    return trace
