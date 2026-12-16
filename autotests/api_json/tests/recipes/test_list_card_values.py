"""GET /api/recipes."""

from autotests.api_json import api_schemas


def test_list_card_values(client):
    body = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json())
    omelet = body.items[0]

    assert omelet.id == 1
    assert omelet.ready_in_minutes == 10
    assert omelet.calories_per_serving == 220
    assert omelet.equipment == ["плита"]
    assert omelet.diets == ["вегетарианское"]
