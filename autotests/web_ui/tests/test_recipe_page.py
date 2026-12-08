"""Страница рецепта (ТЗ, раздел 6, экран 2)."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from autotests.web_ui.pages import RecipePage

client = TestClient(app)


def test_recipe_page_shows_ingredients_equipment_and_steps():
    response = client.get("/recipes/1")  # Омлет

    assert response.status_code == 200
    page = RecipePage(response)
    assert page.title == "Омлет — Подбор рецептов"
    assert page.heading == "Омлет"
    assert page.meta == "10 мин · 220 ккал на порцию"
    assert page.ingredients == ["яйца — 3 шт", "молоко — 100 мл", "соль — 2 г"]
    assert page.equipment == "плита"
    assert page.steps == [
        "Взбить яйца с молоком и солью.",
        "Вылить на разогретую сковороду, накрыть крышкой.",
        "Готовить на слабом огне 5–7 минут.",
    ]


def test_recipe_page_has_link_back_to_list():
    page = RecipePage(client.get("/recipes/1"))

    assert page.back_link == "/"


def test_unknown_recipe_returns_404():
    response = client.get("/recipes/999")

    assert response.status_code == 404


def test_recipe_page_defaults_to_two_servings():
    # Критерий №7: картофель в источнике на 4 порции, 800 г -> по умолчанию 2 порции, 400 г
    page = RecipePage(client.get("/recipes/3"))

    assert page.servings_input == {"value": "2", "min": "1", "max": "20"}
    assert page.ingredients_title == "Ингредиенты на 2 порции"
    assert page.ingredients == ["картофель — 400 г", "масло растительное — 20 мл", "соль — 4 г"]


def test_recipe_page_recalculates_for_chosen_servings():
    # Критерий №6: сырники на 2 порции с 1 яйцом -> на 3 порции 2 яйца
    response = client.get("/recipes/2", params={"servings": 3})

    assert response.status_code == 200
    page = RecipePage(response)
    assert page.servings_input["value"] == "3"  # поле помнит выбранное число
    assert page.ingredients_title == "Ингредиенты на 3 порции"
    assert page.ingredients == [
        "творог — 600 г",
        "яйца — 2 шт",
        "мука пшеничная — 90 г",
        "сахар — 12 г",
        "масло растительное — 30 мл",
    ]


@pytest.mark.parametrize(
    "servings, expected_title",
    [
        (1, "Ингредиенты на 1 порцию"),
        (2, "Ингредиенты на 2 порции"),
        (5, "Ингредиенты на 5 порций"),
        (11, "Ингредиенты на 11 порций"),
        (20, "Ингредиенты на 20 порций"),
    ],
)
def test_ingredients_title_agrees_with_number(servings, expected_title):
    page = RecipePage(client.get("/recipes/1", params={"servings": servings}))

    assert page.ingredients_title == expected_title


@pytest.mark.parametrize("servings", [0, 21])
def test_servings_out_of_range_are_rejected(servings):
    response = client.get(f"/recipes/1?servings={servings}")

    assert response.status_code == 422
