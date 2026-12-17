"""Меню на неделю: 7 дней, завтрак, обед, ужин и перекусы (ТЗ 4.8).

Сначала берём самые дешёвые блюда, а потом меняем повторы на другие рецепты,
пока хватает недельного бюджета. Не хватает даже на самые дешёвые — так и говорим.
Перекусы добавляются, если в профиле указана норма калорий и до неё далеко.
"""

import random
from collections import Counter
from contextlib import closing

from app import db, filters, prices, profiles, shopping
from app.formatting import round_half_up
from app.recipes import DEFAULT_MEALS, MEALS, load_recipes, scale_ingredients

DAYS = 7
MAX_MENU_SERVINGS = 10
MAIN_MEALS = ["завтрак", "обед", "ужин"]
SNACK = "перекус"
SNACK_PLACES = ["перекус 1", "перекус 2", "перекус 3"]  # больше трёх в день не предлагаем
PLACES = [*MAIN_MEALS, *SNACK_PLACES]
ENOUGH_CALORIES = 100  # не хватает меньше — день уже близок к норме
SNACK_CALORIES = 350  # столько ккал примерно в одном перекусе
MAIN_SHARE = 0.65  # какая часть бюджета точно остаётся основным блюдам
ATTEMPTS = 5  # сколько раз искать меню, где денег хватит и на перекусы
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


def add_snacks(menu, snacks, goal, money=None):
    """Добирает перекусами калории до нормы: {день: [рецепты]}, дни с нуля.

    Начинаем с самых голодных дней. money — сколько можно потратить; None — без ограничений.
    Если деньги ограничены, выбираем перекусы подешевле.
    """
    chosen = {day: [] for day in range(DAYS)}
    if goal is None:
        return chosen
    calories = {
        day: sum(dishes[day]["calories_per_serving"] for dishes in menu.values())
        for day in range(DAYS)
    }
    count = Counter()
    spent = 0
    unfinished = set(range(DAYS))
    while unfinished:
        day = min(unfinished, key=lambda item: calories[item])
        lack = goal - calories[day]
        options = [
            snack for snack in snacks
            if snack not in chosen[day]
            and snack["calories_per_serving"] <= lack + ENOUGH_CALORIES
            and (money is None or rubles(spent + snack["dish_cost"]) <= money)
        ]
        if lack < ENOUGH_CALORIES or len(chosen[day]) == len(SNACK_PLACES) or not options:
            unfinished.remove(day)
            continue
        # Подходящий по калориям, но такой, которого на неделе ещё мало
        target = min(lack, SNACK_CALORIES)
        snack = min(options, key=lambda item: (
            abs(item["calories_per_serving"] - target)
            + 60 * count[item["id"]]
            + (0 if money is None else item["dish_cost"]),
            random.random(),
        ))
        chosen[day].append(snack)
        count[snack["id"]] += 1
        calories[day] += snack["calories_per_serving"]
        spent += snack["dish_cost"]
    return chosen


def dishes_cost(groups):
    return sum(recipe["dish_cost"] for recipes in groups for recipe in recipes)


def plan_week(candidates, budget, goal):
    """Блюда и перекусы в рамках бюджета: (меню, перекусы по дням)."""
    snacks = candidates[SNACK]
    main = {meal: candidates[meal] for meal in MAIN_MEALS}
    limit = budget
    for _ in range(ATTEMPTS):
        menu = spread_over_days(choose_dishes(main, limit))
        chosen = add_snacks(menu, snacks, goal)
        snacks_cost = dishes_cost(chosen.values())
        if budget is None or rubles(dishes_cost(menu.values()) + snacks_cost) <= budget:
            return menu, chosen
        # Основные блюда подешевле, чтобы хватило на перекусы. Но не до предела:
        # иначе всю неделю пришлось бы есть одно и то же.
        limit = max(budget - snacks_cost, budget * MAIN_SHARE)
    # На все перекусы денег нет: покупаем, сколько получится
    return menu, add_snacks(menu, snacks, goal, money=budget - dishes_cost(menu.values()))


# ---------- База ----------


def create_menu(user_id, servings):
    """Составляет новое меню, прежнее заменяется."""
    profile = profiles.get_profile(user_id)
    candidates = find_candidates(with_dish_cost(load_recipes(), servings), profile)
    menu, snacks = plan_week(candidates, week_budget(profile), profile["calorie_goal"])
    rows = [
        (user_id, day, meal, recipe["id"])
        for meal, dishes in menu.items()
        for day, recipe in enumerate(dishes, start=1)
    ] + [
        (user_id, day + 1, place, recipe["id"])
        for day, recipes in snacks.items()
        for place, recipe in zip(SNACK_PLACES, recipes)
    ]
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM menus WHERE user_id = ?", (user_id,))  # блюда — каскадом
        connection.execute(
            "INSERT INTO menus (user_id, servings) VALUES (?, ?)", (user_id, servings)
        )
        connection.executemany(
            "INSERT INTO menu_dishes (user_id, day, meal, recipe_id) VALUES (?, ?, ?, ?)",
            rows,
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
        for meal in PLACES:
            recipe = recipes.get(places.get((day, meal)))
            if recipe is None and meal in SNACK_PLACES:
                continue  # перекус — по желанию, пустое место не показываем
            dishes.append({"meal": meal, "recipe": recipe and {
                "id": recipe["id"],
                "title": recipe["title"],
                "cost": recipe["dish_cost"],
                "calories_per_serving": recipe["calories_per_serving"],
                "fits_profile": recipe["id"] in suitable,
            }})
        chosen = [dish["recipe"] for dish in dishes if dish["recipe"]]
        free = [place for place in SNACK_PLACES if recipes.get(places.get((day, place))) is None]
        days.append({
            "day": day,
            "dishes": dishes,
            "cost": sum(recipe["cost"] for recipe in chosen),
            "calories_per_person": sum(recipe["calories_per_serving"] for recipe in chosen),
            "free_snack": free[0] if free else None,  # сюда можно добавить перекус
        })
    total = sum(day["cost"] for day in days)
    budget = week_budget(profile)
    return {
        "servings": servings,
        "days": days,
        "total_cost": total,
        "week_budget": budget,
        "left": None if budget is None else budget - rubles(total),
        "calorie_goal": profile["calorie_goal"],
    }


def replace_dish(user_id, day, meal):
    """Ставит другое блюдо. Возвращает False, если заменить не на что.

    Сначала ищем среди тех, что укладываются в бюджет, и берём то, которого
    нет в этом дне и меньше всего в меню. Не укладывается ни одно — самое дешёвое.
    """
    servings, places = read_menu(user_id)
    profile = profiles.get_profile(user_id)
    recipes = with_dish_cost(load_recipes(), servings)
    current = places.pop((day, meal), None)
    options = [
        recipe
        for recipe in find_candidates(recipes, profile)[SNACK if meal in SNACK_PLACES else meal]
        if recipe["id"] != current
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
        today = {recipe_id for (other_day, _), recipe_id in places.items() if other_day == day}
        new = min(affordable, key=lambda recipe: (
            recipe["id"] in today, count[recipe["id"]], random.random()
        ))
    else:
        new = min(options, key=lambda recipe: recipe["dish_cost"])
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR REPLACE INTO menu_dishes (user_id, day, meal, recipe_id)"
            " VALUES (?, ?, ?, ?)",
            (user_id, day, meal, new["id"]),
        )
    return True


def remove_dish(user_id, day, meal):
    """Убирает блюдо из меню. Его там нет — ничего не делает."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "DELETE FROM menu_dishes WHERE user_id = ? AND day = ? AND meal = ?",
            (user_id, day, meal),
        )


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
