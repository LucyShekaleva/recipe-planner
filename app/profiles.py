"""Настройки профиля: тип питания, аллергии, продукты «есть всегда» и бюджет на еду."""

from contextlib import closing

from app import db
from app.formatting import round_half_up
from app.recipes import DIETS, list_products

BASIC_DIET = "базовое"  # без ограничений, по умолчанию
PROFILE_DIETS = [BASIC_DIET, *DIETS]

ALLERGIES = [
    "молоко", "яйца", "глютен", "орехи", "арахис", "рыба",
    "морепродукты", "соя", "кунжут", "мёд", "цитрусовые",
]

# Период бюджета -> сколько в нём дней
BUDGET_PERIODS = {"день": 1, "неделя": 7, "месяц": 30}
MAX_BUDGET = 1_000_000
MIN_CALORIES = 1000  # рамки калорий на день
MAX_CALORIES = 5000
GOALS = ["худею", "держу вес", "набираю"]  # цель: только для текстов подсказок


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
        products = connection.execute(
            "SELECT product FROM profile_products WHERE user_id = ? ORDER BY product", (user_id,)
        ).fetchall()
        target = connection.execute(
            "SELECT goal, calories_min, calories_max FROM calorie_targets WHERE user_id = ?",
            (user_id,),
        ).fetchone()
    profile = (
        dict(row) if row
        else {"diet": BASIC_DIET, "budget_amount": None, "budget_period": "неделя"}
    )
    return {
        **profile,
        "allergies": [item["value"] for item in allergies],
        "products": [item["product"] for item in products],
        **(dict(target) if target else NO_TARGET),
    }


NO_TARGET = {"goal": None, "calories_min": None, "calories_max": None}


def calories_error(calories_min, calories_max):
    """Текст ошибки, если «от» больше «до», иначе None."""
    if calories_min is not None and calories_max is not None and calories_min > calories_max:
        return "Калории: «от» не может быть больше «до»"
    return None


def save_profile(
    user_id, diet, allergies, products, budget_amount, budget_period,
    goal=None, calories_min=None, calories_max=None,
):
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
        connection.execute("DELETE FROM profile_products WHERE user_id = ?", (user_id,))
        connection.executemany(
            "INSERT INTO profile_products (user_id, product) VALUES (?, ?)",
            [(user_id, product) for product in products],
        )
        connection.execute("DELETE FROM calorie_targets WHERE user_id = ?", (user_id,))
        if (goal, calories_min, calories_max) != (None, None, None):
            connection.execute(
                "INSERT INTO calorie_targets (user_id, goal, calories_min, calories_max)"
                " VALUES (?, ?, ?, ?)",
                (user_id, goal, calories_min, calories_max),
            )


def unknown_products(user_id, products):
    """Каких продуктов сайт не знает: их нет ни в рецептах, ни в настройках пользователя."""
    known = {*list_products(), *get_profile(user_id)["products"]}
    return [product for product in products if product not in known]


def budget_by_period(amount, period):
    """Бюджет за день, неделю и месяц: 7000 в неделю -> 1000, 7000 и 30000."""
    if amount is None:
        return None
    return {
        name: round_half_up(amount * days / BUDGET_PERIODS[period])
        for name, days in BUDGET_PERIODS.items()
    }
