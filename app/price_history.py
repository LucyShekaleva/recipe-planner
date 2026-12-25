"""Динамика цен (ТЗ 4.14): история цен Росстата, изменение за месяц и за год, покупки на графике.

История лежит в таблице price_history (её заполняет app/db.py из data/price_history.json),
одна цена на неделю. Здесь только читаем и считаем.
"""

from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta

from app import db, own_prices, prices, sections
from app.purchases import unit_price
from app.recipes import list_products

MONTH_DAYS = 30
YEAR_DAYS = 365
NEAREST_DAYS = 7  # цена «год назад» — ближайшая к этой дате, но не дальше недели
RANGES = {"год": YEAR_DAYS, "всё": None}  # что показывать на графике
SORTS = ["name", "change_year", "change_month"]


def load_history(product=None):
    """{продукт: [(дата, цена), ...]} по возрастанию даты."""
    sql = "SELECT product, price_date, price FROM price_history"
    params = ()
    if product is not None:
        sql += " WHERE product = ?"
        params = (product,)
    history = defaultdict(list)
    with closing(db.connect()) as connection:
        for row in connection.execute(sql + " ORDER BY product, price_date", params):
            history[row["product"]].append((date.fromisoformat(row["price_date"]), row["price"]))
    return history


def price_near(points, day):
    """Цена в ближайшую к day неделю, если такая есть не дальше NEAREST_DAYS."""
    best = min(points, key=lambda point: abs((point[0] - day).days), default=None)
    if best is None or abs((best[0] - day).days) > NEAREST_DAYS:
        return None
    return best


def change_percent(points, days):
    """На сколько процентов последняя цена выше цены days дней назад; истории мало — None."""
    if not points:
        return None
    last_day, last_price = points[-1]
    before = price_near(points[:-1], last_day - timedelta(days=days))
    if before is None or not before[1]:
        return None
    return round(round((last_price / before[1] - 1) * 100, 6), 1)


def summary(product, points, price):
    """Продукт для списка: цена сейчас и изменения."""
    return {
        "product": product,
        "section": sections.section_of(product),
        "price": price and price["price"],
        "unit": price and price["unit"],
        "price_date": price and date.fromisoformat(str(price["price_date"])),
        "source": "Росстат" if price else "неизвестна",
        "change_month_percent": change_percent(points, MONTH_DAYS),
        "change_year_percent": change_percent(points, YEAR_DAYS),
        "history_from": points[0][0] if points else None,
    }


def product_list(sort="name"):
    """Все продукты из рецептов с изменением цены. Без цены Росстата — в конце."""
    history = load_history()
    price_list = prices.load_prices()
    items = [summary(product, history.get(product, []), price_list.get(product))
             for product in list_products()]
    if sort in ("change_year", "change_month"):
        key = f"{sort}_percent"
        # Сильнее подорожавшие — сверху; без данных — внизу, по алфавиту
        items.sort(key=lambda item: (item[key] is None, -(item[key] or 0), item["product"]))
    else:
        items.sort(key=lambda item: (item["price"] is None, item["product"]))
    return items


def sparkline(points, width=96, height=24):
    """Маленький график за год для списка: строка для <polyline points="...">."""
    if len(points) < 2:
        return None
    since = points[-1][0] - timedelta(days=YEAR_DAYS)
    points = [point for point in points if point[0] >= since]
    values = [price for _, price in points]
    low, high = min(values), max(values)
    span = (high - low) or 1
    step = width / (len(points) - 1)
    return " ".join(
        f"{index * step:.1f},{height - 2 - (price - low) * (height - 4) / span:.1f}"
        for index, (_, price) in enumerate(points)
    )


def purchase_in_unit(item, unit, weight):
    """Цена покупки в единице истории (кг, л или шт) или None, если не перевести."""
    value, base = unit_price(item["amount"], item["unit"], item["paid"])
    if base == unit:
        return value
    if (base, unit) == ("кг", "шт") and weight:
        return value * weight / 1000
    if (base, unit) == ("шт", "кг") and weight:
        return value * 1000 / weight
    return None


def my_purchases(user_id, product, unit, weight):
    """Покупки продукта пользователем — точками на графике. Вторым — сколько не перевести в unit."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT bought_on, amount, unit, paid FROM purchases"
            " WHERE user_id = ? AND product = ? ORDER BY bought_on",
            (user_id, product),
        ).fetchall()
    points, skipped = [], 0
    for row in rows:
        value = purchase_in_unit(row, unit, weight) if unit else None
        if value is None:
            skipped += 1
        else:
            points.append({"date": date.fromisoformat(row["bought_on"]), "price": round(value, 2)})
    return points, skipped


def product_prices(product, period="год", user_id=None):
    """Страница продукта: история за период, изменения, свои покупки и своя цена. Нет продукта — None."""
    product = db.product_key(product)
    if product not in list_products():
        return None
    points = load_history(product).get(product, [])
    price = prices.load_prices().get(product)
    result = summary(product, points, price)
    shown = points
    if RANGES[period] and points:
        since = points[-1][0] - timedelta(days=RANGES[period])
        shown = [point for point in points if point[0] >= since]
    unit = price["unit"] if price else None
    own = own_prices.get_price(user_id, product) if user_id is not None else None
    if unit is None and own:
        unit = own["unit"]  # своя цена задаёт единицу для покупок
    purchases, skipped = (
        my_purchases(user_id, product, unit, (price or own or {}).get("piece_weight_g"))
        if user_id is not None else ([], 0)
    )
    if shown:
        purchases = [item for item in purchases if item["date"] >= shown[0][0]]
    return {
        **result,
        "unit": unit,
        "period": period,
        "prices": [{"date": day, "price": value} for day, value in shown],
        "low": min(shown, key=lambda point: point[1]) if shown else None,
        "high": max(shown, key=lambda point: point[1]) if shown else None,
        "own_price": own and {
            "price": own["price"], "unit": own["unit"],
            "price_date": date.fromisoformat(str(own["price_date"])), "source": own["source"],
        },
        "my_purchases": purchases,
        "purchases_skipped": skipped,
    }


# ---------- График ----------

CHART = {"width": 700, "height": 260, "left": 56, "right": 12, "top": 14, "bottom": 30}
MONTH_SHORT = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]


def nice_ticks(low, high, count=4):
    """Деления шкалы: «круглый» шаг 1, 2 или 5 × 10ⁿ, чтобы цены читались легко."""
    span = (high - low) or high or 1
    raw = span / count
    power = 10 ** len(str(int(raw))) / 10 if raw >= 1 else 0.1
    step = min((s * power for s in (1, 2, 5, 10) if s * power >= raw), default=raw)
    start = (low // step) * step
    ticks = []
    value = start
    while value <= high + step / 2:
        ticks.append(round(value, 6))
        value += step
    return ticks


def chart(page):
    """Геометрия графика цены: линия, точки покупок, деления. Истории нет — None."""
    points = [(item["date"], item["price"]) for item in page["prices"]]
    if len(points) < 2:
        return None
    size = CHART
    base = size["height"] - size["bottom"]
    left, right = size["left"], size["width"] - size["right"]
    values = [price for _, price in points] + [item["price"] for item in page["my_purchases"]]
    ticks = nice_ticks(min(values), max(values))
    low, high = ticks[0], ticks[-1]
    first, last = points[0][0], points[-1][0]
    # Покупка бывает новее последней цены Росстата — ось тянем до неё
    end = max([last] + [item["date"] for item in page["my_purchases"]])
    days = (end - first).days or 1

    def x_of(day):
        return left + (day - first).days * (right - left) / days

    def y_of(value):
        return base - (value - low) * (base - size["top"]) / ((high - low) or 1)

    line = " ".join(f"{x_of(day):.1f},{y_of(price):.1f}" for day, price in points)
    # Подписи по оси X: начало каждого квартала (за год) или каждого года (всё время)
    x_labels = []
    for day, _ in points:
        is_new = (day.month - 1) % 3 == 0 if page["period"] == "год" else day.month == 1
        label = f"{MONTH_SHORT[day.month - 1]} {day.year % 100:02d}" if page["period"] == "год" else str(day.year)
        # Первая неделя месяца в истории — не обязательно 1–7 число: после праздников цен нет
        if is_new and (not x_labels or x_labels[-1]["label"] != label) and day != first:
            x_labels.append({"x": x_of(day), "label": label})
    return {
        **size,
        "base": base,
        "line": line,
        "area": f"{left:.1f},{base:.1f} {line} {x_of(last):.1f},{base:.1f}",
        "ticks": [{"value": value, "y": y_of(value)} for value in ticks],
        "x_labels": x_labels,
        "last": {"x": x_of(last), "y": y_of(points[-1][1])},
        # Невидимые полосы на каждую неделю: при наведении — дата и цена
        "hover": [
            {"x": x_of(day) - (right - left) / len(points) / 2, "width": (right - left) / len(points),
             "day": day, "price": price, "dot_y": y_of(price), "dot_x": x_of(day)}
            for day, price in points
        ],
        "purchases": [
            {"x": x_of(item["date"]), "y": y_of(item["price"]), **item}
            for item in page["my_purchases"] if item["date"] >= first
        ],
    }


def monthly_table(page):
    """Таблица под графиком: цена в первую неделю каждого месяца, новые сверху."""
    rows, seen = [], set()
    for item in page["prices"]:
        key = (item["date"].year, item["date"].month)
        if key not in seen:
            seen.add(key)
            rows.append(item)
    return rows[::-1]

