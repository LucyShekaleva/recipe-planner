"""Страница рецепта (ТЗ, раздел 6, экран 2)."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_recipe_page_shows_ingredients_equipment_and_steps():
    response = client.get("/recipes/1")  # Омлет

    assert response.status_code == 200
    assert "Омлет" in response.text
    assert "яйца — 3 шт" in response.text
    assert "молоко — 100 мл" in response.text
    assert "плита" in response.text
    assert "Взбить яйца с молоком и солью." in response.text


def test_unknown_recipe_returns_404():
    response = client.get("/recipes/999")

    assert response.status_code == 404


def test_home_page_links_to_recipe_page():
    response = client.get("/")

    assert 'href="/recipes/1"' in response.text
