"""GET /api/recipes/{id}."""

from autotests.api_json import api_schemas


def test_unknown_recipe_returns_404(client):
    response = client.get("/api/recipes/999")

    assert response.status_code == 404
    body = api_schemas.Error.model_validate(response.json())
    assert body.detail == "Рецепт не найден"
