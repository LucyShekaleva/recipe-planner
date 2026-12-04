import json
from pathlib import Path

RECIPES_FILE = Path(__file__).parent.parent / "data" / "recipes.json"


def load_recipes(path=RECIPES_FILE):
    """Читает рецепты из JSON-файла и возвращает их списком."""
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def get_recipe(recipe_id, path=RECIPES_FILE):
    """Возвращает рецепт с нужным id или None, если такого рецепта нет."""
    for recipe in load_recipes(path):
        if recipe["id"] == recipe_id:
            return recipe
    return None
