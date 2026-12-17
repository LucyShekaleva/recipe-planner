"""Стоимость рецепта: сколько стоят продукты, которые на него уйдут (ТЗ 4.3).

Считаем по использованному количеству, а не по цене упаковки:
60 г муки при цене 50 ₽ за кг — это 3 ₽.
Цены лежат в таблице prices, заполняет её app/db.py.
"""

from contextlib import closing
from datetime import date

from app import db


def load_prices():
    """Все цены словарём: {"картофель": {"price": 10, "unit": "шт", ...}}."""
    with closing(db.connect()) as connection:
        return {row["product"]: dict(row) for row in connection.execute("SELECT * FROM prices")}


def ingredient_cost(ingredient, prices):
    """Стоимость ингредиента в рублях, без округления."""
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
    # Цены нет или её единица не подходит к рецепту (рецепт в мл, а цена за кг):
    # берём временную цену за единицу из рецепта.
    return amount * db.TEMPORARY_PRICE / (1 if unit == "шт" else 1000)


def with_costs(ingredients, servings, prices):
    """Добавляет стоимость к уже пересчитанным ингредиентам.

    Возвращает (ингредиенты с полем cost, стоимость блюда, стоимость порции).
    """
    priced = [{**item, "cost": ingredient_cost(item, prices)} for item in ingredients]
    total = sum(item["cost"] for item in priced)
    return priced, total, total / servings


def price_notes(ingredients, prices):
    """Откуда цены: {"rosstat_date": дата или None, "rough": [продукты без точной цены]}."""
    dates, rough = [], []
    for item in ingredients:
        product = db.product_key(item["name"])
        if product in db.FREE_PRODUCTS:
            continue
        price = prices.get(product)
        if price is None or price["source"] in (db.TEMPORARY_SOURCE, db.ROUGH_SOURCE):
            rough.append(item["name"])
        else:
            dates.append(price["price_date"])
    return {
        # Самая старая из дат: свежее неё цены точно есть, старше — нет
        "rosstat_date": date.fromisoformat(min(dates)) if dates else None,
        "rough": list(dict.fromkeys(rough)),
    }
