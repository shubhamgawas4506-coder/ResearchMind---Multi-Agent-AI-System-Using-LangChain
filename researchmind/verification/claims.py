import re


def extract_claims(report, limit=60):

    claims = []

    for line in report.splitlines():

        line = line.strip()

        if not line or line.startswith("#"):
            continue

        if re.fullmatch(r"[\s|:\-]+", line):
            continue

        line = re.sub(
            r"^[-*]\s+|^\d+\.\s+",
            "",
            line
        )

        if line.startswith("|"):
            candidates = [line]
        else:
            candidates = re.split(
                r"(?<=[.!?])\s+(?=[A-Z])",
                line
            )

        for candidate in candidates:

            candidate = candidate.strip()

            if len(candidate.split()) < 6:
                continue

            claims.append(candidate)

            if len(claims) >= limit:
                return claims

    return claims
