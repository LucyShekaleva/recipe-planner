"""Свои товары пользователя: то, чего ещё нет в списке продуктов (ТЗ 4.12).

У товара есть название, раздел магазина и, если указали, калории и вес штуки. Видит его только тот, кто добавил.
Цена хранится там же, где остальные свои цены (user_prices), покупки — в purchases.
"""

from contextlib import closing

from app import db, sections
from app.recipes import list_products

MAX_LENGTH = 100
MAX_KCAL = 900  # чистый жир — около 900 ккал на 100 г
MAX_PIECE_WEIGHT = 10_000  # граммов


def sections_by_product(user_id):
    """{"корм для кота": "Другое"} — свои товары и их разделы."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT product, section FROM user_products WHERE user_id = ?", (user_id,)
        ).fetchall()
    return {row["product"]: row["section"] for row in rows}


def list_own(user_id):
    """Свои товары по разделам, как в магазине."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT product, section, kcal_per_100g, piece_weight_g"
            " FROM user_products WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    own = {row["product"]: row["section"] for row in rows}
    items = [{**dict(row), "section": sections.section_of(row["product"], own)} for row in rows]
    return sorted(items, key=lambda item: sections.sort_key(item["product"], own))


def get(user_id, product):
    """Свой товар или None."""
    return next((item for item in list_own(user_id) if item["product"] == product), None)


def known_products(user_id):
    """Все продукты, для которых можно хранить свою цену: из рецептов и свои."""
    return {*list_products(), *sections_by_product(user_id)}


def exists(user_id, product):
    """Есть ли уже такой продукт: в рецептах, в ценах, в разделах или среди своих."""
    with closing(db.connect()) as connection:
        priced = connection.execute(
            "SELECT 1 FROM prices WHERE product = ?", (product,)
        ).fetchone()
    in_sections = any(product in item["products"] for item in sections.load_sections())
    return bool(priced) or in_sections or product in known_products(user_id) | db.FREE_PRODUCTS


def check(product, section, kcal=None, piece_weight_g=None):
    """Ошибка в товаре (текст) или None. Калории и вес можно не указывать."""
    if not product or len(product) > MAX_LENGTH:
        return f"Название товара: от 1 до {MAX_LENGTH} символов"
    if section not in sections.section_names():
        return "Раздел: выберите из списка"
    if kcal is not None and not 0 <= kcal <= MAX_KCAL:
        return f"Калории на 100 г: от 0 до {MAX_KCAL}"
    if piece_weight_g is not None and not 0 < piece_weight_g <= MAX_PIECE_WEIGHT:
        return "Вес штуки: больше 0 и не больше 10 000 г"
    return None


def add(user_id, product, section, kcal=None, piece_weight_g=None):
    """Запоминает товар. Возвращает False, если он у пользователя уже есть."""
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO user_products"
            " (user_id, product, section, kcal_per_100g, piece_weight_g) VALUES (?, ?, ?, ?, ?)",
            (user_id, product, section, kcal, piece_weight_g),
        )
    return cursor.rowcount > 0


def update(user_id, product, section, kcal=None, piece_weight_g=None):
    """Меняет раздел, калории и вес штуки. Возвращает False, если такого своего товара нет.

    Вес штуки меняется и у своей цены за штуку: по нему стоимость считается в граммах.
    """
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "UPDATE user_products SET section = ?, kcal_per_100g = ?, piece_weight_g = ?"
            " WHERE user_id = ? AND product = ?",
            (section, kcal, piece_weight_g, user_id, product),
        )
        if cursor.rowcount:
            connection.execute(
                "UPDATE user_prices SET piece_weight_g = ?"
                " WHERE user_id = ? AND product = ? AND unit = 'шт'",
                (piece_weight_g, user_id, product),
            )
    return cursor.rowcount > 0


def delete(user_id, product):
    """Удаляет свой товар. Возвращает False, если его нет.

    Своя цена удаляется вместе с ним, если товара нет и в рецептах: больше она нигде
    не нужна. Покупки остаются: деньги уже потрачены.
    """
    in_recipes = product in list_products()
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "DELETE FROM user_products WHERE user_id = ? AND product = ?", (user_id, product)
        )
        if cursor.rowcount and not in_recipes:
            connection.execute(
                "DELETE FROM user_prices WHERE user_id = ? AND product = ?", (user_id, product)
            )
    return cursor.rowcount > 0
