"""Свои цены пользователя для продуктов, у которых общей цены нет (ТЗ 4.12).

Своя цена видна только самому пользователю и работает во всех его расчётах.
Если у продукта есть общая цена (Росстат), своя не нужна: её не сохраняем.
"""

from contextlib import closing
from datetime import date

from app import db, own_products, sections

UNITS = ["кг", "л", "шт"]
SOURCES = ["введена", "покупка"]
MAX_PRICE = 100_000  # рублей за кг, л или штуку
MAX_PIECE_WEIGHT = 10_000  # граммов в одной штуке


def common_products():
    """Продукты, у которых есть общая цена."""
    with closing(db.connect()) as connection:
        return {row["product"] for row in connection.execute("SELECT product FROM prices")}


def recipe_units():
    """Продукт -> в каких единицах он встречается в рецептах: {"фасоль консервированная": {"шт"}}."""
    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT DISTINCT name, unit FROM ingredients").fetchall()
    result = {}
    for row in rows:
        result.setdefault(db.product_key(row["name"]), set()).add(row["unit"])
    return result


def suggested_unit(units):
    """За что удобнее ввести цену: в рецептах граммы — за кг, мл — за л, штуки — за шт."""
    for unit in ("шт", "г", "мл"):
        if unit in units:
            return db.PRICE_UNITS[unit]
    return "кг"


def suggested_units(products):
    """{продукт: за что удобнее ввести цену} для списка продуктов."""
    units = recipe_units()
    return {product: suggested_unit(units.get(product, set())) for product in products}


def list_prices(user_id):
    """Свои цены пользователя по разделам, как в магазине."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT product, price, unit, piece_weight_g, price_date, source"
            " FROM user_prices WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    own = own_products.sections_by_product(user_id)
    items = [
        {**dict(row), "price_date": date.fromisoformat(row["price_date"]),
         "section": sections.section_of(row["product"], own)}
        for row in rows
    ]
    return sorted(items, key=lambda item: sections.sort_key(item["product"], own))


def without_price(user_id):
    """Продукты из рецептов и свои товары, у которых нет ни общей, ни своей цены, с подсказкой единицы."""
    priced = {item["product"] for item in list_prices(user_id)}
    known = common_products() | priced | db.FREE_PRODUCTS
    units = recipe_units()
    own = own_products.sections_by_product(user_id)
    products = own_products.known_products(user_id)
    return [
        {"product": product, "section": sections.section_of(product, own),
         "unit": suggested_unit(units.get(product, set()))}
        for product in sorted(products, key=lambda product: sections.sort_key(product, own))
        if product not in known
    ]


def check(user_id, product, price, unit, piece_weight_g):
    """Ошибка в своей цене (текст) или None, если всё в порядке."""
    if product not in own_products.known_products(user_id):
        return "Такого продукта нет ни в рецептах, ни среди ваших товаров"
    if product in common_products():
        return "У этого продукта есть цена Росстата, своя не нужна"
    if unit not in UNITS:
        return "Цена — за кг, л или шт"
    if not 0 < price <= MAX_PRICE:
        return f"Цена — больше 0 и не больше {MAX_PRICE:,} ₽".replace(",", " ")
    if piece_weight_g is not None:
        if unit != "шт":
            return "Вес штуки указывается, только если цена за шт"
        if not 0 < piece_weight_g <= MAX_PIECE_WEIGHT:
            return f"Вес штуки — больше 0 и не больше {MAX_PIECE_WEIGHT:,} г".replace(",", " ")
    return None


def save_price(
    user_id, product, price, unit, piece_weight_g=None, source="введена", price_date=None
):
    """Сохраняет свою цену, прежняя заменяется. Проверять заранее — через check().

    price_date — на какую дату цена; не указана — сегодня.
    """
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR REPLACE INTO user_prices"
            " (user_id, product, price, unit, piece_weight_g, price_date, source)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, product, price, unit, piece_weight_g,
             (price_date or date.today()).isoformat(), source),
        )


def get_price(user_id, product):
    return next((item for item in list_prices(user_id) if item["product"] == product), None)


def delete_price(user_id, product):
    """Удаляет свою цену. Её нет — ничего не делает."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "DELETE FROM user_prices WHERE user_id = ? AND product = ?", (user_id, product)
        )
