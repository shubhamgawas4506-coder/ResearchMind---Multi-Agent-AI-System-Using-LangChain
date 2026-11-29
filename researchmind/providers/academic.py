import httpx
import re
import xml.etree.ElementTree as ET


class ArxivProvider:

    async def search(self, query, limit=5):

        query = re.sub(r'["\\]', " ", query)[:300]

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.get(
                "https://export.arxiv.org/api/query",
                params={
                    "search_query": f'all:"{query}"',
                    "start": 0,
                    "max_results": min(limit, 10),
                    "sortBy": "relevance"
                }
            )

            response.raise_for_status()

        return self.parse(response.text)

    @staticmethod
    def parse(xml):

        ns = {
            "a": "http://www.w3.org/2005/Atom",
            "arxiv": "http://arxiv.org/schemas/atom"
        }

        root = ET.fromstring(xml)
        sources = []

        for entry in root.findall("a:entry", ns):

            sources.append({
                "provider": "arxiv",
                "title": " ".join(
                    entry.findtext("a:title", "", ns).split()
                ),
                "url": entry.findtext("a:id", "", ns),
                "content": " ".join(
                    entry.findtext("a:summary", "", ns).split()
                )[:4000],
                "published": entry.findtext("a:published", "", ns),
                "doi": entry.findtext("arxiv:doi", "", ns),
                "authors": [
                    author.findtext("a:name", "", ns)
                    for author in entry.findall("a:author", ns)
                ]
            })

        return sources


class CrossrefProvider:

    async def search(self, query, limit=5):

        async with httpx.AsyncClient(timeout=20) as client:

            response = await client.get(
                "https://api.crossref.org/works",
                params={
                    "query": query[:300],
                    "rows": min(limit, 10)
                },
                headers={
                    "User-Agent": "ResearchMind/2.0"
                }
            )

            response.raise_for_status()

        return self.parse(response.json())

    @staticmethod
    def parse(data):

        sources = []

        for item in data.get("message", {}).get("items", []):

            titles = item.get("title") or []
            abstract = item.get("abstract") or ""

            abstract = re.sub(
                r"<[^>]+>", " ", abstract
            )

            sources.append({
                "provider": "crossref",
                "title": titles[0] if titles else "Untitled",
                "url": item.get("URL", ""),
                "doi": item.get("DOI", ""),
                "content": " ".join(abstract.split())[:4000],
                "publication_type": item.get("type", ""),
                "citation_count": item.get("is-referenced-by-count", 0)
            })

        return sources
