from fastapi.testclient import TestClient
from iris.main import app
from iris.database import init_db

def test_health():
    init_db()
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["name"] == "IRIS"

def test_home():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "IRIS" in response.text
