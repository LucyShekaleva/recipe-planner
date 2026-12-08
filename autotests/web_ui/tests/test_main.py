"""Главная страница: карточки рецептов (ТЗ, раздел 6, экран 1)."""

from fastapi.testclient import TestClient

from app.main import app
from app.recipes import load_recipes
from autotests.web_ui.pages import HomePage, RecipePage

client = TestClient(app)


def test_home_page_lists_all_recipes_in_order():
    response = client.get("/")

    assert response.status_code == 200
    page = HomePage(response)
    assert page.card_titles == [recipe["title"] for recipe in load_recipes()]


def test_recipe_card_shows_time_and_calories():
    page = HomePage(client.get("/"))

    omelet = page.cards[0]
    assert omelet["title"] == "Омлет"
    assert omelet["meta"] == "10 мин · 220 ккал на порцию"


def test_recipe_cards_link_to_recipe_pages():
    page = HomePage(client.get("/"))

    assert [card["link"] for card in page.cards] == [
        "/recipes/1", "/recipes/2", "/recipes/3",
    ]


def test_every_card_link_opens_that_recipe():
    """Переходим по каждой ссылке и проверяем, что открылся тот же рецепт."""
    for card in HomePage(client.get("/")).cards:
        recipe_page = RecipePage(client.get(card["link"]))
        assert recipe_page.heading == card["title"]
