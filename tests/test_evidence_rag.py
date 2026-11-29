import pytest
import numpy as np

from researchmind.evidence.ranking import (
    canonical_url,
    deduplicate,
    rank_sources,
    categorize
)

from researchmind.evidence.collector import EvidenceCollector
from researchmind.providers.academic import (
    ArxivProvider,
    CrossrefProvider
)

from researchmind.rag.chunking import chunk_text
from researchmind.rag.retrieval import (
    HybridRetriever,
    reciprocal_rank_fusion
)
from researchmind.rag.documents import ingest_document


def test_url_normalization():

    assert canonical_url(
        "https://example.com/a/?utm_source=x#section"
    ) == "https://example.com/a"


def test_doi_deduplication():

    sources = [
        {"url": "https://example.com/a", "doi": "10.1/test"},
        {"url": "https://example.org/b", "doi": "10.1/test"}
    ]

    assert len(deduplicate(sources)) == 1


def test_academic_category():

    assert categorize({
        "provider": "arxiv"
    }) == "academic"


def test_relevance_ranking():

    sources = [
        {
            "url": "https://example.com/a",
            "title": "Cooking",
            "content": "Food recipes"
        },
        {
            "url": "https://example.org/b",
            "title": "Machine learning",
            "content": "Machine learning algorithms"
        }
    ]

    assert rank_sources(
        "machine learning", sources
    )[0]["title"] == "Machine learning"


def test_domain_diversity():

    sources = [
        {
            "url": f"https://example.com/{i}",
            "title": "Research",
            "content": "AI"
        }
        for i in range(10)
    ]

    assert len(rank_sources("AI", sources)) == 3


def test_arxiv_parser():

    xml = """
    <feed xmlns="http://www.w3.org/2005/Atom">
      <entry>
        <id>https://arxiv.org/abs/1234</id>
        <title>Research paper</title>
        <summary>Machine learning research</summary>
        <author><name>Test Author</name></author>
      </entry>
    </feed>
    """

    result = ArxivProvider.parse(xml)

    assert len(result) == 1
    assert result[0]["authors"] == ["Test Author"]


def test_crossref_parser():

    result = CrossrefProvider.parse({
        "message": {
            "items": [{
                "title": ["Research paper"],
                "URL": "https://doi.org/10.1/test",
                "DOI": "10.1/test",
                "abstract": "<p>Evidence</p>"
            }]
        }
    })

    assert result[0]["content"] == "Evidence"


def test_chunk_overlap():

    chunks = chunk_text(
        "one two three four five six seven",
        size=4,
        overlap=2
    )

    assert chunks[0] == "one two three four"
    assert chunks[1] == "three four five six"


def test_invalid_chunk_configuration():

    with pytest.raises(ValueError):
        chunk_text("test", size=5, overlap=5)


def test_lexical_retrieval():

    retriever = HybridRetriever().fit([
        {"content": "Machine learning algorithms"},
        {"content": "Cooking recipes"}
    ])

    assert retriever.search(
        "machine learning"
    )[0]["content"] == "Machine learning algorithms"


def test_rank_fusion():

    assert reciprocal_rank_fusion([
        [1, 2, 3],
        [2, 1, 4]
    ])[0] in {1, 2}


def test_hybrid_retrieval():

    class FakeEmbedder:

        def encode(self, texts):

            return np.array([
                [1, 0] if "learning" in text else [0, 1]
                for text in texts
            ])

    retriever = HybridRetriever(
        FakeEmbedder()
    ).fit([
        {"content": "Machine learning"},
        {"content": "Cooking recipes"}
    ])

    assert retriever.search(
        "learning"
    )[0]["content"] == "Machine learning"


def test_empty_retrieval():

    assert HybridRetriever().fit([]).search("AI") == []


def test_text_ingestion(tmp_path):

    path = tmp_path / "document.txt"
    path.write_text("Research evidence about AI")

    result = ingest_document(path)

    assert result[0]["document"] == "document.txt"
    assert result[0]["page"] == 1


def test_unsupported_document(tmp_path):

    path = tmp_path / "document.exe"
    path.write_bytes(b"test")

    with pytest.raises(ValueError):
        ingest_document(path)


@pytest.mark.asyncio
async def test_multi_provider_collection():

    class FakeProvider:

        async def search(self, query, limit=4):

            return [{
                "url": "https://example.com/research",
                "title": "AI research",
                "content": "Research evidence"
            }]

    collector = EvidenceCollector({
        "tavily": FakeProvider(),
        "arxiv": FakeProvider()
    })

    result = await collector.collect(
        "AI research", ["AI"], mode="deep"
    )

    assert len(result["sources"]) == 1
    assert result["sources"][0]["id"] == "S1"


@pytest.mark.asyncio
async def test_provider_failure():

    class FailedProvider:

        async def search(self, query, limit=4):
            raise RuntimeError("Unavailable")

    collector = EvidenceCollector({
        "tavily": FailedProvider()
    })

    result = await collector.collect(
        "AI", ["AI"]
    )

    assert result["sources"] == []
    assert result["errors"] == ["RuntimeError"]
