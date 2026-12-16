"""GET /api/recipes/{id}."""

from autotests.api_json import api_schemas


def test_get_recipe_recalculates_for_chosen_servings(client):
    # Сырники на 2 порции с 1 яйцом -> на 3 порции 2 яйца (округление вверх)
    response = client.get("/api/recipes/2", params={"servings": 3})

    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.servings == 3
    eggs = next(item for item in body.ingredients if item.name == "яйца")
    assert eggs.amount == 2
