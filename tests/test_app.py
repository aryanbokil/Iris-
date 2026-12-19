import asyncio

from fastapi.testclient import TestClient

from iris.main import app, execute_globe_tool
from iris.database import init_db


def test_health():
    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        assert response.json()["name"] == "IRIS"
        assert response.json()["globe_websocket"] == "ws://localhost:8765"


def test_home():
    with TestClient(app) as client:
        response = client.get("/")
        assert response.status_code == 200
        assert "IRIS" in response.text


def test_fly_to_broadcasts_exact_payload(monkeypatch):
    captured = {}

    async def fake_broadcast(payload):
        captured.update(payload)
        return 1

    monkeypatch.setattr("iris.main.broadcast_globe_action", fake_broadcast)
    result = asyncio.run(execute_globe_tool(
        "fly_to", {"lat": 19.0760, "lon": 72.8777, "label": "Mumbai"}
    ))

    assert result["ok"] is True
    assert result["connected_browsers"] == 1
    assert captured == {
        "action": "fly_to",
        "lat": 19.0760,
        "lon": 72.8777,
        "label": "Mumbai",
    }


def test_theme_and_layer_validation(monkeypatch):
    async def fake_broadcast(payload):
        return 1

    monkeypatch.setattr("iris.main.broadcast_globe_action", fake_broadcast)

    invalid_theme = asyncio.run(execute_globe_tool("set_theme", {"theme": "venom"}))
    invalid_layer = asyncio.run(execute_globe_tool(
        "toggle_layer", {"layer": "satellites", "visible": True}
    ))
    valid_theme = asyncio.run(execute_globe_tool("set_theme", {"theme": "spiderman"}))
    valid_layer = asyncio.run(execute_globe_tool(
        "toggle_layer", {"layer": "flights", "visible": True}
    ))

    assert invalid_theme["ok"] is False
    assert invalid_layer["ok"] is False
    assert valid_theme["broadcast"] == {"action": "set_theme", "theme": "spiderman"}
    assert valid_layer["broadcast"] == {
        "action": "toggle_layer", "layer": "flights", "visible": True
    }
