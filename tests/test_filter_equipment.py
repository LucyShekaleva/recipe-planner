"""Фильтр «Кухонная техника» (ТЗ 5.2, критерий приёмки №2)."""

from fastapi.testclient import TestClient

from app.main import app
from app.recipes import filter_by_equipment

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

def test_first_visit_shows_all_recipes_with_all_equipment_checked():
    response = client.get("/")

    assert "Омлет" in response.text
    assert "Запечённый картофель" in response.text
    assert 'value="духовка" checked' in response.text


def test_no_oven_hides_oven_recipes():
    # Критерий №2: духовка не отмечена -> запечённого картофеля нет
    response = client.get("/", params={"filtered": 1, "equipment": ["плита"]})

    assert "Омлет" in response.text
    assert "Сырники" in response.text
    assert "Запечённый картофель" not in response.text
    # Отмеченное остаётся отмеченным, снятое — снятым
    assert 'value="плита" checked' in response.text
    assert 'value="духовка" checked' not in response.text


def test_nothing_checked_shows_empty_state():
    response = client.get("/", params={"filtered": 1})

    assert "Омлет" not in response.text
    assert "Ничего не нашлось" in response.text
