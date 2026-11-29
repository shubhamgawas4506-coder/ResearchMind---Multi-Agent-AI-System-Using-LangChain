import pytest

from researchmind.mcp.tools import ResearchTools
from researchmind.memory.sqlite_store import ResearchMemory


@pytest.fixture
def tools(tmp_path):

    memory = ResearchMemory(tmp_path / "mcp.db")

    memory.save({
        "run_id": "run1",
        "topic": "Machine learning",
        "report": "Example report",
        "complete": True
    })

    return ResearchTools(memory)


def test_mcp_history(tools):

    assert len(tools.search_history("machine")) == 1


def test_mcp_report(tools):

    assert tools.get_report("run1")["found"]


def test_mcp_missing_report(tools):

    assert not tools.get_report("missing")["found"]


def test_mcp_invalid_query(tools):

    with pytest.raises(ValueError):
        tools.search_history("")


def test_mcp_citation_check(tools):

    assert tools.check_citations(
        "Finding [S1]",
        [{"id": "S1"}]
    )["passed"]


def test_mcp_unknown_citation(tools):

    assert not tools.check_citations(
        "Finding [S99]",
        [{"id": "S1"}]
    )["passed"]


def test_mcp_quality(tools):

    result = tools.assess_report(
        "Machine learning uses statistical models [S1].",
        [{
            "id": "S1",
            "content": "Machine learning uses statistical models."
        }]
    )

    assert not result["factually_verified"]


def test_mcp_retrieval(tools):

    result = tools.retrieve_evidence(
        "machine learning",
        [{
            "id": "S1",
            "content": "Machine learning models"
        }]
    )

    assert result[0]["id"] == "S1"


def test_mcp_input_limit(tools):

    with pytest.raises(ValueError):
        tools.check_citations("x" * 50001, [])


def test_mcp_server_registration():

    from researchmind.mcp.server import server

    assert server is not None
