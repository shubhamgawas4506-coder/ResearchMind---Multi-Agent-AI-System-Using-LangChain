import io
import json
import pytest

from docx import Document

from researchmind.reports.exporter import generate_export
from researchmind.reports.analytics import calculate_analytics
from researchmind.memory.sqlite_store import ResearchMemory


@pytest.fixture
def report():

    return {
        "run_id": "report1",
        "topic": "Machine learning",
        "mode": "quick",
        "complete": True,
        "demo": False,
        "report": "Example research finding [S1].",
        "feedback": "Example review",
        "quality": {"score": 80},
        "sources": [{
            "id": "S1",
            "title": "Example source",
            "url": "https://example.com"
        }]
    }


def test_pdf_export(report):

    content, media = generate_export(report, "pdf")

    assert content.startswith(b"%PDF")
    assert media == "application/pdf"


def test_docx_export(report):

    content, media = generate_export(report, "docx")

    document = Document(io.BytesIO(content))

    assert any(
        "Machine learning" in p.text
        for p in document.paragraphs
    )


def test_markdown_export(report):

    content, _ = generate_export(report, "md")

    assert b"Example research finding" in content
    assert b"[S1]" in content


def test_json_export(report):

    content, _ = generate_export(report, "json")

    assert json.loads(content)["run_id"] == "report1"


def test_invalid_format(report):

    with pytest.raises(ValueError):
        generate_export(report, "invalid")


def test_demo_disclaimer(report):

    report["demo"] = True

    content, _ = generate_export(report, "md")

    assert b"synthetic evidence" in content


def test_pdf_special_characters(report):

    report["report"] = "Example <tag> & value"

    content, _ = generate_export(report, "pdf")

    assert content.startswith(b"%PDF")


def test_empty_analytics(tmp_path):

    memory = ResearchMemory(tmp_path / "empty.db")

    result = calculate_analytics(memory)

    assert result["total_records"] == 0
    assert result["average_quality"] is None


def test_analytics_excludes_demo(tmp_path, report):

    memory = ResearchMemory(tmp_path / "analytics.db")

    memory.save(report)

    memory.save({
        **report,
        "run_id": "demo1",
        "demo": True,
        "quality": {"score": 10}
    })

    result = calculate_analytics(memory)

    assert result["actual_runs"] == 1
    assert result["demo_runs"] == 1
    assert result["average_quality"] == 80


def test_partial_analytics(tmp_path, report):

    memory = ResearchMemory(tmp_path / "partial.db")

    memory.save({
        **report,
        "complete": False
    })

    result = calculate_analytics(memory)

    assert result["partial_runs"] == 1
    assert result["completion_rate"] == 0
