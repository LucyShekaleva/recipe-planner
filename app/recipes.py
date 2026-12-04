import json
import math
from pathlib import Path

RECIPES_FILE = Path(__file__).parent.parent / "data" / "recipes.json"

EQUIPMENT = [  # ТЗ 5.2
    "плита", "духовка", "микроволновка", "блендер",
    "миксер", "мультиварка", "гриль", "пароварка",
]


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


def scale_ingredients(recipe, servings):
    """Пересчитывает ингредиенты рецепта на нужное число порций (ТЗ 5.6).

    Граммы и миллилитры считаются точно, без округления.
    Штучное (яйца) округляется вверх до целого.
    """
    scaled = []
    for ingredient in recipe["ingredients"]:
        # Сначала умножаем, потом делим: так меньше ошибок округления в дробях.
        amount = ingredient["amount"] * servings / recipe["servings"]
        if ingredient["unit"] == "шт":
            amount = math.ceil(amount)
        scaled.append({**ingredient, "amount": amount})
    return scaled


def filter_by_equipment(recipes, available_equipment):
    """Оставляет рецепты, для которых есть ВСЯ нужная техника (ТЗ 5.2)."""
    available = set(available_equipment)
    return [recipe for recipe in recipes if set(recipe["equipment"]) <= available]
