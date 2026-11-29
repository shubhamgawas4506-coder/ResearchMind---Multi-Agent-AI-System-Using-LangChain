import json
import pytest

from fastapi.testclient import TestClient
from researchmind.api.main import create_app


PASSWORD = "Research-Password-123"


@pytest.fixture
def app(tmp_path, monkeypatch):

    monkeypatch.setenv("RESEARCH_LIVE_ENABLED", "0")
    monkeypatch.setenv("RESEARCH_SECURE_COOKIES", "0")

    return create_app(tmp_path / "auth_api.db")


@pytest.fixture
def client(app):

    with TestClient(
        app,
        base_url="http://127.0.0.1:8000"
    ) as client:

        yield client


def register(client, username="researcher"):

    response = client.post(
        "/api/auth/register",
        json={
            "username": username,
            "password": PASSWORD
        }
    )

    assert response.status_code == 200

    return response


def csrf(client):

    return {
        "X-CSRF-Token": client.cookies.get("rm_csrf")
    }


def research(client):

    response = client.post(
        "/api/research",
        json={
            "topic": "Machine learning",
            "demo": True
        },
        headers=csrf(client)
    )

    assert response.status_code == 200

    return response.json()


def test_guest_redirect(client):

    response = client.get(
        "/",
        follow_redirects=False
    )

    assert response.status_code == 303
    assert response.headers["location"] == "/login"


def test_guest_history_denied(client):

    assert client.get("/api/history").status_code == 401


def test_guest_research_denied(client):

    assert client.post(
        "/api/research",
        json={"topic": "Machine learning"}
    ).status_code == 401


def test_registration_cookie(client):

    response = register(client)

    assert client.cookies.get("rm_session")
    assert client.cookies.get("rm_csrf")

    assert "httponly" in response.headers[
        "set-cookie"
    ].lower()


def test_authenticated_profile(client):

    register(client)

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["user"]["username"] == "researcher"


def test_invalid_login(client):

    response = client.post(
        "/api/auth/login",
        json={
            "username": "unknown",
            "password": PASSWORD
        }
    )

    assert response.status_code == 401


def test_csrf_required(client):

    register(client)

    response = client.post(
        "/api/research",
        json={"topic": "Machine learning"}
    )

    assert response.status_code == 403


def test_logout(client):

    register(client)

    response = client.post(
        "/api/auth/logout",
        headers=csrf(client)
    )

    assert response.status_code == 200
    assert client.get("/api/history").status_code == 401


def test_login_after_logout(client):

    register(client)

    client.post(
        "/api/auth/logout",
        headers=csrf(client)
    )

    response = client.post(
        "/api/auth/login",
        json={
            "username": "researcher",
            "password": PASSWORD
        }
    )

    assert response.status_code == 200
    assert client.get("/api/history").status_code == 200


def test_owner_isolation(client, app):

    register(client, "first-user")

    result = research(client)
    run_id = result["run_id"]

    with TestClient(
        app,
        base_url="http://127.0.0.1:8000"
    ) as other:

        register(other, "second-user")

        assert other.get("/api/history").json() == []

        assert other.get(
            f"/api/history/{run_id}"
        ).status_code == 404

        assert other.get(
            f"/api/export/{run_id}/pdf"
        ).status_code == 404

        assert other.delete(
            f"/api/history/{run_id}",
            headers=csrf(other)
        ).status_code == 404

        assert other.get(
            "/api/analytics"
        ).json()["total_records"] == 0

    assert client.get(
        f"/api/history/{run_id}"
    ).status_code == 200


def test_authenticated_stream(client):

    register(client)

    response = client.post(
        "/api/research/stream",
        json={
            "topic": "Machine learning",
            "demo": True
        },
        headers=csrf(client)
    )

    assert response.status_code == 200

    messages = [
        json.loads(line)
        for line in response.text.splitlines()
        if line.strip()
    ]

    result = messages[-1]["data"]

    assert client.get(
        f"/api/history/{result['run_id']}"
    ).status_code == 200


def test_authentication_rate_limit(client):

    for _ in range(10):

        response = client.post(
            "/api/auth/login",
            json={
                "username": "unknown",
                "password": PASSWORD
            }
        )

        assert response.status_code == 401

    response = client.post(
        "/api/auth/login",
        json={
            "username": "unknown",
            "password": PASSWORD
        }
    )

    assert response.status_code == 429


def test_cross_origin_registration(client):

    response = client.post(
        "/api/auth/register",
        json={
            "username": "researcher",
            "password": PASSWORD
        },
        headers={"Origin": "https://untrusted.example"}
    )

    assert response.status_code == 403
