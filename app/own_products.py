"""Свои товары пользователя: то, чего ещё нет в списке продуктов (ТЗ 4.12).

У товара есть название, раздел магазина и, если указали, калории, БЖУ и вес штуки. Видит его только тот, кто добавил.
Цена хранится там же, где остальные свои цены (user_prices), покупки — в purchases.
"""

from contextlib import closing

from app import db, sections
from app.recipes import list_products

MAX_LENGTH = 100
# Что можно указать у товара: (колонка, название для ошибки, наибольшее значение)
FACTS = [
    ("kcal_per_100g", "Калории на 100 г", 900),  # чистый жир — около 900 ккал
    ("protein_per_100g", "Белки на 100 г", 100),
    ("fat_per_100g", "Жиры на 100 г", 100),
    ("carbs_per_100g", "Углеводы на 100 г", 100),
    ("piece_weight_g", "Вес штуки в граммах", 10_000),
]
COLUMNS = [column for column, _, _ in FACTS]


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
            f"SELECT product, section, {', '.join(COLUMNS)} FROM user_products WHERE user_id = ?",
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


def check(product, section, facts):
    """Ошибка в товаре (текст) или None. facts — {колонка: число или None}, см. FACTS."""
    if not product or len(product) > MAX_LENGTH:
        return f"Название товара: от 1 до {MAX_LENGTH} символов"
    if section not in sections.section_names():
        return "Раздел: выберите из списка"
    for column, title, limit in FACTS:
        value = facts.get(column)
        if value is not None and not 0 <= value <= limit:
            return f"{title}: от 0 до {limit}"
    if facts.get("piece_weight_g") == 0:
        return "Вес штуки: больше 0"
    if sum(facts.get(f"{name}_per_100g") or 0 for name in ("protein", "fat", "carbs")) > 100:
        return "Белков, жиров и углеводов вместе не может быть больше 100 г на 100 г"
    return None


def add(user_id, product, section, facts):
    """Запоминает товар. Возвращает False, если он у пользователя уже есть."""
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            f"INSERT OR IGNORE INTO user_products (user_id, product, section, {', '.join(COLUMNS)})"
            f" VALUES (?, ?, ?, {', '.join('?' * len(COLUMNS))})",
            [user_id, product, section, *(facts.get(column) for column in COLUMNS)],
        )
    return cursor.rowcount > 0


def update(user_id, product, section, facts):
    """Меняет раздел, калории, БЖУ и вес штуки. Возвращает False, если такого своего товара нет.

    Вес штуки меняется и у своей цены за штуку: по нему стоимость считается в граммах.
    """
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            f"UPDATE user_products SET section = ?, {', '.join(f'{column} = ?' for column in COLUMNS)}"
            " WHERE user_id = ? AND product = ?",
            [section, *(facts.get(column) for column in COLUMNS), user_id, product],
        )
        if cursor.rowcount:
            connection.execute(
                "UPDATE user_prices SET piece_weight_g = ?"
                " WHERE user_id = ? AND product = ? AND unit = 'шт'",
                (facts.get("piece_weight_g"), user_id, product),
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
