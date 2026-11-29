import re
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode


def tokenize(text):
    return set(re.findall(r"\b\w{2,}\b", text.lower()))


def canonical_url(url):
    parsed = urlsplit(url)

    params = [
        (key, value)
        for key, value in parse_qsl(parsed.query)
        if not key.lower().startswith("utm_")
        and key.lower() not in {"fbclid", "gclid"}
    ]

    return urlunsplit((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        parsed.path.rstrip("/"),
        urlencode(sorted(params)),
        ""
    ))


def categorize(source):

    if source.get("provider") in {"arxiv", "crossref"}:
        return "academic"

    host = urlsplit(source.get("url", "")).hostname or ""

    if host.endswith((".gov", ".gov.in")):
        return "government"

    if host.endswith((".edu", ".ac.in", ".ac.uk")):
        return "educational"

    return "web"


def deduplicate(sources):

    seen_urls = set()
    seen_dois = set()
    output = []

    for source in sources:

        url = canonical_url(source.get("url", ""))
        doi = str(source.get("doi") or "").lower().strip()

        if not url:
            continue

        if url in seen_urls or (doi and doi in seen_dois):
            continue

        seen_urls.add(url)

        if doi:
            seen_dois.add(doi)

        output.append(dict(source))

    return output


def rank_sources(query, sources, limit=12, max_per_domain=3):

    query_terms = tokenize(query)
    ranked = []

    for source in deduplicate(sources):

        terms = tokenize(
            source.get("title", "") + " " +
            source.get("content", "")
        )

        relevance = len(query_terms & terms) / max(
            len(query_terms), 1
        )

        item = dict(source)
        item["category"] = categorize(item)
        item["relevance"] = round(relevance, 4)

        bonus = {
            "academic": 0.12,
            "government": 0.10,
            "educational": 0.08,
            "web": 0.0
        }[item["category"]]

        item["rank_score"] = round(relevance + bonus, 4)
        ranked.append(item)

    ranked.sort(
        key=lambda item: item["rank_score"],
        reverse=True
    )

    selected = []
    domains = {}

    for item in ranked:

        domain = urlsplit(item["url"]).hostname or ""

        if domains.get(domain, 0) >= max_per_domain:
            continue

        domains[domain] = domains.get(domain, 0) + 1
        selected.append(item)

        if len(selected) >= limit:
            break

    return selected
