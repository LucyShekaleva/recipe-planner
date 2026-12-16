"""GET /api/recipes."""

from autotests.api_json import api_schemas


def test_list_total_matches_number_of_items(client):
    body = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json())

    assert body.total == len(body.items)
