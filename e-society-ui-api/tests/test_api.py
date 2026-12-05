from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_list_themes():
    response = client.get("/api/v1/themes")
    assert response.status_code == 200
    assert set(response.json()["themes"]) == {"light", "dark"}


def test_get_component():
    response = client.get("/api/v1/components/button")
    assert response.status_code == 200
    assert response.json()["name"] == "button"


def test_unknown_component_returns_404():
    response = client.get("/api/v1/components/not-a-component")
    assert response.status_code == 404


def test_compose_page():
    response = client.post(
        "/api/v1/pages/compose",
        json={
            "title": "Security overview",
            "theme": "dark",
            "components": [
                {"name": "button", "props": {"label": "Run scan", "variant": "primary"}},
                {"name": "badge", "props": {"label": "Protected", "variant": "success"}},
            ],
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["title"] == "Security overview"
    assert data["theme"]["name"] == "dark"
    assert len(data["components"]) == 2


def test_compose_rejects_unknown_prop():
    response = client.post(
        "/api/v1/pages/compose",
        json={"components": [{"name": "button", "props": {"onclick": "alert(1)"}}]},
    )
    assert response.status_code == 400
