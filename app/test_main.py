import pytest
from fastapi.testclient import TestClient

from main import app

VALID = "test-value-only"


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_KEY", VALID)
    return TestClient(app)


def test_health_is_public(client):
    assert client.get("/health").status_code == 200


def test_root_without_key_is_unauthorized(client):
    assert client.get("/").status_code == 401


def test_root_with_wrong_key_is_unauthorized(client):
    assert client.get("/", headers={"X-API-Key": "wrong"}).status_code == 401


def test_root_with_valid_key_is_ok(client):
    response = client.get("/", headers={"X-API-Key": VALID})
    assert response.status_code == 200
    assert response.json() == {"app": "devsecops-lab"}


def test_fails_closed_when_key_is_not_configured(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    client = TestClient(app)
    assert client.get("/", headers={"X-API-Key": ""}).status_code == 401
    assert client.get("/", headers={"X-API-Key": "anything"}).status_code == 401


def test_interactive_docs_are_disabled(client):
    assert client.get("/docs").status_code == 404
    assert client.get("/openapi.json").status_code == 404
