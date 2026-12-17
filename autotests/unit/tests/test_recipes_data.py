"""Проверки рецептов в базе (начальные данные — data/recipes.json): формат по ТЗ (раздел 4)."""

import pytest

from app import db
from app.recipes import EQUIPMENT, load_recipes

REAL_RECIPES_FILE = db.DATA_DIR / "recipes.json"

REQUIRED_FIELDS = {
    "id",
    "title",
    "servings",
    "ready_in_minutes",
    "calories_per_serving",
    "sugar_per_serving_g",
    "calories_per_100g",
    "ingredients",
    "steps",
    "equipment",
    "cooking_methods",
    "diets",
}
ALLOWED_UNITS = {"г", "мл", "шт"}  # ТЗ 4.3: только базовые единицы
ALLOWED_EQUIPMENT = set(EQUIPMENT)  # ТЗ 5.2
ALLOWED_COOKING_METHODS = {  # ТЗ 4.2 + «тушение»
    "жарка", "фритюр", "маринование", "копчение", "выпечка", "пюре", "тушение",
}
ALLOWED_DIETS = {"вегетарианское", "веган"}  # ТЗ 4.2


@pytest.fixture(autouse=True)
def real_recipes(test_database, monkeypatch):
    """Здесь проверяем настоящий файл с рецептами, а не тестовый набор."""
    monkeypatch.setattr(db, "SEED_FILE", REAL_RECIPES_FILE)


def test_file_contains_recipes():
    recipes = load_recipes()

    assert len(recipes) > 0


def test_every_recipe_has_all_fields():
    for recipe in load_recipes():
        missing = REQUIRED_FIELDS - recipe.keys()
        assert not missing, f"{recipe.get('title')}: нет полей {missing}"


def test_recipe_ids_are_unique():
    ids = [recipe["id"] for recipe in load_recipes()]

    assert len(ids) == len(set(ids))


def test_ingredients_use_base_units():
    for recipe in load_recipes():
        for ingredient in recipe["ingredients"]:
            assert ingredient["unit"] in ALLOWED_UNITS, (
                f"{recipe['title']}: {ingredient['name']} в «{ingredient['unit']}»"
            )


def test_tags_are_from_allowed_lists():
    for recipe in load_recipes():
        title = recipe["title"]
        assert set(recipe["equipment"]) <= ALLOWED_EQUIPMENT, title
        assert set(recipe["cooking_methods"]) <= ALLOWED_COOKING_METHODS, title
        assert set(recipe["diets"]) <= ALLOWED_DIETS, title
