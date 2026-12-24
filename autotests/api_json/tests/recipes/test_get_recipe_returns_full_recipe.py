"""GET /api/recipes/{id}."""

from autotests.api_json import api_schemas


def test_get_recipe_returns_full_recipe(client):
    response = client.get("/api/recipes/1")

    assert response.status_code == 200
    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.title == "Омлет"
    assert body.steps[0] == "Взбить яйца с молоком и солью."
    assert body.ingredients[0] == api_schemas.Ingredient(name="яйца", amount=3, unit="шт", cost=30)
