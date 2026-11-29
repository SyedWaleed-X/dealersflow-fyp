import pytest
from fastapi.testclient import TestClient

from backend.core.config import Settings, get_settings
from backend.main import app


@pytest.fixture
def client():
    def settings_for_test():
        # port 9 = discard; nothing listens there, so Ollama shows as unreachable
        return Settings(
            _env_file=None,
            model_mode="local",
            ollama_url="http://127.0.0.1:9",
            gemini_api_key="secret-xyz",
            database_url="postgresql+asyncpg://postgres:db-secret@127.0.0.1:9/nope",
        )

    app.dependency_overrides[get_settings] = settings_for_test
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["model_mode"] == "local"


def test_config_endpoint_hides_secrets(client):
    r = client.get("/api/system/config")
    assert r.status_code == 200
    assert "secret-xyz" not in r.text
    assert r.json()["llm"]["provider"] == "ollama"


def test_cors_allows_any_localhost_port(client):
    r = client.get("/health", headers={"Origin": "http://localhost:3002"})
    assert r.headers["access-control-allow-origin"] == "http://localhost:3002"


def test_cors_blocks_other_origins(client):
    r = client.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_dependencies_reports_unreachable_ollama(client):
    r = client.get("/api/system/dependencies")
    assert r.status_code == 200
    assert r.json()["ollama"]["reachable"] is False


def test_database_endpoint_reports_unreachable_and_hides_password(client):
    r = client.get("/api/system/database")
    assert r.status_code == 200
    assert r.json()["reachable"] is False
    assert "db-secret" not in r.text
