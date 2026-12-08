"""Тестовые данные рецептов."""

ADMIN_RECIPE_ID = 1  # Омлет из начальных данных, автор admin


def new_recipe(**changes):
    """Правильное тело запроса POST/PUT. changes — что поменять: new_recipe(servings=0)."""
    recipe = {
        "title": "Гречка с грибами",
        "servings": 3,
        "ready_in_minutes": 30,
        "calories_per_serving": 310,
        "sugar_per_serving_g": 2,
        "calories_per_100g": 120,
        "ingredients": [
            {"name": "гречка", "amount": 200, "unit": "г"},
            {"name": "шампиньоны", "amount": 300, "unit": "г"},
            {"name": "масло растительное", "amount": 20, "unit": "мл"},
        ],
        "steps": ["Сварить гречку.", "Обжарить грибы и смешать с гречкой."],
        "equipment": ["плита"],
        "cooking_methods": ["жарка"],
        "diets": ["вегетарианское", "веган"],
    }
    recipe.update(changes)
    return recipe
