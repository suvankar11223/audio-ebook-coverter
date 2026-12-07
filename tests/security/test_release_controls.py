from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app import operations


def test_readiness_fails_when_database_is_unavailable(monkeypatch):
    with TestClient(app) as client:
        monkeypatch.setattr(operations,"dependency_checks",lambda:{"database":False,"storage":True})
        assert client.get("/health/live").status_code == 200
        assert client.get("/health/ready").status_code == 503


def test_operator_diagnostics_are_not_public():
    with TestClient(app) as client:
        assert client.get("/health/dependencies").status_code==401
        assert client.get("/health/dependencies",headers={"Authorization":"Bearer wrong"}).status_code==401
        assert client.get("/health/dependencies",headers={"Authorization":"Bearer test-only-operator-token"}).status_code==200


def test_public_production_is_blocked_not_silently_exposed(monkeypatch):
    with TestClient(app) as client:
        monkeypatch.setattr(settings,"app_env","production")
        assert client.get("/health/ready").status_code==503
        assert client.get("/api/projects").status_code==503
        assert client.delete("/api/projects/someone-elses-id").status_code==503
        assert client.get("/api/v1/service-status").json()["public_release_ready"] is False
