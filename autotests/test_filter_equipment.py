"""Фильтр «Кухонная техника» (ТЗ 5.2, критерий приёмки №2)."""

from fastapi.testclient import TestClient

from app.main import app
from app.recipes import EQUIPMENT, filter_by_equipment
from autotests.web_ui.pages import HomePage

client = TestClient(app)


def make_recipe(title, *equipment):
    return {"title": title, "equipment": list(equipment)}


# --- Юнит-тесты функции ---

def test_recipe_shown_when_all_equipment_available():
    recipes = [make_recipe("Пирог", "духовка", "миксер")]

    result = filter_by_equipment(recipes, ["плита", "духовка", "миксер"])

    assert [r["title"] for r in result] == ["Пирог"]


def test_recipe_hidden_when_one_item_missing():
    recipes = [make_recipe("Пирог", "духовка", "миксер")]

    result = filter_by_equipment(recipes, ["духовка"])

    assert result == []


def test_recipe_without_equipment_always_shown():
    recipes = [make_recipe("Салат")]

    result = filter_by_equipment(recipes, [])

    assert [r["title"] for r in result] == ["Салат"]


# --- Главная страница ---

def test_filter_lists_all_equipment_from_spec():
    page = HomePage(client.get("/"))

    assert page.equipment_options == EQUIPMENT


def test_first_visit_shows_all_recipes_with_all_equipment_checked():
    page = HomePage(client.get("/"))

    assert page.checked_equipment == EQUIPMENT
    assert page.card_titles == ["Омлет", "Сырники", "Запечённый картофель"]
    assert page.empty_state is None


def test_no_oven_hides_oven_recipes():
    # Критерий №2: духовка не отмечена -> запечённого картофеля нет
    response = client.get("/", params={"filtered": 1, "equipment": ["плита"]})

    page = HomePage(response)
    assert page.card_titles == ["Омлет", "Сырники"]
    # Отмеченное остаётся отмеченным, снятое — снятым
    assert page.checked_equipment == ["плита"]


def test_nothing_checked_shows_empty_state():
    page = HomePage(client.get("/", params={"filtered": 1}))

    assert page.card_titles == []
    assert page.checked_equipment == []
    assert page.empty_state == "Ничего не нашлось"
