"""Список покупок: продукты для выбранных рецептов (ТЗ 4.8).

В базе хранятся только рецепты с числом порций и отметки «куплено».
Сами продукты и суммы каждый раз считаются заново: изменился рецепт
или цена — список это сразу учтёт.
"""

from contextlib import closing

from app import db, own_products, prices, sections
from app.recipes import get_recipe, scale_ingredients


def set_recipe(user_id, recipe, servings):
    """Добавляет рецепт в список. Уже есть — меняет число порций."""
    if servings_in_list(user_id, recipe["id"]) == servings:
        return  # ничего не меняется, отметки «куплено» остаются
    products = {db.product_key(item["name"]) for item in recipe["ingredients"]}
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT INTO shopping_recipes (user_id, recipe_id, servings) VALUES (?, ?, ?)"
            " ON CONFLICT (user_id, recipe_id) DO UPDATE SET servings = excluded.servings",
            (user_id, recipe["id"], servings),
        )
        # Продуктов теперь нужно другое количество, поэтому старые отметки снимаем
        connection.executemany(
            "DELETE FROM shopping_bought WHERE user_id = ? AND product = ?",
            [(user_id, product) for product in products],
        )


def remove_recipe(user_id, recipe_id):
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "DELETE FROM shopping_recipes WHERE user_id = ? AND recipe_id = ?",
            (user_id, recipe_id),
        )


def clear(user_id):
    """Убирает из списка все рецепты и отметки."""
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM shopping_recipes WHERE user_id = ?", (user_id,))
        connection.execute("DELETE FROM shopping_bought WHERE user_id = ?", (user_id,))


def save_bought(user_id, products):
    """Запоминает, что куплено. Прежние отметки заменяются."""
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM shopping_bought WHERE user_id = ?", (user_id,))
        connection.executemany(
            "INSERT INTO shopping_bought (user_id, product) VALUES (?, ?)",
            [(user_id, product) for product in sorted(set(products))],
        )


def mark_bought(user_id, product):
    """Отмечает один продукт купленным, остальные отметки не трогает."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR IGNORE INTO shopping_bought (user_id, product) VALUES (?, ?)",
            (user_id, product),
        )


def servings_in_list(user_id, recipe_id):
    """На сколько порций рецепт лежит в списке. Нет в списке — None."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT servings FROM shopping_recipes WHERE user_id = ? AND recipe_id = ?",
            (user_id, recipe_id),
        ).fetchone()
    return row["servings"] if row else None


def merge_products(ingredients, price_list):
    """Складывает одинаковые продукты.

    Возвращает [{"product", "amounts": [{"amount", "unit"}], "cost"}] по алфавиту.
    Если единицы разные и перевести их нельзя, количеств будет несколько: 3 шт и 50 г.
    """
    merged = {}
    for item in ingredients:
        product = db.product_key(item["name"])
        amount, unit = item["amount"], item["unit"]
        weight = (price_list.get(product) or {}).get("piece_weight_g")
        if unit == "шт" and weight:  # вес штуки известен — складываем в граммах
            amount, unit = amount * weight, "г"
        row = merged.setdefault(product, {"amounts": {}, "cost": 0})
        row["amounts"][unit] = row["amounts"].get(unit, 0) + amount
        # Цена неизвестна хотя бы для части — стоимость продукта неизвестна
        row["cost"] = None if row["cost"] is None or item["cost"] is None else row["cost"] + item["cost"]
    return [
        {
            "product": product,
            "amounts": [{"amount": amount, "unit": unit} for unit, amount in row["amounts"].items()],
            "cost": row["cost"],
        }
        for product, row in sorted(merged.items())
    ]


def get_list(user_id, always_have):
    """Весь список покупок: рецепты, продукты, суммы и то, что есть дома всегда."""
    with closing(db.connect()) as connection:
        chosen = connection.execute(
            "SELECT recipe_id, servings FROM shopping_recipes WHERE user_id = ? ORDER BY rowid",
            (user_id,),
        ).fetchall()
        bought = {
            row["product"] for row in connection.execute(
                "SELECT product FROM shopping_bought WHERE user_id = ?", (user_id,)
            )
        }
    price_list = prices.load_prices(user_id)
    recipes, ingredients = [], []
    for row in chosen:
        recipe = get_recipe(row["recipe_id"])
        if recipe is None:  # рецепт удалили, пока мы собирали список
            continue
        recipes.append({"id": recipe["id"], "title": recipe["title"], "servings": row["servings"]})
        ingredients += prices.with_costs(
            scale_ingredients(recipe, row["servings"]), row["servings"], price_list
        )[0]

    at_home = {db.product_key(name) for name in always_have}
    needed = {db.product_key(item["name"]) for item in ingredients}
    to_buy = [
        item for item in ingredients
        if db.product_key(item["name"]) not in at_home | db.FREE_PRODUCTS
    ]
    own = own_products.sections_by_product(user_id)
    merged = sorted(  # по разделам, как в магазине
        merge_products(to_buy, price_list), key=lambda row: sections.sort_key(row["product"], own)
    )
    products = [
        {**row, "section": sections.section_of(row["product"], own), "bought": row["product"] in bought}
        for row in merged
    ]
    return {
        "recipes": recipes,
        "products": products,
        "at_home": sorted(needed & at_home),
        "total": sum(row["cost"] or 0 for row in products),  # без неизвестных цен
        "left": sum(row["cost"] or 0 for row in products if not row["bought"]),
        "unknown_prices": [row["product"] for row in products if row["cost"] is None],
        "price_notes": prices.price_notes(to_buy, price_list),
    }
