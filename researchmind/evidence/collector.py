import asyncio

from researchmind.evidence.ranking import rank_sources


class EvidenceCollector:

    def __init__(self, providers):

        self.providers = providers
        self.semaphore = asyncio.Semaphore(3)

    async def _search(self, name, query, limit):

        async with self.semaphore:

            result = await self.providers[name].search(
                query, limit=limit
            )

            return [
                {**source, "provider": name}
                for source in result
            ]

    async def collect(self, topic, queries, mode="quick"):

        modes = {
            "quick": ("tavily",),
            "deep": ("tavily", "arxiv", "crossref"),
            "academic": ("arxiv", "crossref")
        }

        if mode not in modes:
            raise ValueError("Unknown research mode")

        tasks = []

        for name in modes[mode]:

            if name not in self.providers:
                continue

            selected_queries = (
                queries[:3] if name == "tavily"
                else [topic]
            )

            for query in selected_queries:
                tasks.append(self._search(name, query, 4))

        results = await asyncio.gather(
            *tasks,
            return_exceptions=True
        )

        sources = []
        errors = []

        for result in results:

            if isinstance(result, Exception):
                errors.append(type(result).__name__)
            else:
                sources.extend(result)

        ranked = rank_sources(topic, sources)

        for index, source in enumerate(ranked, 1):
            source["id"] = f"S{index}"

        return {
            "sources": ranked,
            "errors": errors,
            "mode": mode
        }
