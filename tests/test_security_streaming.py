import base64
import json
import pytest

from fastapi.testclient import TestClient

from researchmind.api.main import create_app as _create_app


def create_app(db_path):

    return _create_app(
        db_path,
        auth_required=False
    )

from researchmind.api.documents import save_pdf
from researchmind.core.events import event_sink
from researchmind.core.models import ResearchState


@pytest.fixture
def client(tmp_path, monkeypatch):

    monkeypatch.setenv("RESEARCH_LIVE_ENABLED", "0")

    with TestClient(
        create_app(tmp_path / "security.db"),
        base_url="http://127.0.0.1:8000"
    ) as client:

        yield client


def test_event_publishing():

    events = []

    token = event_sink.set(events.append)

    try:

        state = ResearchState(topic="test")
        state.emit("agent_started", "planner")

        assert events[0]["agent"] == "planner"

    finally:

        event_sink.reset(token)


def test_streaming_demo(client):

    response = client.post(
        "/api/research/stream",
        json={
            "topic": "Machine learning",
            "demo": True
        }
    )

    assert response.status_code == 200

    messages = [
        json.loads(line)
        for line in response.text.splitlines()
        if line.strip()
    ]

    assert messages[0]["type"] == "event"
    assert messages[-1]["type"] == "result"
    assert messages[-1]["data"]["demo"] is True


def test_streaming_live_disabled(client):

    response = client.post(
        "/api/research/stream",
        json={
            "topic": "Machine learning",
            "demo": False
        }
    )

    assert response.status_code == 403


def test_document_consent(client):

    response = client.post(
        "/api/research",
        json={
            "topic": "Document research",
            "mode": "document",
            "provider": "groq",
            "demo": False,
            "document_text": "Example document"
        }
    )

    assert response.status_code == 400


def test_invalid_pdf(tmp_path):

    encoded = base64.b64encode(
        b"not a pdf"
    ).decode()

    with pytest.raises(ValueError):
        save_pdf(encoded, tmp_path)


def test_valid_pdf(tmp_path):

    import pymupdf

    with pymupdf.open() as document:

        page = document.new_page()

        page.insert_text(
            (50, 50),
            "Machine learning uses statistical models."
        )

        encoded = base64.b64encode(
            document.tobytes()
        ).decode()

    assert save_pdf(encoded, tmp_path).exists()


def test_request_size_limit(client):

    response = client.post(
        "/api/research",
        content=b"x" * 8_000_001,
        headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 413


def test_export_endpoints(client):

    result = client.post(
        "/api/research",
        json={
            "topic": "Machine learning",
            "demo": True
        }
    ).json()

    run_id = result["run_id"]

    for format in ["pdf", "docx", "md", "json"]:

        response = client.get(
            f"/api/export/{run_id}/{format}"
        )

        assert response.status_code == 200
        assert "attachment" in response.headers[
            "content-disposition"
        ]

    assert client.get(
        f"/api/export/{run_id}/invalid"
    ).status_code == 400


def test_analytics_endpoint(client):

    response = client.get("/api/analytics")

    assert response.status_code == 200
    assert response.json()["actual_runs"] == 0


def test_favicon_endpoint(client):

    assert client.get("/favicon.ico").status_code == 200
