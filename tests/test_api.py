from fastapi.testclient import TestClient

from researchmind.api.main import create_app as _create_app


def create_app(db_path):

    return _create_app(
        db_path,
        auth_required=False
    )



def client(tmp_path):

    return TestClient(
        create_app(tmp_path / "api.db"),
        base_url="http://127.0.0.1:8000"
    )


def test_health(tmp_path):

    response = client(tmp_path).get("/api/health")

    assert response.status_code == 200
    assert response.json()["status"] == "healthy"


def test_home(tmp_path):

    response = client(tmp_path).get("/")

    assert response.status_code == 200
    assert "ResearchMind" in response.text


def test_demo_research(tmp_path):

    response = client(tmp_path).post(
        "/api/research",
        json={"topic": "machine learning"}
    )

    assert response.status_code == 200
    assert response.json()["demo"]
    assert response.json()["report"]
    assert not response.json()["factually_verified"]


def test_live_disabled(tmp_path, monkeypatch):

    monkeypatch.delenv(
        "RESEARCH_LIVE_ENABLED", raising=False
    )

    response = client(tmp_path).post(
        "/api/research",
        json={
            "topic": "machine learning",
            "demo": False
        }
    )

    assert response.status_code == 403


def test_invalid_mode(tmp_path):

    response = client(tmp_path).post(
        "/api/research",
        json={"topic": "research", "mode": "invalid"}
    )

    assert response.status_code == 422


def test_empty_document(tmp_path):

    response = client(tmp_path).post(
        "/api/research",
        json={"topic": "research", "mode": "document"}
    )

    assert response.status_code == 400


def test_document_demo(tmp_path):

    response = client(tmp_path).post(
        "/api/research",
        json={
            "topic": "machine learning",
            "mode": "document",
            "document_text": (
                "Machine learning models use training data "
                "to identify statistical patterns."
            )
        }
    )

    assert response.status_code == 200
    assert response.json()["sources"]


def test_history_lifecycle(tmp_path):

    api = client(tmp_path)

    data = api.post(
        "/api/research",
        json={"topic": "machine learning"}
    ).json()

    run_id = data["run_id"]

    assert len(api.get("/api/history").json()) == 1

    assert api.get(
        f"/api/history/{run_id}"
    ).status_code == 200

    assert api.delete(
        f"/api/history/{run_id}"
    ).status_code == 200

    assert api.get(
        f"/api/history/{run_id}"
    ).status_code == 404


def test_cross_origin_rejected(tmp_path):

    response = client(tmp_path).get(
        "/api/health",
        headers={"Origin": "https://untrusted.example"}
    )

    assert response.status_code == 403


def test_security_headers(tmp_path):

    response = client(tmp_path).get("/")

    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"


def test_invalid_host_rejected(tmp_path):

    response = client(tmp_path).get(
        "/api/health",
        headers={"Host": "untrusted.example"}
    )

    assert response.status_code == 403


def test_same_origin_allowed(tmp_path):

    response = client(tmp_path).get(
        "/api/health",
        headers={"Origin": "http://127.0.0.1:8000"}
    )

    assert response.status_code == 200


def test_rejected_request_security_headers(tmp_path):

    response = client(tmp_path).get(
        "/api/health",
        headers={"Origin": "https://untrusted.example"}
    )

    assert response.status_code == 403
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
