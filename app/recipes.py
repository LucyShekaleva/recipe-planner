import math
from contextlib import closing

from app import db, nutrition

EQUIPMENT = [  # ТЗ 5.2
    "плита", "духовка", "микроволновка", "блендер",
    "миксер", "мультиварка", "гриль", "пароварка",
]
COOKING_METHODS = [  # ТЗ 4.2 + «тушение»
    "жарка", "фритюр", "маринование", "копчение", "выпечка", "пюре", "тушение",
]
MIN_SERVINGS = 1  # ТЗ 4.4
MAX_SERVINGS = 20
DIETS = ["вегетарианское", "веган"]  # ТЗ 4.6
MEALS = ["завтрак", "обед", "ужин", "перекус"]
DEFAULT_MEALS = ["обед", "ужин"]  # если в рецепте не указано, когда его едят


# Рецепт вместе с логином хозяина (author) — JOIN с таблицей users.
SELECT_RECIPES = (
    "SELECT recipes.*, users.username AS author FROM recipes"
    " JOIN users ON users.id = recipes.owner_id"
)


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
    # «a,b» -> ["a", "b"]; если калории указал автор, неизвестных продуктов для них нет
    recipe["calculated_fields"] = [item for item in recipe["calculated_fields"].split(",") if item]
    recipe["unknown_calories"] = (
        nutrition.unknown_products(recipe["ingredients"])
        if "calories_per_serving" in recipe["calculated_fields"] else []
    )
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
        rows = connection.execute(SELECT_RECIPES + " ORDER BY recipes.id").fetchall()
        return [_build_recipe(connection, row) for row in rows]


def suits_meal(recipe, meal):
    """Подходит ли рецепт для завтрака, обеда, ужина или перекуса."""
    return meal in (recipe["meals"] or DEFAULT_MEALS)


def own_recipes_by_meal(user_id):
    """Рецепты пользователя по приёмам пищи: {"завтрак": [рецепты], ...}, по алфавиту.

    Рецепт для обеда и ужина попадёт в обе группы. Пустых групп нет.
    """
    own = sorted(
        (recipe for recipe in load_recipes() if recipe["owner_id"] == user_id),
        key=lambda recipe: recipe["title"].casefold(),
    )
    groups = {
        meal: [recipe for recipe in own if suits_meal(recipe, meal)]
        for meal in MEALS
    }
    return {meal: recipes for meal, recipes in groups.items() if recipes}


def get_recipe(recipe_id):
    """Возвращает рецепт с нужным id или None, если такого рецепта нет."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            SELECT_RECIPES + " WHERE recipes.id = ?", (recipe_id,)
        ).fetchone()
        return None if row is None else _build_recipe(connection, row)


def list_products():
    """Все продукты, которые встречаются в рецептах, по алфавиту. Вода не нужна: есть у всех."""
    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT DISTINCT name FROM ingredients").fetchall()
    return sorted({db.product_key(row["name"]) for row in rows} - db.FREE_PRODUCTS)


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


# ---------- Запись (POST, PUT, DELETE) ----------

RECIPE_COLUMNS = [
    "title", "servings", "ready_in_minutes",
    "calories_per_serving", "sugar_per_serving_g", "calories_per_100g",
    "calculated_fields",
]


def title_taken(title, except_id=None):
    """Есть ли уже рецепт с таким названием (без учёта регистра).

    except_id — не считать этот рецепт: при изменении рецепт может оставить своё название.
    Сравниваем в Python: в SQLite lower() не понимает русские буквы.
    """
    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT id, title FROM recipes").fetchall()
    return any(
        row["title"].casefold() == title.casefold() and row["id"] != except_id
        for row in rows
    )


def create_recipe(data, owner_id):
    """Создаёт рецепт и возвращает его целиком (с id и автором)."""
    data = nutrition.fill(data)
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            f"INSERT INTO recipes (owner_id, {', '.join(RECIPE_COLUMNS)})"
            f" VALUES (?, {', '.join('?' * len(RECIPE_COLUMNS))})",
            [owner_id, *(data[column] for column in RECIPE_COLUMNS)],
        )
        recipe_id = cursor.lastrowid  # номер, который база выдала новому рецепту
        db.insert_recipe_parts(connection, recipe_id, data)
    return get_recipe(recipe_id)


def update_recipe(recipe_id, data):
    """Перезаписывает рецепт целиком (PUT) и возвращает новую версию."""
    data = nutrition.fill(data)
    with closing(db.connect()) as connection, connection:
        connection.execute(
            f"UPDATE recipes SET {', '.join(f'{column} = ?' for column in RECIPE_COLUMNS)}"
            " WHERE id = ?",
            [*(data[column] for column in RECIPE_COLUMNS), recipe_id],
        )
        db.delete_recipe_parts(connection, recipe_id)
        db.insert_recipe_parts(connection, recipe_id, data)
    return get_recipe(recipe_id)


def delete_recipe(recipe_id):
    """Удаляет рецепт; ингредиенты и шаги удалятся сами (ON DELETE CASCADE)."""
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,))
