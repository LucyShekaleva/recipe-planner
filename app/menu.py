"""Меню на неделю: 7 дней, завтрак, обед и ужин (ТЗ 4.8).

Сначала берём самые дешёвые блюда, а потом меняем повторы на другие рецепты,
пока хватает недельного бюджета. Не хватает даже на самые дешёвые — так и говорим.
"""

import random
from collections import Counter
from contextlib import closing

from app import db, filters, prices, profiles, shopping
from app.formatting import round_half_up
from app.recipes import MEALS, load_recipes, scale_ingredients

DAYS = 7
MAX_MENU_SERVINGS = 10
DEFAULT_MEALS = ["обед", "ужин"]  # если в рецепте не указано, когда его едят
SHUFFLES = 300  # сколько раз перемешать дни в поисках порядка без повторов рядом


def rubles(value):
    """Целые рубли, как на экране."""
    return round_half_up(round(value, 6))


def with_dish_cost(recipes, servings):
    """Добавляет рецептам dish_cost — стоимость блюда на servings порций."""
    price_list = prices.load_prices()
    return [
        {**recipe, "missing": [], "dish_cost": prices.with_costs(
            scale_ingredients(recipe, servings), servings, price_list)[1]}
        for recipe in recipes
    ]


def find_candidates(recipes, profile):
    """Приём пищи -> рецепты, которые подходят по типу питания и аллергиям."""
    suitable = filters.apply_filters(
        recipes, filters.Filters(diet=profile["diet"], allergies=profile["allergies"])
    )
    return {
        meal: [recipe for recipe in suitable if meal in (recipe["meals"] or DEFAULT_MEALS)]
        for meal in MEALS
    }


def week_budget(profile):
    """Бюджет на неделю или None, если он не задан."""
    budget = profiles.budget_by_period(profile["budget_amount"], profile["budget_period"])
    return None if budget is None else budget["неделя"]


# ---------- Подбор ----------


def choose_dishes(candidates, budget):
    """По 7 блюд на каждый приём пищи: {"завтрак": [рецепты], ...}."""
    menu = {
        meal: [min(recipes, key=lambda recipe: recipe["dish_cost"])] * DAYS
        for meal, recipes in candidates.items() if recipes
    }
    count = Counter(recipe["id"] for dishes in menu.values() for recipe in dishes)
    total = sum(recipe["dish_cost"] for dishes in menu.values() for recipe in dishes)

    def fits(old, new):
        return budget is None or rubles(total - old["dish_cost"] + new["dish_cost"]) <= budget

    def swap(meal, index, new):
        nonlocal total
        old = menu[meal][index]
        menu[meal][index] = new
        count[old["id"]] -= 1
        count[new["id"]] += 1
        total += new["dish_cost"] - old["dish_cost"]

    # 1. Убираем повторы, начиная с самых дешёвых замен
    while True:
        swaps = [
            (new["dish_cost"] - old["dish_cost"], random.random(), meal, index, new)
            for meal, dishes in menu.items()
            for index, old in enumerate(dishes)
            for new in candidates[meal]
            if count[new["id"]] + 1 < count[old["id"]] and fits(old, new)
        ]
        if not swaps:
            break
        _, _, meal, index, new = min(swaps, key=lambda item: item[:2])
        swap(meal, index, new)

    # 2. Случайные замены, от которых повторов не прибавится: чтобы меню были разными
    places = [(meal, index) for meal in menu for index in range(DAYS)]
    random.shuffle(places)
    for meal, index in places:
        old = menu[meal][index]
        options = [
            new for new in candidates[meal]
            if count[new["id"]] < count[old["id"]] and fits(old, new)
        ]
        new = random.choice([old, *options])
        if new is not old:
            swap(meal, index, new)
    return menu


def spread_over_days(menu):
    """Раскладывает блюда по дням так, чтобы одинаковые не стояли рядом."""
    def repeats(order):
        days = [[dishes[day]["id"] for dishes in order.values()] for day in range(DAYS)]
        same_day = sum(len(day) - len(set(day)) for day in days)
        next_day = sum(len(set(one) & set(two)) for one, two in zip(days, days[1:]))
        return same_day * 10 + next_day

    variants = (
        {meal: random.sample(dishes, DAYS) for meal, dishes in menu.items()}
        for _ in range(SHUFFLES)
    )
    return min(variants, key=repeats)


# ---------- База ----------


def create_menu(user_id, servings):
    """Составляет новое меню, прежнее заменяется."""
    profile = profiles.get_profile(user_id)
    candidates = find_candidates(with_dish_cost(load_recipes(), servings), profile)
    menu = spread_over_days(choose_dishes(candidates, week_budget(profile)))
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM menus WHERE user_id = ?", (user_id,))  # блюда — каскадом
        connection.execute(
            "INSERT INTO menus (user_id, servings) VALUES (?, ?)", (user_id, servings)
        )
        connection.executemany(
            "INSERT INTO menu_dishes (user_id, day, meal, recipe_id) VALUES (?, ?, ?, ?)",
            [
                (user_id, day, meal, recipe["id"])
                for meal, dishes in menu.items()
                for day, recipe in enumerate(dishes, start=1)
            ],
        )


def delete_menu(user_id):
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM menus WHERE user_id = ?", (user_id,))


def read_menu(user_id):
    """Сохранённое меню: (порции, {(день, приём пищи): id рецепта}) или None."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT servings FROM menus WHERE user_id = ?", (user_id,)
        ).fetchone()
        if row is None:
            return None
        dishes = connection.execute(
            "SELECT day, meal, recipe_id FROM menu_dishes WHERE user_id = ?", (user_id,)
        ).fetchall()
    return row["servings"], {(dish["day"], dish["meal"]): dish["recipe_id"] for dish in dishes}


def get_menu(user_id):
    """Меню с ценами по дням и остатком бюджета. Меню нет — None.

    Цены и рецепты берутся свежие. fits_profile = False — блюдо больше не подходит:
    после составления меню поменялись аллергии, тип питания или сам рецепт.
    """
    saved = read_menu(user_id)
    if saved is None:
        return None
    servings, places = saved
    profile = profiles.get_profile(user_id)
    recipes = {recipe["id"]: recipe for recipe in with_dish_cost(load_recipes(), servings)}
    suitable = {
        recipe["id"]
        for meal_recipes in find_candidates(list(recipes.values()), profile).values()
        for recipe in meal_recipes
    }
    days = []
    for day in range(1, DAYS + 1):
        dishes = []
        for meal in MEALS:
            recipe = recipes.get(places.get((day, meal)))
            dishes.append({"meal": meal, "recipe": recipe and {
                "id": recipe["id"],
                "title": recipe["title"],
                "cost": recipe["dish_cost"],
                "calories_per_serving": recipe["calories_per_serving"],
                "fits_profile": recipe["id"] in suitable,
            }})
        chosen = [dish["recipe"] for dish in dishes if dish["recipe"]]
        days.append({
            "day": day,
            "dishes": dishes,
            "cost": sum(recipe["cost"] for recipe in chosen),
            "calories_per_person": sum(recipe["calories_per_serving"] for recipe in chosen),
        })
    total = sum(day["cost"] for day in days)
    budget = week_budget(profile)
    return {
        "servings": servings,
        "days": days,
        "total_cost": total,
        "week_budget": budget,
        "left": None if budget is None else budget - rubles(total),
    }


def replace_dish(user_id, day, meal):
    """Ставит другое блюдо. Возвращает False, если заменить не на что.

    Сначала ищем среди тех, что укладываются в бюджет, и берём то, которого
    в меню меньше всего. Не укладывается ни одно — самое дешёвое.
    """
    servings, places = read_menu(user_id)
    profile = profiles.get_profile(user_id)
    recipes = with_dish_cost(load_recipes(), servings)
    current = places.pop((day, meal), None)
    options = [
        recipe for recipe in find_candidates(recipes, profile)[meal] if recipe["id"] != current
    ]
    if not options:
        return False
    cost = {recipe["id"]: recipe["dish_cost"] for recipe in recipes}
    others = sum(cost.get(recipe_id, 0) for recipe_id in places.values())
    budget = week_budget(profile)
    affordable = [
        recipe for recipe in options
        if budget is None or rubles(others + recipe["dish_cost"]) <= budget
    ]
    if affordable:
        count = Counter(places.values())
        new = min(affordable, key=lambda recipe: (count[recipe["id"]], random.random()))
    else:
        new = min(options, key=lambda recipe: recipe["dish_cost"])
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR REPLACE INTO menu_dishes (user_id, day, meal, recipe_id)"
            " VALUES (?, ?, ?, ?)",
            (user_id, day, meal, new["id"]),
        )
    return True


def send_to_shopping(user_id):
    """Добавляет все блюда меню в список покупок.

    Блюдо повторяется — порции складываются. Оно уже было в списке — порции
    заменяются, поэтому второе нажатие ничего не удвоит.
    """
    servings, places = read_menu(user_id)
    count = Counter(places.values())
    for recipe in load_recipes():
        if recipe["id"] in count:
            shopping.set_recipe(user_id, recipe, servings * count[recipe["id"]])
