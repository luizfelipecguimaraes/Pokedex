from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.main import app
from app.modules.operations import router as operations


def test_health():
    with TestClient(app) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_quando_banco_indisponivel(monkeypatch):
    def banco_indisponivel():
        raise OperationalError("SELECT 1", {}, OSError("falha de conexão simulada"))

    monkeypatch.setattr(operations, "get_engine", banco_indisponivel)
    with TestClient(app) as client:
        response = client.get("/ready")
        assert client.get("/health").status_code == 200

    assert response.status_code == 503
    assert response.json() == {"detail": "PostgreSQL indisponível"}
