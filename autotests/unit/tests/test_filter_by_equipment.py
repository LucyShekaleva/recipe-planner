"""Функция filter_by_equipment: отбор рецептов по технике (ТЗ 5.2)."""

from app.recipes import filter_by_equipment


def make_recipe(title, *equipment):
    return {"title": title, "equipment": list(equipment)}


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
