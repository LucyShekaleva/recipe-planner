import json
from pathlib import Path

RECIPES_FILE = Path(__file__).parent.parent / "data" / "recipes.json"


def load_recipes(path=RECIPES_FILE):
    """Читает рецепты из JSON-файла и возвращает их списком."""
    with open(path, encoding="utf-8") as file:
        return json.load(file)
