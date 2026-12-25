"""Аналитика бюджета (ТЗ 4.13): план, приготовлено, куплено и бюджет по неделям или месяцам.

Здесь только считаем — данные уже лежат в базе: меню по неделям (план), «Приготовила»
(приготовлено), «Мои покупки» (куплено) и бюджет из профиля. Сайт и API берут всё отсюда.
"""

import math
from collections import defaultdict
from contextlib import closing
from datetime import date, timedelta

from app import db, prices, profiles
from app.formatting import format_week, round_half_up
from app.menu import monday
from app.purchases import describe

PERIODS = {"неделя": 12, "месяц": 6}  # сколько последних недель или месяцев показывать
DEFAULT_PERIOD = "неделя"
HINT_WEEKS = 4  # подсказки про бюджет — по последним закончившимся неделям
OVER_WEEKS = 3  # бюджет превышен столько раз из HINT_WEEKS — советуем его увеличить
UNDER_SHARE = 0.8  # тратится меньше этой доли бюджета все HINT_WEEKS — можно уменьшить
PRICIER_PERCENT = 15  # покупка дороже обычной цены больше чем на столько процентов
PRICIER_LIMIT = 5
TOP_PRODUCTS = 10
MONTH_NAMES = [
    "январь", "февраль", "март", "апрель", "май", "июнь",
    "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь",
]


# ---------- Периоды ----------

def period_start(day, period):
    """Первый день недели или месяца, в который входит day."""
    return monday(day) if period == "неделя" else day.replace(day=1)


def next_start(start, period):
    if period == "неделя":
        return start + timedelta(days=7)
    return (start + timedelta(days=32)).replace(day=1)


def last_periods(period, today, count=None):
    """Начала последних count недель или месяцев, старые слева; последний — текущий."""
    starts = [period_start(today, period)]
    for _ in range((count or PERIODS[period]) - 1):
        starts.append(period_start(starts[-1] - timedelta(days=1), period))
    return starts[::-1]


def labels(start, period):
    """Подпись под столбиками и полное название: «21.12» и «21–27 декабря»."""
    if period == "неделя":
        return start.strftime("%d.%m"), format_week(start)
    return MONTH_NAMES[start.month - 1][:3], f"{MONTH_NAMES[start.month - 1]} {start.year}"


# ---------- Данные из базы ----------

def plan_dishes(connection, user_id, first, last):
    """Блюда меню с датами: [(дата, стоимость, калорий на порцию)]."""
    rows = connection.execute(
        "SELECT week, day, cost, calories_per_serving FROM week_menu_dishes"
        " WHERE user_id = ? AND week BETWEEN ? AND ?",
        (user_id, monday(first).isoformat(), last.isoformat()),
    ).fetchall()
    dishes = []
    for row in rows:
        day = date.fromisoformat(row["week"]) + timedelta(days=row["day"] - 1)
        if first <= day <= last:
            dishes.append((day, row["cost"] or 0, row["calories_per_serving"]))
    return dishes


def dated_sums(connection, sql, user_id, first, last):
    return [
        (date.fromisoformat(row[0]), row[1])
        for row in connection.execute(sql, (user_id, first.isoformat(), last.isoformat()))
    ]


def week_budgets(connection, user_id):
    """Бюджет на неделю, сохранённый вместе с меню этой недели: {понедельник: рублей}."""
    rows = connection.execute(
        "SELECT week, week_budget FROM week_menus WHERE user_id = ? AND week_budget IS NOT NULL",
        (user_id,),
    ).fetchall()
    return {date.fromisoformat(row["week"]): row["week_budget"] for row in rows}


def load(user_id, first, last):
    with closing(db.connect()) as connection:
        return {
            "plan": plan_dishes(connection, user_id, first, last),
            "cooked": dated_sums(
                connection,
                "SELECT cooked_on, cost FROM cooked_dishes WHERE user_id = ? AND cooked_on BETWEEN ? AND ?",
                user_id, first, last,
            ),
            "purchases": connection.execute(
                "SELECT * FROM purchases WHERE user_id = ? AND bought_on BETWEEN ? AND ?",
                (user_id, first.isoformat(), last.isoformat()),
            ).fetchall(),
            "week_budgets": week_budgets(connection, user_id),
        }


# ---------- Расчёты ----------

def rubles(value):
    return round_half_up(round(value, 6))


def percent(part, whole):
    return round_half_up(round(part * 100 / whole, 6))


def compare(row):
    """Отклонение от бюджета: по покупкам, а если их нет — по приготовленному."""
    if row["bought"]:
        fact, source = row["bought"], "куплено"
    elif row["cooked"]:
        fact, source = row["cooked"], "приготовлено"
    else:
        fact, source = None, None
    budget = row["budget"]
    deviation = None if fact is None or budget is None else fact - budget
    row.update({
        "fact": fact,
        "fact_source": source,
        "deviation": deviation,
        "deviation_percent": None if deviation is None or not budget else percent(deviation, budget),
    })
    return row


def build_periods(period, starts, data, profile_budget, today):
    """Строка на каждую неделю или месяц: план, приготовлено, куплено, бюджет, отклонение."""
    sums = {key: defaultdict(float) for key in ("plan", "cooked", "bought")}
    for day, cost, _ in data["plan"]:
        sums["plan"][period_start(day, period)] += cost
    for day, cost in data["cooked"]:
        sums["cooked"][period_start(day, period)] += cost
    for row in data["purchases"]:
        sums["bought"][period_start(date.fromisoformat(row["bought_on"]), period)] += row["paid"]

    rows = []
    for start in starts:
        budget = None
        if profile_budget is not None:
            budget = profile_budget[period]
            if period == "неделя":
                # У прошлой недели — бюджет, с которым составляли её меню
                budget = data["week_budgets"].get(start, budget)
        short, title = labels(start, period)
        rows.append(compare({
            "start": start,
            "end": next_start(start, period) - timedelta(days=1),
            "label": short,
            "title": title,
            "current": start == period_start(today, period),
            "plan": rubles(sums["plan"][start]),
            "cooked": rubles(sums["cooked"][start]),
            "bought": rubles(sums["bought"][start]),
            "budget": budget,
        }))
    return rows


def budget_hints(weeks):
    """Подсказки про бюджет по последним закончившимся неделям (текущая ещё идёт)."""
    finished = [row for row in weeks if not row["current"]][-HINT_WEEKS:]
    if len(finished) < HINT_WEEKS or any(row["budget"] is None for row in finished):
        return []
    with_fact = [row for row in finished if row["fact"] is not None]
    over = [row for row in with_fact if row["fact"] > row["budget"]]
    if len(over) >= OVER_WEEKS:
        average = rubles(sum(row["deviation"] for row in with_fact) / len(with_fact))
        if average > 0:
            return [{
                "kind": "бюджет мал",
                "text": f"Последний месяц вы тратите в среднем на {average} ₽ в неделю больше бюджета. "
                        "Увеличьте бюджет или выбирайте блюда подешевле.",
            }]
    if len(with_fact) == HINT_WEEKS and all(
        row["fact"] < row["budget"] * UNDER_SHARE for row in with_fact
    ):
        enough = math.ceil(max(row["fact"] for row in with_fact) / 100) * 100
        return [{
            "kind": "бюджет велик",
            "text": f"Уже {HINT_WEEKS} недели подряд вы тратите меньше {percent(UNDER_SHARE, 1)}% бюджета. "
                    f"Бюджет можно уменьшить до {enough} ₽ в неделю.",
        }]
    return []


def pricier(purchase_rows, price_list):
    """Покупки заметно дороже обычной цены: у каждого продукта — самая дорогая, по убыванию разницы."""
    worst = {}
    for row in purchase_rows:
        item = describe(row, price_list)
        difference = item["difference_percent"]
        if difference is None or difference <= PRICIER_PERCENT:
            continue
        if item["product"] not in worst or difference > worst[item["product"]]["difference_percent"]:
            worst[item["product"]] = {
                "product": item["product"],
                "unit_price": round(item["unit_price"], 2),
                "common_price": round(item["common_price"], 2),
                "price_unit": item["price_unit"],
                "difference_percent": difference,
            }
    return sorted(worst.values(), key=lambda item: -item["difference_percent"])[:PRICIER_LIMIT]


def top_products(purchase_rows):
    """Самые дорогие продукты за период: на что ушло больше всего денег."""
    paid = defaultdict(float)
    count = defaultdict(int)
    for row in purchase_rows:
        paid[row["product"]] += row["paid"]
        count[row["product"]] += 1
    total = sum(paid.values())
    items = sorted(paid.items(), key=lambda item: (-item[1], item[0]))[:TOP_PRODUCTS]
    return [
        {
            "product": product,
            "paid": rubles(value),
            "purchases": count[product],
            "share_percent": percent(value, total),
        }
        for product, value in items
    ]


def calorie_days(plan, profile):
    """Сколько дней меню были в рамках калорий, ниже и выше. Рамок нет — None."""
    low, high = profile["calories_min"], profile["calories_max"]
    if low is None and high is None:
        return None
    per_day = defaultdict(int)
    for day, _, calories in plan:
        per_day[day] += calories
    counts = {"в рамках": 0, "ниже": 0, "выше": 0}
    for calories in per_day.values():
        if low is not None and calories < low:
            counts["ниже"] += 1
        elif high is not None and calories > high:
            counts["выше"] += 1
        else:
            counts["в рамках"] += 1
    return {
        "goal": profile["goal"],
        "calories_min": low,
        "calories_max": high,
        "days": len(per_day),
        "in_range": counts["в рамках"],
        "below": counts["ниже"],
        "above": counts["выше"],
    }


def calorie_hints(calories, budget_set):
    """Подсказки про калории. Цель решает, о чём говорить: худею — о лишнем, набираю — о недоборе."""
    if not calories:
        return []
    goal = calories["goal"]
    hints = []
    if calories["above"] and goal != "набираю":
        count = calories["above"]
        hints.append({
            "kind": "калорий много",
            "text": f"Дней, когда в меню больше {calories['calories_max']} ккал: {count}. "
                    "Замените сытные блюда или перекусы на более лёгкие.",
        })
    if calories["below"] and goal != "худею":
        count = calories["below"]
        text = f"Дней, когда меню не добирает до {calories['calories_min']} ккал: {count}. "
        text += (
            "Скорее всего, на сытные блюда и перекусы не хватает бюджета — увеличьте его."
            if budget_set else "Добавьте перекусы или блюда посытнее."
        )
        hints.append({"kind": "калорий мало", "text": text})
    return hints


def report(user_id, period=DEFAULT_PERIOD, today=None):
    """Вся аналитика за последние недели или месяцы."""
    today = today or date.today()
    starts = last_periods(period, today)
    first, last = starts[0], next_start(starts[-1], period) - timedelta(days=1)
    # Подсказки про бюджет всегда по неделям: берём недели, захватывающие весь период
    week_starts = last_periods("неделя", today, max(PERIODS["неделя"], HINT_WEEKS + 1))
    data = load(user_id, min(first, week_starts[0]), last)

    profile = profiles.get_profile(user_id)
    profile_budget = profiles.budget_by_period(profile["budget_amount"], profile["budget_period"])
    rows = build_periods(period, starts, data, profile_budget, today)
    weeks = rows if period == "неделя" else build_periods(
        "неделя", week_starts, data, profile_budget, today
    )

    in_range = [row for row in data["purchases"] if first <= date.fromisoformat(row["bought_on"]) <= last]
    expensive = pricier(in_range, prices.load_prices(user_id))
    calories = calorie_days([dish for dish in data["plan"] if first <= dish[0] <= last], profile)

    hints = budget_hints(weeks)
    if expensive:
        names = ", ".join(f"{item['product']} (+{item['difference_percent']}%)" for item in expensive)
        hints.append({
            "kind": "дороже обычного",
            "text": f"Эти продукты вы покупали дороже обычной цены больше чем на {PRICIER_PERCENT}%: {names}. "
                    "Поищите их в другом магазине или по акции.",
        })
    hints += calorie_hints(calories, profile_budget is not None)

    return {
        "period": period,
        "first_day": first,
        "last_day": last,
        "budget_set": profile_budget is not None,
        "periods": rows,
        "hints": hints,
        "pricier_products": expensive,
        "top_products": top_products(in_range),
        "calories": calories,
    }


# ---------- График ----------

CHART = {"width": 700, "height": 240, "left": 56, "right": 8, "top": 12, "bottom": 28}
SERIES = [("plan", "План"), ("cooked", "Приготовлено"), ("bought", "Куплено")]


def nice_top(value):
    """Верх шкалы: ближайшее сверху «круглое» число — 1, 2 или 5, умноженное на 10ⁿ."""
    if value <= 0:
        return 100
    power = 10 ** math.floor(math.log10(value))
    for step in (1, 2, 5, 10):
        if value <= step * power:
            return step * power
    return 10 * power


def bar_path(x, y, width, base, radius=3):
    """Столбик со скруглённым верхом; низ прямой — стоит на оси."""
    radius = min(radius, width / 2, base - y)
    if radius <= 0:
        return f"M{x:.1f},{base:.1f}H{x + width:.1f}"
    return (
        f"M{x:.1f},{base:.1f}V{y + radius:.1f}Q{x:.1f},{y:.1f} {x + radius:.1f},{y:.1f}"
        f"H{x + width - radius:.1f}Q{x + width:.1f},{y:.1f} {x + width:.1f},{y + radius:.1f}"
        f"V{base:.1f}Z"
    )


def chart(rows):
    """Геометрия графика для шаблона: столбики, линия бюджета, деления шкалы."""
    size = CHART
    plot_width = size["width"] - size["left"] - size["right"]
    base = size["height"] - size["bottom"]
    plot_height = base - size["top"]
    top = nice_top(max(
        [row[key] for row in rows for key, _ in SERIES] + [row["budget"] or 0 for row in rows]
    ))

    def y_of(value):
        return base - value * plot_height / top

    group = plot_width / len(rows)
    bar = min(18.0, (group - 10) / 3 - 2)
    groups = []
    budget_line = []
    for index, row in enumerate(rows):
        x0 = size["left"] + index * group
        start = x0 + (group - 3 * bar - 4) / 2
        bars = []
        for number, (key, name) in enumerate(SERIES):
            x = start + number * (bar + 2)  # 2px просвет между столбиками
            bars.append({
                "series": number + 1,
                "name": name,
                "value": row[key],
                "path": bar_path(x, y_of(row[key]), bar, base) if row[key] else None,
            })
        if row["budget"] is not None:
            budget_line.append((x0 + 2, x0 + group - 2, y_of(row["budget"])))
        groups.append({
            "x": x0, "width": group, "center": x0 + group / 2, "bars": bars, "row": row,
        })

    ticks = [{"value": top * step / 4, "y": y_of(top * step / 4)} for step in range(5)]
    budget_path = " ".join(
        f"{'M' if index == 0 else 'L'}{left:.1f},{y:.1f}H{right:.1f}"
        for index, (left, right, y) in enumerate(budget_line)
    )
    return {
        **size,
        "base": base,
        "groups": groups,
        "ticks": ticks,
        "budget_path": budget_path,
        "empty": not any(row[key] for row in rows for key, _ in SERIES),
    }
