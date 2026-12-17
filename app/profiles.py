"""Настройки профиля: тип питания, аллергии и бюджет на еду."""

from contextlib import closing

from app import db
from app.formatting import round_half_up
from app.recipes import DIETS

BASIC_DIET = "базовое"  # без ограничений, по умолчанию
PROFILE_DIETS = [BASIC_DIET, *DIETS]

ALLERGIES = [
    "молоко", "яйца", "глютен", "орехи", "арахис", "рыба",
    "морепродукты", "соя", "кунжут", "мёд", "цитрусовые",
]

# Период бюджета -> сколько в нём дней
BUDGET_PERIODS = {"день": 1, "неделя": 7, "месяц": 30}
MAX_BUDGET = 1_000_000


def get_profile(user_id):
    """Настройки пользователя. Ещё не сохранял — значения по умолчанию."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT diet, budget_amount, budget_period FROM profiles WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        allergies = connection.execute(
            "SELECT value FROM profile_allergies WHERE user_id = ?", (user_id,)
        ).fetchall()
    profile = (
        dict(row) if row
        else {"diet": BASIC_DIET, "budget_amount": None, "budget_period": "неделя"}
    )
    return {**profile, "allergies": [item["value"] for item in allergies]}


def save_profile(user_id, diet, allergies, budget_amount, budget_period):
    """Сохраняет настройки целиком, прежние заменяются."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR REPLACE INTO profiles (user_id, diet, budget_amount, budget_period)"
            " VALUES (?, ?, ?, ?)",
            (user_id, diet, budget_amount, budget_period),
        )
        connection.execute("DELETE FROM profile_allergies WHERE user_id = ?", (user_id,))
        connection.executemany(
            "INSERT INTO profile_allergies (user_id, value) VALUES (?, ?)",
            [(user_id, value) for value in allergies],
        )


def budget_after(user_id, cost, period=None):
    """Сколько останется от бюджета, если приготовить блюдо за cost рублей.

    period — за какой период смотреть; не выбран — тот, что указан в профиле.
    Считаем по тем же целым рублям, что видны на экране, чтобы цифры сходились.
    left меньше нуля — блюдо не укладывается в бюджет. Бюджет не задан — None.
    """
    profile = get_profile(user_id)
    budget = budget_by_period(profile["budget_amount"], profile["budget_period"])
    if budget is None:
        return None
    period = period or profile["budget_period"]
    return {
        "period": period,
        "total": budget[period],
        "left": budget[period] - round_half_up(round(cost, 6)),
    }


def budget_by_period(amount, period):
    """Бюджет за день, неделю и месяц: 7000 в неделю -> 1000, 7000 и 30000."""
    if amount is None:
        return None
    return {
        name: round_half_up(amount * days / BUDGET_PERIODS[period])
        for name, days in BUDGET_PERIODS.items()
    }
