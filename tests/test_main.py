from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_home_page_shows_hello():
    response = client.get("/")

    assert response.status_code == 200
    assert "Hello" in response.text
