from pathlib import Path
from mcp.server.fastmcp import FastMCP

from researchmind.memory.sqlite_store import ResearchMemory
from researchmind.mcp.tools import ResearchTools


ROOT = Path(__file__).resolve().parents[2]

server = FastMCP("ResearchMind")


def get_tools():

    return ResearchTools(
        ResearchMemory(ROOT / "data/researchmind.db")
    )


@server.tool()
def search_research_history(query: str) -> list:
    """Search previously saved local research topics."""
    return get_tools().search_history(query)


@server.tool()
def get_research_report(run_id: str) -> dict:
    """Retrieve a saved local research report."""
    return get_tools().get_report(run_id)


@server.tool()
def check_report_citations(
    report: str,
    evidence: list[dict]
) -> dict:
    """Check whether cited identifiers exist."""
    return get_tools().check_citations(report, evidence)


@server.tool()
def assess_research_quality(
    report: str,
    evidence: list[dict]
) -> dict:
    """Calculate heuristic evidence coverage."""
    return get_tools().assess_report(report, evidence)


@server.tool()
def retrieve_relevant_evidence(
    query: str,
    evidence: list[dict]
) -> list:
    """Retrieve relevant supplied evidence."""
    return get_tools().retrieve_evidence(query, evidence)


if __name__ == "__main__":
    server.run(transport="stdio")
