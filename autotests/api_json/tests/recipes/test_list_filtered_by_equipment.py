"""GET /api/recipes."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "equipment, expected_titles",
    [
        (["плита"], ["Омлет", "Сырники"]),
        (["духовка"], ["Запечённый картофель"]),
        (["плита", "духовка"], ["Омлет", "Сырники", "Запечённый картофель"]),
        (["блендер"], []),
    ],
)
def test_list_filtered_by_equipment(equipment, expected_titles, client):
    # httpx сам превратит список в ?equipment=плита&equipment=духовка
    response = client.get("/api/recipes", params={"equipment": equipment})

    assert response.status_code == 200
    body = api_schemas.RecipeList.model_validate(response.json())
    assert [recipe.title for recipe in body.items] == expected_titles
    assert body.total == len(expected_titles)
