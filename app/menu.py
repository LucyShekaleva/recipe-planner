"""Меню на неделю: 7 дней, завтрак, обед, ужин и перекусы (ТЗ 4.8, история — 4.11).

Сначала берём самые дешёвые блюда, а потом меняем повторы на другие рецепты,
пока хватает недельного бюджета. Не хватает даже на самые дешёвые — так и говорим.
Перекусы добавляются, если в профиле указана нижняя граница калорий и до неё далеко.
Если указана верхняя, блюда в слишком сытных днях меняются на более лёгкие.
"""

import random
from collections import Counter
from contextlib import closing
from datetime import date, timedelta

from app import db, filters, prices, profiles, shopping, spending
from app.formatting import round_half_up
from app.recipes import MEALS, load_recipes, scale_ingredients, suits_meal

DAYS = 7
MAX_MENU_SERVINGS = 10
MAIN_MEALS = ["завтрак", "обед", "ужин"]
SNACK = "перекус"
SNACK_PLACES = ["перекус 1", "перекус 2", "перекус 3"]  # больше трёх в день не предлагаем
PLACES = [*MAIN_MEALS, *SNACK_PLACES]
ENOUGH_CALORIES = 100  # без верхней границы перекус может перейти нижнюю не больше чем на столько
SNACK_CALORIES = 350  # столько ккал примерно в одном перекусе
MAIN_SHARE = 0.65  # какая часть бюджета точно остаётся основным блюдам
ATTEMPTS = 5  # сколько раз искать меню, где денег хватит и на перекусы
SHUFFLES = 300  # сколько раз перемешать дни в поисках порядка без повторов рядом


def rubles(value):
    """Целые рубли, как на экране."""
    return round_half_up(round(value, 6))


def with_dish_cost(recipes, servings, user_id=None):
    """Добавляет рецептам dish_cost — стоимость блюда на servings порций — и unknown_prices.

    Продукты без цены в dish_cost не входят. user_id — учесть свои цены пользователя.
    """
    price_list = prices.load_prices(user_id)
    result = []
    for recipe in recipes:
        priced, cost, _ = prices.with_costs(
            scale_ingredients(recipe, servings), servings, price_list
        )
        known = [
            item for item in priced
            if item["cost"] is not None and db.product_key(item["name"]) not in db.FREE_PRODUCTS
        ]
        result.append({
            **recipe, "missing": [], "dish_cost": cost, "unknown_prices": prices.unknown(priced),
            "known_items": len(known),
        })
    return result


def for_planning(recipes):
    """Стоимость для подбора меню: продукт без цены считается по средней цене остальных.

    Иначе рецепты с неизвестными ценами казались бы дешёвыми, и меню состояло бы из них.
    Настоящая стоимость (без неизвестных) остаётся в known_cost: её и запоминаем в меню.
    """
    known = [recipe for recipe in recipes if recipe["known_items"]]
    average = (
        sum(recipe["dish_cost"] / recipe["known_items"] for recipe in known) / len(known)
        if known else 0
    )
    result = []
    for recipe in recipes:
        per_item = (
            recipe["dish_cost"] / recipe["known_items"] if recipe["known_items"] else average
        )
        result.append({
            **recipe,
            "known_cost": recipe["dish_cost"],
            "dish_cost": recipe["dish_cost"] + per_item * len(recipe["unknown_prices"]),
        })
    return result


def find_candidates(recipes, profile):
    """Приём пищи -> рецепты, которые подходят по типу питания, аллергиям и рамкам калорий."""
    suitable = filters.apply_filters(
        recipes, filters.Filters(diet=profile["diet"], allergies=profile["allergies"])
    )
    if profile["calories_min"] is not None or profile["calories_max"] is not None:
        # Рамки не проверить, если калории блюда известны не полностью
        suitable = [recipe for recipe in suitable if not recipe["unknown_calories"]]
    return {
        meal: [recipe for recipe in suitable if suits_meal(recipe, meal)]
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

    # 1. Убираем повторы, начиная с самых дешёвых замен. Рецепты с полной стоимостью — первыми
    while True:
        swaps = [
            (bool(new.get("unknown_prices")), new["dish_cost"] - old["dish_cost"],
             random.random(), meal, index, new)
            for meal, dishes in menu.items()
            for index, old in enumerate(dishes)
            for new in candidates[meal]
            if count[new["id"]] + 1 < count[old["id"]] and fits(old, new)
        ]
        if not swaps:
            break
        *_, meal, index, new = min(swaps, key=lambda item: item[:3])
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
        # Если есть рецепты с полной стоимостью — выбираем среди них
        complete = [new for new in options if not new.get("unknown_prices")]
        if old.get("unknown_prices") and complete:
            new = random.choice(complete)
        else:
            new = random.choice([old, *(complete or options)])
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


def day_calories(menu, day):
    return sum(dishes[day]["calories_per_serving"] for dishes in menu.values())


def calories_check(calories, low, high):
    """Где калории дня относительно рамок: ниже, в рамках, выше; рамок нет — None."""
    if low is None and high is None:
        return None
    if low is not None and calories < low:
        return "ниже"
    if high is not None and calories > high:
        return "выше"
    return "в рамках"


def add_snacks(menu, snacks, low, high=None, money=None):
    """Добирает перекусами калории до нижней границы: {день: [рецепты]}, дни с нуля.

    Начинаем с самых голодных дней. Верхнюю границу перекус не переходит.
    money — сколько можно потратить; None — без ограничений.
    Если деньги ограничены, выбираем перекусы подешевле.
    """
    chosen = {day: [] for day in range(DAYS)}
    if low is None:
        return chosen
    calories = {
day: day_calories(menu, day) for day in range(DAYS)}
    count = Counter()
    spent = 0
    unfinished = set(range(DAYS))
    while unfinished:
        day = min(unfinished, key=lambda item: calories[item])
        lack = low - calories[day]
        options = [
            snack for snack in snacks
            if snack not in chosen[day]
            and (
                snack["calories_per_serving"] <= lack + ENOUGH_CALORIES if high is None
                else calories[day] + snack["calories_per_serving"] <= high
            )
            and (money is None or rubles(spent + snack["dish_cost"]) <= money)
        ]
        if lack <= 0 or len(chosen[day]) == len(SNACK_PLACES) or not options:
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


def fit_calories(menu, candidates, high, budget):
    """Меняет блюда в днях, где калорий больше верхней границы, на более лёгкие.

    Замена не выводит меню за бюджет. Если меню и так дороже бюджета,
    можно менять только на блюда не дороже прежних.
    """
    if high is None:
        return menu
    total = dishes_cost(menu.values())
    count = Counter(recipe["id"] for dishes in menu.values() for recipe in dishes)
    for day in range(DAYS):
        while (calories := day_calories(menu, day)) > high:
            today = {dishes[day]["id"] for dishes in menu.values()}
            swaps = []
            for meal, dishes in menu.items():
                old = dishes[day]
                for new in candidates[meal]:
                    extra = new["dish_cost"] - old["dish_cost"]
                    lighter = old["calories_per_serving"] - new["calories_per_serving"]
                    if lighter <= 0:
                        continue
                    if extra > 0 and budget is not None and rubles(total + extra) > budget:
                        continue
                    after = calories - lighter
                    # Сначала замены, после которых день в рамках: из них — дешевле и
                    # без повторов. Таких нет — та, что убирает больше всего калорий.
                    swaps.append((
                        (after > high, after if after > high else 0, extra,
                         new["id"] in today, count[new["id"]], random.random()),
                        meal, old, new, extra,
                    ))
            if not swaps:
                break  # легче ничего нет: день так и останется выше границы
            _, meal, old, new, extra = min(swaps, key=lambda item: item[0])
            menu[meal][day] = new
            count[old["id"]] -= 1
            count[new["id"]] += 1
            total += extra
    return menu


def plan_week(candidates, budget, low=None, high=None):
    """Блюда и перекусы в рамках бюджета и калорий: (меню, перекусы по дням)."""
    snacks = candidates[SNACK]
    main = {meal: candidates[meal] for meal in MAIN_MEALS}
    limit = budget
    for _ in range(ATTEMPTS):
        menu = fit_calories(spread_over_days(choose_dishes(main, limit)), main, high, limit)
        chosen = add_snacks(menu, snacks, low, high)
        snacks_cost = dishes_cost(chosen.values())
        if budget is None or rubles(dishes_cost(menu.values()) + snacks_cost) <= budget:
            return menu, chosen
        # Основные блюда подешевле, чтобы хватило на перекусы. Но не до предела:
        # иначе всю неделю пришлось бы есть одно и то же.
        limit = max(budget - snacks_cost, budget * MAIN_SHARE)
    # На все перекусы денег нет: покупаем, сколько получится
    return menu, add_snacks(
        menu, snacks, low, high, money=budget - dishes_cost(menu.values())
    )


# ---------- Недели ----------


def monday(day=None):
    """Понедельник недели, в которую входит day (по умолчанию — сегодня)."""
    day = day or date.today()
    return day - timedelta(days=day.weekday())


def current_week():
    return monday()


def editable_weeks():
    """Недели, меню которых можно составлять и менять: текущая и следующая."""
    week = current_week()
    return [week, week + timedelta(days=DAYS)]


def is_editable(week):
    return week in editable_weeks()


# ---------- База ----------


def dish_row(user_id, week, day, meal, recipe):
    """Строка блюда для week_menu_dishes: рецепт запоминается целиком."""
    return (
        user_id, week.isoformat(), day, meal, recipe["id"],
        recipe["title"], recipe["calories_per_serving"], recipe.get("known_cost", recipe["dish_cost"]),
    )


INSERT_DISH = (
    "INSERT OR REPLACE INTO week_menu_dishes"
    " (user_id, week, day, meal, recipe_id, title, calories_per_serving, cost)"
    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
)


def save_budget(connection, user_id, week, profile):
    """Запоминает бюджет недели: в истории он останется таким, каким был при плане."""
    connection.execute(
        "UPDATE week_menus SET week_budget = ? WHERE user_id = ? AND week = ?",
        (week_budget(profile), user_id, week.isoformat()),
    )


def create_menu(user_id, servings, week):
    """Составляет меню на неделю, прежнее меню этой недели заменяется."""
    profile = profiles.get_profile(user_id)
    candidates = find_candidates(
        for_planning(with_dish_cost(load_recipes(), servings, user_id)), profile
    )
    menu, snacks = plan_week(
        candidates, week_budget(profile), profile["calories_min"], profile["calories_max"]
    )
    rows = [
        dish_row(user_id, week, day, meal, recipe)
        for meal, dishes in menu.items()
        for day, recipe in enumerate(dishes, start=1)
    ] + [
        dish_row(user_id, week, day + 1, place, recipe)
        for day, recipes in snacks.items()
        for place, recipe in zip(SNACK_PLACES, recipes)
    ]
    with closing(db.connect()) as connection, connection:
        delete_week(connection, user_id, week)
        connection.execute(
            "INSERT INTO week_menus (user_id, week, servings, week_budget) VALUES (?, ?, ?, ?)",
            (user_id, week.isoformat(), servings, week_budget(profile)),
        )
        connection.executemany(INSERT_DISH, rows)


def delete_week(connection, user_id, week):
    connection.execute(  # блюда удаляются каскадом
        "DELETE FROM week_menus WHERE user_id = ? AND week = ?", (user_id, week.isoformat())
    )


def delete_menu(user_id, week):
    with closing(db.connect()) as connection, connection:
        delete_week(connection, user_id, week)


def read_menu(user_id, week):
    """Сохранённое меню: (строка недели, {(день, приём пищи): строка блюда}) или None."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT * FROM week_menus WHERE user_id = ? AND week = ?",
            (user_id, week.isoformat()),
        ).fetchone()
        if row is None:
            return None
        dishes = connection.execute(
            "SELECT * FROM week_menu_dishes WHERE user_id = ? AND week = ?",
            (user_id, week.isoformat()),
        ).fetchall()
    return dict(row), {(dish["day"], dish["meal"]): dict(dish) for dish in dishes}


def list_weeks(user_id):
    """Недели, на которые есть меню, — сначала новые."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT week FROM week_menus WHERE user_id = ? ORDER BY week DESC", (user_id,)
        ).fetchall()
    return [date.fromisoformat(row["week"]) for row in rows]


def list_menus(user_id):
    """История: неделя, на сколько человек, стоимость плана и бюджет."""
    result = []
    for week in list_weeks(user_id):
        menu = get_menu(user_id, week)
        result.append({
            "week": week,
            "editable": menu["editable"],
            "servings": menu["servings"],
            "total_cost": menu["total_cost"],
            "week_budget": menu["week_budget"],
            "left": menu["left"],
        })
    return result


def get_menu(user_id, week):
    """Меню недели с ценами по дням и остатком бюджета. Меню нет — None.

    Текущая и следующая недели считаются по свежим ценам и рецептам.
    fits_profile = False — блюдо больше не подходит: после составления меню
    поменялись аллергии, тип питания или сам рецепт.
    Прошлые недели — план: блюда, стоимость и бюджет такие, какими их запомнили.
    """
    saved = read_menu(user_id, week)
    if saved is None:
        return None
    header, places = saved
    servings = header["servings"]
    editable = is_editable(week)
    profile = profiles.get_profile(user_id)
    recipes = {
        recipe["id"]: recipe for recipe in with_dish_cost(load_recipes(), servings, user_id)
    }
    suitable = {
        recipe["id"]
        for meal_recipes in find_candidates(list(recipes.values()), profile).values()
        for recipe in meal_recipes
    }

    today = date.today()

    def show(dish):
        """Блюдо для ответа: свежее — для недель, которые можно менять, иначе запомненное."""
        if dish is None:
            return None
        recipe = recipes.get(dish["recipe_id"])
        if editable:
            return recipe and {
                "id": recipe["id"],
                "title": recipe["title"],
                "cost": recipe["dish_cost"],
                "calories_per_serving": recipe["calories_per_serving"],
                "unknown_prices": recipe["unknown_prices"],
                "fits_profile": recipe["id"] in suitable,
            }
        cost = dish["cost"]
        if cost is None:  # меню из старой версии: стоимость не запомнили
            cost = recipe["dish_cost"] if recipe else 0
        return {
            "id": dish["recipe_id"],
            "title": dish["title"],
            "cost": cost,
            "calories_per_serving": dish["calories_per_serving"],
            "unknown_prices": [],
            "fits_profile": None,
        }

    days = []
    for day in range(1, DAYS + 1):
        dishes = []
        for meal in PLACES:
            saved_dish = places.get((day, meal))
            recipe = show(saved_dish)
            if recipe is None and meal in SNACK_PLACES:
                continue  # перекус — по желанию, пустое место не показываем
            cooked = bool(saved_dish and saved_dish.get("cooked_dish_id"))
            dishes.append({
                "meal": meal,
                "recipe": recipe,
                "cooked": cooked,
                # «Готово» — для блюд в дни до сегодня включительно
                "can_cook": recipe is not None and not cooked
                            and week + timedelta(days=day - 1) <= today,
            })
        chosen = [dish["recipe"] for dish in dishes if dish["recipe"]]
        free = [place for place in SNACK_PLACES if show(places.get((day, place))) is None]
        calories = sum(recipe["calories_per_serving"] for recipe in chosen)
        days.append({
            "day": day,
            "date": week + timedelta(days=day - 1),
            "dishes": dishes,
            "cost": sum(recipe["cost"] for recipe in chosen),
            "calories_per_person": calories,
            "calories_check": calories_check(
                calories, profile["calories_min"], profile["calories_max"]
            ),
            # сюда можно добавить перекус
            "free_snack": free[0] if free and editable else None,
        })
    total = sum(day["cost"] for day in days)
    budget = week_budget(profile) if editable else header["week_budget"]
    # Продукты без цены во всём меню: стоимость посчитана без них
    unknown = sorted({
        product
        for day in days for dish in day["dishes"] if dish["recipe"]
        for product in dish["recipe"]["unknown_prices"]
    })
    unknown_dishes = sum(
        1 for day in days for dish in day["dishes"]
        if dish["recipe"] and dish["recipe"]["unknown_prices"]
    )
    return {
        "week": week,
        "editable": editable,
        "servings": servings,
        "days": days,
        "total_cost": total,
        "week_budget": budget,
        "left": None if budget is None else budget - rubles(total),
        "unknown_prices": unknown,
        "unknown_price_dishes": unknown_dishes,
        "calories_min": profile["calories_min"],
        "calories_max": profile["calories_max"],
    }


def replace_dish(user_id, week, day, meal):
    """Ставит другое блюдо. Возвращает False, если заменить не на что.

    Сначала ищем среди тех, что укладываются в бюджет, и берём то, с которым
    день не выйдет за верхнюю границу калорий, которого нет в этом дне и меньше
    всего в меню. Не укладывается в бюджет ни одно — самое дешёвое.
    """
    header, saved = read_menu(user_id, week)
    places = {place: dish["recipe_id"] for place, dish in saved.items()}
    servings = header["servings"]
    profile = profiles.get_profile(user_id)
    recipes = for_planning(with_dish_cost(load_recipes(), servings, user_id))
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
        today = [recipe_id for (other_day, _), recipe_id in places.items() if other_day == day]
        calories = {recipe["id"]: recipe["calories_per_serving"] for recipe in recipes}
        eaten = sum(calories.get(recipe_id, 0) for recipe_id in today)
        high = profile["calories_max"]
        new = min(affordable, key=lambda recipe: (
            high is not None and eaten + recipe["calories_per_serving"] > high,
            recipe["id"] in today, count[recipe["id"]], random.random()
        ))
    else:
        new = min(options, key=lambda recipe: recipe["dish_cost"])
    with closing(db.connect()) as connection, connection:
        connection.execute(INSERT_DISH, dish_row(user_id, week, day, meal, new))
        save_budget(connection, user_id, week, profile)
    return True


def is_cooked(user_id, week, day, meal):
    saved = read_menu(user_id, week)
    dish = saved and saved[1].get((day, meal))
    return bool(dish and dish.get("cooked_dish_id"))


def cook_dish(user_id, week, day, meal):
    """Кнопка «Готово»: блюдо меню записывается в траты.

    Сколько человек и сколько стоит — как в меню; дата — день из меню, чтобы
    вчерашний ужин, отмеченный сегодня, попал во вчера. Возвращает None, если
    записали, иначе что не так: «нет блюда», «день не наступил», «уже готово».
    """
    current = get_menu(user_id, week)
    if current is None:
        return "нет блюда"
    menu_day = current["days"][day - 1]
    dish = next((item for item in menu_day["dishes"] if item["meal"] == meal), None)
    if dish is None or dish["recipe"] is None:
        return "нет блюда"
    if dish["cooked"]:
        return "уже готово"
    if menu_day["date"] > date.today():
        return "день не наступил"
    recipe = dish["recipe"]
    with closing(db.connect()) as connection, connection:
        cooked = spending.add_dish(
            user_id, recipe, current["servings"], recipe["cost"],
            cooked_on=menu_day["date"], connection=connection,
        )
        connection.execute(
            "UPDATE week_menu_dishes SET cooked_dish_id = ?"
            " WHERE user_id = ? AND week = ? AND day = ? AND meal = ?",
            (cooked["id"], user_id, week.isoformat(), day, meal),
        )
    return None


def uncook_dish(user_id, week, day, meal):
    """«Отменить»: запись удаляется из трат. Блюдо не было отмечено — False."""
    saved = read_menu(user_id, week)
    dish = saved and saved[1].get((day, meal))
    if not dish or not dish.get("cooked_dish_id"):
        return False
    # ссылка в меню обнулится сама: ON DELETE SET NULL
    return spending.remove_dish(user_id, dish["cooked_dish_id"])


def remove_dish(user_id, week, day, meal):
    """Убирает блюдо из меню. Его там нет — ничего не делает."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "DELETE FROM week_menu_dishes"
            " WHERE user_id = ? AND week = ? AND day = ? AND meal = ?",
            (user_id, week.isoformat(), day, meal),
        )
        save_budget(connection, user_id, week, profiles.get_profile(user_id))


def send_to_shopping(user_id, week):
    """Добавляет все блюда меню в список покупок.

    Блюдо повторяется — порции складываются. Оно уже было в списке — порции
    заменяются, поэтому второе нажатие ничего не удвоит.
    """
    header, saved = read_menu(user_id, week)
    count = Counter(dish["recipe_id"] for dish in saved.values())
    for recipe in load_recipes():
        if recipe["id"] in count:
            shopping.set_recipe(user_id, recipe, header["servings"] * count[recipe["id"]])
