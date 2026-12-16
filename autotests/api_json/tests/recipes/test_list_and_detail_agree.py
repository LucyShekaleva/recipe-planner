"""GET /api/recipes и GET /api/recipes/{id}."""

from autotests.api_json import api_schemas


def test_list_and_detail_agree(client):
    """Карточка в списке и полный рецепт говорят об одном и том же."""
    cards = api_schemas.RecipeList.model_validate(client.get("/api/recipes").json()).items

    for card in cards:
        detail = api_schemas.RecipeDetail.model_validate(
            client.get(f"/api/recipes/{card.id}").json()
        )
        assert detail.title == card.title
        assert detail.ready_in_minutes == card.ready_in_minutes
        assert detail.calories_per_serving == card.calories_per_serving
