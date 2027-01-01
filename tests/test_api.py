import re

import pytest
from fastapi.testclient import TestClient

from app.db import get_session
from app.main import app


def test_create_link(client):
    response = client.post(
        "/api/links", json={"target_url": "https://example.com/hello"}
    )

    assert response.status_code == 201
    data = response.json()
    assert re.fullmatch(r"[a-zA-Z0-9]{7}", data["code"])
    assert data["short_url"] == f"http://localhost:8080/{data['code']}"
    assert data["target_url"] == "https://example.com/hello"
    assert data["created_at"]
    assert data["expires_at"] is None


@pytest.mark.parametrize(
    "target_url",
    [
        "ftp://example.com/file",
        "javascript:alert(1)",
        "just some text",
        "http://",
        " http://example.com",
        "http://user@",
        "https://example.com/" + "a" * 2048,
    ],
)
def test_create_link_rejects_invalid_url(client, target_url):
    response = client.post("/api/links", json={"target_url": target_url})

    assert response.status_code == 422


def test_redirect_is_302_and_increments_clicks(client):
    code = client.post(
        "/api/links", json={"target_url": "https://example.com/target"}
    ).json()["code"]

    first = client.get(f"/{code}", follow_redirects=False)
    assert first.status_code == 302
    assert first.headers["location"] == "https://example.com/target"

    client.get(f"/{code}", follow_redirects=False)
    info = client.get(f"/api/links/{code}")

    assert info.status_code == 200
    data = info.json()
    assert data["code"] == code
    assert data["target_url"] == "https://example.com/target"
    assert data["click_count"] == 2
    assert data["created_at"]
    assert data["expires_at"] is None


def test_unknown_code_returns_404(client):
    assert client.get("/zzzzzzz", follow_redirects=False).status_code == 404
    assert client.get("/api/links/zzzzzzz").status_code == 404


def test_expired_link_returns_410_and_does_not_count(client):
    code = client.post(
        "/api/links",
        json={
            "target_url": "https://example.com/old",
            "expires_at": "2000-01-01T00:00:00Z",
        },
    ).json()["code"]

    response = client.get(f"/{code}", follow_redirects=False)
    assert response.status_code == 410

    info = client.get(f"/api/links/{code}").json()
    assert info["click_count"] == 0


def test_future_expiry_redirects_and_counts(client):
    response = client.post(
        "/api/links",
        json={
            "target_url": "https://example.com/future",
            "expires_at": "2999-01-01T00:00:00Z",
        },
    )
    assert response.status_code == 201
    code = response.json()["code"]

    redirect = client.get(f"/{code}", follow_redirects=False)
    assert redirect.status_code == 302
    assert redirect.headers["location"] == "https://example.com/future"

    info = client.get(f"/api/links/{code}").json()
    assert info["click_count"] == 1


def test_healthz_ok(client):
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


class _BrokenSession:
    def execute(self, *args, **kwargs):
        raise RuntimeError("database down")


def test_healthz_returns_503_when_db_unavailable():
    def _override():
        yield _BrokenSession()

    app.dependency_overrides[get_session] = _override
    try:
        with TestClient(app) as client:
            response = client.get("/healthz")
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 503
