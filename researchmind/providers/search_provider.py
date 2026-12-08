import os
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv
from tavily import AsyncTavilyClient

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class SearchProvider:

    def __init__(self, admission=None):
        key = os.getenv("TAVILY_API_KEY")

        if not key:
            raise RuntimeError("TAVILY_API_KEY is missing")

        self.client = AsyncTavilyClient(api_key=key)
        self.admission = admission

    async def search(self, query: str, limit: int = 4):

        if self.admission:
            await self.admission.admit("tavily")
        result = await self.client.search(
            query=query,
            max_results=min(max(limit, 1), 5),
            search_depth="basic",
            auto_parameters=False,
            timeout=20
        )

        sources = []

        for item in result.get("results", []):
            url = str(item.get("url", ""))

            try:
                parsed = urlsplit(url)

                if parsed.scheme not in ("http", "https"):
                    continue

                if not parsed.hostname:
                    continue

            except ValueError:
                continue

            sources.append({
                "title": str(item.get("title", ""))[:300],
                "url": url,
                "content": str(item.get("content", ""))[:2000],
                "score": item.get("score", 0)
            })

        return sources
