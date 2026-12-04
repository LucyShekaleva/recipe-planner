"""Проверки файла data/recipes.json: формат рецептов соответствует ТЗ (раздел 4)."""

import json
from pathlib import Path

RECIPES_FILE = Path(__file__).parent.parent / "data" / "recipes.json"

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
ALLOWED_EQUIPMENT = {  # ТЗ 5.2
    "плита", "духовка", "микроволновка", "блендер",
    "миксер", "мультиварка", "гриль", "пароварка",
}
ALLOWED_COOKING_METHODS = {  # ТЗ 4.2 + «тушение»
    "жарка", "фритюр", "маринование", "копчение", "выпечка", "пюре", "тушение",
}
ALLOWED_DIETS = {"вегетарианское", "веган"}  # ТЗ 4.2


def load_recipes():
    with open(RECIPES_FILE, encoding="utf-8") as file:
        return json.load(file)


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
