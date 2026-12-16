"""GET /api/recipes/{id}."""

from autotests.api_json import api_schemas


def test_get_recipe_defaults_to_two_servings(client):
    # Картофель в источнике на 4 порции, 800 г -> по умолчанию 2 порции, 400 г
    body = api_schemas.RecipeDetail.model_validate(client.get("/api/recipes/3").json())

    assert body.servings == 2
    assert body.source_servings == 4
    assert body.ingredients[0].name == "картофель"
    assert body.ingredients[0].amount == 400
