"""JSON API рецептов: GET /api/recipes и GET /api/recipes/{id}.

Каждый тест проверяет три вещи:
1. статус-код;
2. что ответ — JSON нужной формы (схема из autotests/api_json/api_schemas.py);
3. сами значения.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from autotests.api_json import api_schemas

client = TestClient(app)


# ---------- GET /api/recipes ----------


def test_list_returns_all_recipes():
    response = client.get("/api/recipes")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = api_schemas.RecipeList.model_validate(response.json())
    assert body.total == 3
    assert [recipe.title for recipe in body.items] == [
        "Омлет", "Сырники", "Запечённый картофель",
    ]


def test_list_total_matches_number_of_items():
    body = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json())

    assert body.total == len(body.items)


def test_list_card_values():
    body = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json())
    omelet = body.items[0]

    assert omelet.id == 1
    assert omelet.ready_in_minutes == 10
    assert omelet.calories_per_serving == 220
    assert omelet.equipment == ["плита"]
    assert omelet.diets == ["вегетарианское"]


@pytest.mark.parametrize(
    "equipment, expected_titles",
    [
        (["плита"], ["Омлет", "Сырники"]),
        (["духовка"], ["Запечённый картофель"]),
        (["плита", "духовка"], ["Омлет", "Сырники", "Запечённый картофель"]),
        (["блендер"], []),
    ],
)
def test_list_filtered_by_equipment(equipment, expected_titles):
    # httpx сам превратит список в ?equipment=плита&equipment=духовка
    response = client.get("/api/recipes", params={"equipment": equipment})

    assert response.status_code == 200
    body = api_schemas.RecipeList.model_validate(response.json())
    assert [recipe.title for recipe in body.items] == expected_titles
    assert body.total == len(expected_titles)


# ---------- GET /api/recipes/{id} ----------


def test_get_recipe_returns_full_recipe():
    response = client.get("/api/recipes/1")

    assert response.status_code == 200
    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.title == "Омлет"
    assert body.steps[0] == "Взбить яйца с молоком и солью."
    assert body.ingredients[0] == api_schemas.Ingredient(name="яйца", amount=3, unit="шт")


def test_get_recipe_defaults_to_two_servings():
    # Картофель в источнике на 4 порции, 800 г -> по умолчанию 2 порции, 400 г
    body = api_schemas.RecipeDetail.model_validate(client.get("/api/recipes/3").json())

    assert body.servings == 2
    assert body.source_servings == 4
    assert body.ingredients[0].name == "картофель"
    assert body.ingredients[0].amount == 400


def test_get_recipe_recalculates_for_chosen_servings():
    # Сырники на 2 порции с 1 яйцом -> на 3 порции 2 яйца (округление вверх)
    response = client.get("/api/recipes/2", params={"servings": 3})

    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.servings == 3
    eggs = next(item for item in body.ingredients if item.name == "яйца")
    assert eggs.amount == 2


def test_list_and_detail_agree():
    """Карточка в списке и полный рецепт говорят об одном и том же."""
    cards = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json()).items

    for card in cards:
        detail = api_schemas.RecipeDetail.model_validate(
            client.get(f"/api/recipes/{card.id}").json()
        )
        assert detail.title == card.title
        assert detail.ready_in_minutes == card.ready_in_minutes
        assert detail.calories_per_serving == card.calories_per_serving


# ---------- Ошибки ----------


def test_unknown_recipe_returns_404():
    response = client.get("/api/recipes/999")

    assert response.status_code == 404
    body = api_schemas.Error.model_validate(response.json())
    assert body.detail == "Рецепт не найден"


@pytest.mark.parametrize(
    "url",
    [
        "/api/recipes/1?servings=0",    # меньше минимума
        "/api/recipes/1?servings=21",   # больше максимума
        "/api/recipes/1?servings=abc",  # не число
        "/api/recipes/abc",             # id не число
    ],
)
def test_invalid_request_returns_422(url):
    response = client.get(url)

    assert response.status_code == 422
    api_schemas.ValidationError.model_validate(response.json())
