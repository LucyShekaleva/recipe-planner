"""Страница рецепта (ТЗ, раздел 6, экран 2)."""

import pytest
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


def test_recipe_page_defaults_to_two_servings():
    # Критерий №7: картофель в источнике на 4 порции, 800 г -> по умолчанию 2 порции, 400 г
    response = client.get("/recipes/3")

    assert "Ингредиенты на 2 порции" in response.text
    assert "картофель — 400 г" in response.text


def test_recipe_page_recalculates_for_chosen_servings():
    # Критерий №6: сырники на 2 порции с 1 яйцом -> на 3 порции 2 яйца
    response = client.get("/recipes/2?servings=3")

    assert response.status_code == 200
    assert "Ингредиенты на 3 порции" in response.text
    assert "яйца — 2 шт" in response.text


@pytest.mark.parametrize("servings", [0, 21])
def test_servings_out_of_range_are_rejected(servings):
    response = client.get(f"/recipes/1?servings={servings}")

    assert response.status_code == 422


def test_home_page_links_to_recipe_page():
    response = client.get("/")

    assert 'href="/recipes/1"' in response.text
