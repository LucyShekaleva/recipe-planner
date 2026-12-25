"""Стоимость рецепта: сколько стоят продукты, которые на него уйдут (ТЗ 4.3).

Считаем по использованному количеству, а не по цене упаковки:
60 г муки при цене 50 ₽ за кг — это 3 ₽.
Общие цены лежат в таблице prices, заполняет её app/db.py. Если общей цены нет,
берётся своя цена пользователя (таблица user_prices, ТЗ 4.12). Нет и её —
цена неизвестна: стоимость ингредиента None, а блюдо считается без него.
"""

from contextlib import closing
from datetime import date

from app import db

OWN_SOURCE = "своя"  # так помечаем цену пользователя среди общих


def load_prices(user_id=None):
    """Все цены словарём: {"картофель": {"price": 10, "unit": "шт", ...}}.

    user_id — добавить свои цены пользователя для продуктов без общей цены.
    """
    with closing(db.connect()) as connection:
        result = {row["product"]: dict(row) for row in connection.execute("SELECT * FROM prices")}
        if user_id is not None:
            own = connection.execute("SELECT * FROM user_prices WHERE user_id = ?", (user_id,))
            for row in own:
                # Общая цена важнее своей: своя нужна, только пока общей нет
                result.setdefault(row["product"], {**dict(row), "source": OWN_SOURCE})
    return result


def ingredient_cost(ingredient, prices):
    """Стоимость ингредиента в рублях, без округления. Цена неизвестна — None."""
    product = db.product_key(ingredient["name"])
    if product in db.FREE_PRODUCTS:
        return 0
    amount, unit = ingredient["amount"], ingredient["unit"]
    # Порядок действий такой, чтобы в дробях было меньше ошибок: сначала умножаем.
    price = prices.get(product)
    if price:
        weight = price["piece_weight_g"]
        sold_by = price["unit"]
        if (unit, sold_by) in (("г", "кг"), ("мл", "л")):
            return amount * price["price"] / 1000
        if unit == sold_by == "шт":
            return amount * price["price"]
        if (unit, sold_by) == ("г", "шт") and weight:  # 300 г картофеля = 2 штуки по 150 г
            return amount * price["price"] / weight
        if (unit, sold_by) == ("шт", "кг") and weight:
            return amount * weight * price["price"] / 1000
    # Цены нет или её единица не подходит к рецепту (рецепт в мл, а цена за кг)
    return None


def with_costs(ingredients, servings, prices):
    """Добавляет стоимость к уже пересчитанным ингредиентам.

    Возвращает (ингредиенты с полем cost, стоимость блюда, стоимость порции).
    Ингредиенты с неизвестной ценой (cost None) в сумму не входят: это «от N ₽».
    """
    priced = [{**item, "cost": ingredient_cost(item, prices)} for item in ingredients]
    total = sum(item["cost"] or 0 for item in priced)
    return priced, total, total / servings


def unknown(priced):
    """Продукты без цены среди ингредиентов с полем cost, без повторов."""
    return list(dict.fromkeys(
        db.product_key(item["name"]) for item in priced if item["cost"] is None
    ))


def price_notes(ingredients, prices):
    """Откуда цены: {"rosstat_date": дата или None, "own": [...], "unknown": [...]}."""
    dates, own, missing = [], [], []
    for item in ingredients:
        product = db.product_key(item["name"])
        if product in db.FREE_PRODUCTS:
            continue
        price = prices.get(product)
        if item.get("cost", 0) is None or price is None:
            missing.append(product)
        elif price["source"] == OWN_SOURCE:
            own.append(product)
        else:
            dates.append(price["price_date"])
    return {
        # Самая старая из дат: свежее неё цены точно есть, старше — нет
        "rosstat_date": date.fromisoformat(min(dates)) if dates else None,
        "own": list(dict.fromkeys(own)),
        "unknown": list(dict.fromkeys(missing)),
    }
