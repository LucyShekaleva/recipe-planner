from fastapi.testclient import TestClient

from app.main import app
from app.recipes import load_recipes

client = TestClient(app)


def test_home_page_lists_all_recipes():
    response = client.get("/")

    assert response.status_code == 200
    for recipe in load_recipes():
        assert recipe["title"] in response.text


def test_recipe_card_shows_time_and_calories():
    response = client.get("/")

    # Омлет: 10 минут, 220 ккал на порцию (data/recipes.json)
    assert "10 мин" in response.text
    assert "220 ккал на порцию" in response.text
