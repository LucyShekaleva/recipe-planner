"""Свои товары пользователя: то, чего ещё нет в списке продуктов (ТЗ 4.12).

У товара есть название и раздел магазина. Видит его только тот, кто добавил.
Цена хранится там же, где остальные свои цены (user_prices), покупки — в purchases.
"""

from contextlib import closing

from app import db, sections
from app.recipes import list_products

MAX_LENGTH = 100


def sections_by_product(user_id):
    """{"корм для кота": "Другое"} — свои товары и их разделы."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT product, section FROM user_products WHERE user_id = ?", (user_id,)
        ).fetchall()
    return {row["product"]: row["section"] for row in rows}


def list_own(user_id):
    """Свои товары по разделам, как в магазине."""
    own = sections_by_product(user_id)
    return [
        {"product": product, "section": sections.section_of(product, own)}
        for product in sorted(own, key=lambda product: sections.sort_key(product, own))
    ]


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


def check(product, section):
    """Ошибка в названии или разделе (текст) или None."""
    if not product or len(product) > MAX_LENGTH:
        return f"Название товара: от 1 до {MAX_LENGTH} символов"
    if section not in sections.section_names():
        return "Раздел: выберите из списка"
    return None


def add(user_id, product, section):
    """Запоминает товар. Возвращает False, если он у пользователя уже есть."""
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT OR IGNORE INTO user_products (user_id, product, section) VALUES (?, ?, ?)",
            (user_id, product, section),
        )
    return cursor.rowcount > 0


def set_section(user_id, product, section):
    """Меняет раздел. Возвращает False, если такого своего товара нет."""
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "UPDATE user_products SET section = ? WHERE user_id = ? AND product = ?",
            (section, user_id, product),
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
