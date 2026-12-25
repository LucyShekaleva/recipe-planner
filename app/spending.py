"""Траты на еду: приготовленные блюда и остаток бюджета."""

from contextlib import closing
from datetime import date, timedelta

from app import db
from app.formatting import round_half_up
from app.profiles import budget_by_period, get_profile

HISTORY_LIMIT = 50  # сколько последних блюд показывать


def period_start(period, today):
    """Первый день периода: сегодня, понедельник этой недели или 1-е число месяца."""
    if period == "день":
        return today
    if period == "неделя":
        return today - timedelta(days=today.weekday())
    return today.replace(day=1)


def add_dish(user_id, recipe, servings, cost, cooked_on=None, connection=None):
    """Запоминает приготовленное блюдо.

    Название и стоимость копируем: рецепт потом могут изменить или удалить,
    цены поменяются, а потрачено было именно столько.
    cooked_on — день готовки, по умолчанию сегодня. connection — чтобы записать
    в одной транзакции с другими изменениями (кнопка «Готово» в меню).
    """
    dish = {
        "recipe_id": recipe["id"],
        "title": recipe["title"],
        "servings": servings,
        "cost": round(cost, 2),
        "cooked_on": cooked_on or date.today(),
    }
    if connection is not None:
        return {"id": insert_dish(connection, user_id, dish), **dish}
    with closing(db.connect()) as connection, connection:
        return {"id": insert_dish(connection, user_id, dish), **dish}


def insert_dish(connection, user_id, dish):
    cursor = connection.execute(
        "INSERT INTO cooked_dishes (user_id, recipe_id, title, servings, cost, cooked_on)"
        " VALUES (?, ?, ?, ?, ?, ?)",
        (user_id, dish["recipe_id"], dish["title"], dish["servings"], dish["cost"],
         dish["cooked_on"].isoformat()),
    )
    return cursor.lastrowid


def remove_dish(user_id, dish_id):
    """Удаляет запись; True — удалили. Чужую не тронет: ищем по id вместе с владельцем."""
    with closing(db.connect()) as connection, connection:
        cursor = connection.execute(
            "DELETE FROM cooked_dishes WHERE id = ? AND user_id = ?", (dish_id, user_id)
        )
    return cursor.rowcount > 0


def list_dishes(user_id):
    """Последние приготовленные блюда, новые сверху."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT id, recipe_id, title, servings, cost, cooked_on FROM cooked_dishes"
            " WHERE user_id = ? ORDER BY cooked_on DESC, id DESC LIMIT ?",
            (user_id, HISTORY_LIMIT),
        ).fetchall()
    return [{**dict(row), "cooked_on": date.fromisoformat(row["cooked_on"])} for row in rows]


def spent(user_id, period):
    """Сколько потрачено с начала периода по сегодня, в целых рублях."""
    today = date.today()
    with closing(db.connect()) as connection:
        total = connection.execute(
            "SELECT COALESCE(SUM(cost), 0) FROM cooked_dishes"
            " WHERE user_id = ? AND cooked_on BETWEEN ? AND ?",
            (user_id, period_start(period, today).isoformat(), today.isoformat()),
        ).fetchone()[0]
    return round_half_up(round(total, 6))


def budget_status(user_id, period=None):
    """Бюджет за период: {"period", "total", "spent", "left"}. Не задан — None.

    period не выбран — берём тот, что указан в профиле.
    left меньше нуля — потрачено больше бюджета.
    """
    profile = get_profile(user_id)
    budget = budget_by_period(profile["budget_amount"], profile["budget_period"])
    if budget is None:
        return None
    period = period or profile["budget_period"]
    already = spent(user_id, period)
    return {
        "period": period,
        "total": budget[period],
        "spent": already,
        "left": budget[period] - already,
    }


def budget_after(user_id, cost, period=None):
    """То же и ещё left_after — сколько останется, если приготовить блюдо за cost.

    Считаем по целым рублям, которые видны на экране, чтобы цифры сходились.
    """
    status = budget_status(user_id, period)
    if status is None:
        return None
    return {**status, "left_after": status["left"] - round_half_up(round(cost, 6))}
