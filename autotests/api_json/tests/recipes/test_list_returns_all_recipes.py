"""GET /api/recipes."""

from autotests.api_json import api_schemas


def test_list_returns_all_recipes(client):
    response = client.get("/api/recipes")

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/json"
    body = api_schemas.RecipeList.model_validate(response.json())
    assert body.total == 3
    assert [recipe.title for recipe in body.items] == [
        "Омлет", "Сырники", "Запечённый картофель",
    ]
