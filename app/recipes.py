import math
from contextlib import closing

from app import db

EQUIPMENT = [  # ТЗ 5.2
    "плита", "духовка", "микроволновка", "блендер",
    "миксер", "мультиварка", "гриль", "пароварка",
]


def _build_recipe(connection, row):
    """Собирает рецепт-словарь из строки таблицы recipes и связанных таблиц."""
    recipe = dict(row)
    recipe["ingredients"] = [
        dict(ingredient)
        for ingredient in connection.execute(
            "SELECT name, amount, unit FROM ingredients"
            " WHERE recipe_id = ? ORDER BY position",
            (recipe["id"],),
        )
    ]
    recipe["steps"] = [
        step["text"]
        for step in connection.execute(
            "SELECT text FROM steps WHERE recipe_id = ? ORDER BY position",
            (recipe["id"],),
        )
    ]
    for field, table in db.LIST_TABLES.items():
        recipe[field] = [
            item["value"]
            for item in connection.execute(
                f"SELECT value FROM {table} WHERE recipe_id = ? ORDER BY position",
                (recipe["id"],),
            )
        ]
    return recipe


def load_recipes():
    """Возвращает все рецепты из базы списком, по возрастанию id."""
    with closing(db.connect()) as connection:  # closing — закрыть базу в конце
        rows = connection.execute("SELECT * FROM recipes ORDER BY id").fetchall()
        return [_build_recipe(connection, row) for row in rows]


def get_recipe(recipe_id):
    """Возвращает рецепт с нужным id или None, если такого рецепта нет."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT * FROM recipes WHERE id = ?", (recipe_id,)
        ).fetchone()
        return None if row is None else _build_recipe(connection, row)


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
