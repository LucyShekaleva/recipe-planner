"""База SQLite: создаётся сама и хранит рецепты без искажений."""

import json

from app import db
from app.recipes import get_recipe, load_recipes


def test_database_file_is_created_on_first_use(test_database):
    assert not test_database.exists()

    load_recipes()

    assert test_database.exists()


def test_recipes_in_database_match_seed_file():
    with open(db.SEED_FILE, encoding="utf-8") as file:
        seed_recipes = json.load(file)

    # Хозяина и сведений о расчёте калорий и БЖУ в файле нет — их добавляет приложение. Остальное должно совпасть полностью:
    # те же поля, значения, типы (3, а не 3.0) и порядок.
    recipes = load_recipes()
    added = (
        "owner_id", "author", "calculated_fields", "unknown_calories",
        "protein_g", "fat_g", "carbs_g", "unknown_macros",
    )
    without_added = [
        {key: value for key, value in recipe.items() if key not in added}
        for recipe in recipes
    ]
    assert without_added == seed_recipes


def test_seed_recipes_belong_to_admin():
    assert {recipe["author"] for recipe in load_recipes()} == {"admin"}


def test_get_recipe_returns_none_for_unknown_id():
    assert get_recipe(999) is None


def test_seed_runs_only_once():
    load_recipes()
    load_recipes()  # второе открытие не должно добавить рецепты ещё раз

    with open(db.SEED_FILE, encoding="utf-8") as file:
        assert len(load_recipes()) == len(json.load(file))
