"""Фактические покупки: что купили, сколько и за сколько (ТЗ 4.12).

Из покупки считается цена: 2 кг картофеля за 130 ₽ — 65 ₽ за кг. Если у продукта
есть общая цена, рядом показывается разница. Если общей нет, цена из последней
покупки становится своей ценой пользователя и работает в его расчётах.
"""

from contextlib import closing
from datetime import date

from app import db, own_prices, own_products, prices, sections
from app.formatting import round_half_up

UNITS = ["г", "кг", "мл", "л", "шт"]
# Единица покупки -> (за что считаем цену, во сколько раз меньше)
BASE_UNITS = {"г": ("кг", 1000), "кг": ("кг", 1), "мл": ("л", 1000), "л": ("л", 1), "шт": ("шт", 1)}
MAX_AMOUNT = 100_000
MAX_PAID = 1_000_000
MAX_PRODUCT_LENGTH = 100
LIST_LIMIT = 100  # сколько последних покупок показывать


def unit_price(amount, unit, paid):
    """Цена за кг, л или шт: (цена, единица). 2 кг за 130 ₽ -> (65, "кг")."""
    base, divider = BASE_UNITS[unit]
    return paid * divider / amount, base


def total_paid(amount, unit, price):
    """Сколько заплатили, если известна цена за кг, л или шт: 500 г по 300 ₽ за кг -> 150."""
    return round(price * amount / BASE_UNITS[unit][1], 2)


def common_price_in(product, base, price_list):
    """Общая цена продукта в той же единице, что и покупка, или None.

    Цена за штуку с известным весом переводится в цену за кг, и наоборот.
    """
    price = price_list.get(product)
    if price is None or price["source"] == prices.OWN_SOURCE:
        return None
    weight = price["piece_weight_g"]
    if price["unit"] == base:
        return price["price"]
    if (price["unit"], base) == ("шт", "кг") and weight:
        return price["price"] * 1000 / weight
    if (price["unit"], base) == ("кг", "шт") and weight:
        return price["price"] * weight / 1000
    return None


def describe(row, price_list, own=None):
    """Покупка для показа: с ценой за единицу и сравнением с общей ценой."""
    item = dict(row)
    item["bought_on"] = date.fromisoformat(item["bought_on"])
    item["section"] = sections.section_of(item["product"], own)
    value, base = unit_price(item["amount"], item["unit"], item["paid"])
    common = common_price_in(item["product"], base, price_list)
    item.update({
        "unit_price": value,
        "price_unit": base,
        "common_price": common,
        # 65 ₽ при общей 60 ₽ -> +8 %
        "difference_percent": (
            None if common is None else round_half_up(round((value / common - 1) * 100, 6))
        ),
    })
    return item


def check(bought_on, product, amount, unit, paid):
    """Ошибка (текст) или None. Числа уже числа, дата — date."""
    if not product or len(product) > MAX_PRODUCT_LENGTH:
        return f"Продукт: от 1 до {MAX_PRODUCT_LENGTH} символов"
    if unit not in UNITS:
        return "Единица: г, кг, мл, л или шт"
    if not 0 < amount <= MAX_AMOUNT:
        return "Количество: больше 0 и не больше 100 000"
    if not 0 < paid <= MAX_PAID:
        return "Сумма: больше 0 и не больше 1 000 000 ₽"
    if bought_on > date.today():
        return "Дата покупки не может быть в будущем"
    return None


def list_purchases(user_id, limit=LIST_LIMIT):
    """Последние покупки, новые сверху."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT * FROM purchases WHERE user_id = ? ORDER BY bought_on DESC, id DESC LIMIT ?",
            (user_id, limit),
        ).fetchall()
    price_list = prices.load_prices(user_id)
    own = own_products.sections_by_product(user_id)
    return [describe(row, price_list, own) for row in rows]


def get_purchase(user_id, purchase_id):
    """Покупка пользователя или None. Чужую не отдаём: для чужого её как будто нет."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT * FROM purchases WHERE id = ? AND user_id = ?", (purchase_id, user_id)
        ).fetchone()
    if row is None:
        return None
    return describe(row, prices.load_prices(user_id), own_products.sections_by_product(user_id))


def update_own_price(user_id, product, purchase_id):
    """Если общей цены нет, своя цена = цена из только что сохранённой покупки.

    Только если эта покупка — последняя по дате для этого продукта и не старше
    своей цены: покупка задним числом не затирает более свежую цену.
    Возвращает True, если своя цена изменилась.
    """
    known = own_products.known_products(user_id)
    if product not in known or product in own_prices.common_products():
        return False
    with closing(db.connect()) as connection:
        last = connection.execute(
            "SELECT * FROM purchases WHERE user_id = ? AND product = ?"
            " ORDER BY bought_on DESC, id DESC LIMIT 1",
            (user_id, product),
        ).fetchone()
    if last is None or last["id"] != purchase_id:
        return False
    own = own_prices.get_price(user_id, product)
    if own and own["price_date"] > date.fromisoformat(last["bought_on"]):
        return False
    value, base = unit_price(last["amount"], last["unit"], last["paid"])
    # Цена за упаковку известного веса: стоимость посчитается и для рецепта в граммах
    item = own_products.get(user_id, product)
    weight = item["piece_weight_g"] if item and base == "шт" else None
    own_prices.save_price(
        user_id, product, round(value, 2), base, weight, source="покупка",
        price_date=date.fromisoformat(last["bought_on"]),
    )
    return True


def add_purchase(user_id, bought_on, product, amount, unit, paid):
    """Записывает покупку и, если нужно, обновляет свою цену. Возвращает покупку."""
    product = db.product_key(product)
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "INSERT INTO purchases (user_id, bought_on, product, amount, unit, paid)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (user_id, bought_on.isoformat(), product, amount, unit, paid),
        )
    update_own_price(user_id, product, cursor.lastrowid)
    return get_purchase(user_id, cursor.lastrowid)


def update_purchase(user_id, purchase_id, bought_on, product, amount, unit, paid):
    """Меняет покупку целиком. Её нет или она чужая — None."""
    old = get_purchase(user_id, purchase_id)
    if old is None:
        return None
    product = db.product_key(product)
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "UPDATE purchases SET bought_on = ?, product = ?, amount = ?, unit = ?, paid = ?"
            " WHERE id = ? AND user_id = ?",
            (bought_on.isoformat(), product, amount, unit, paid, purchase_id, user_id),
        )
    update_own_price(user_id, product, purchase_id)
    return get_purchase(user_id, purchase_id)


def delete_purchase(user_id, purchase_id):
    """Удаляет покупку. Возвращает False, если её нет или она чужая.

    Своя цена, посчитанная из этой покупки, остаётся: её можно поменять в «Моих ценах».
    """
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "DELETE FROM purchases WHERE id = ? AND user_id = ?", (purchase_id, user_id)
        )
    return cursor.rowcount > 0
