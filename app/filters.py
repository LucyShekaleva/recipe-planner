"""Фильтры и сортировка рецептов (ТЗ 4.5 и 4.7)."""

from dataclasses import dataclass, field, replace

from app import db
from app.allergens import recipe_allergens
from app.formatting import round_half_up
from app.profiles import BASIC_DIET
from app.recipes import EQUIPMENT, filter_by_equipment, suits_meal


MAX_MISSING = 2  # больше не хватает — рецепт не показываем (ТЗ 4.6)


@dataclass(frozen=True)
class Filters:
    """Выбранные фильтры. Значение по умолчанию — фильтр выключен."""

    equipment: list[str] | None = None
    max_cost: int | None = None
    max_minutes: int | None = None
    max_calories: int | None = None
    meal: str | None = None  # завтрак, обед, ужин или перекус
    diet: str = BASIC_DIET
    allergies: list[str] = field(default_factory=list)
    have: list[str] = field(default_factory=list)  # какие продукты есть сейчас
    always_have: list[str] = field(default_factory=list)  # из профиля, сам рецепты не отбирает


# Поле фильтра -> как он называется на экране
TITLES = {
    "meal": "Приём пищи",
    "equipment": "Кухонная техника",
    "max_cost": "Цена порции",
    "max_minutes": "Время",
    "max_calories": "Калории",
    "diet": "Тип питания",
    "allergies": "Аллергии",
    "have": "Мои продукты",
}


def shown_cost(recipe):
    """Стоимость порции в целых рублях — та, что видит пользователь."""
    return round_half_up(round(recipe["cost_per_serving"], 6))


def fits_diet(recipe, diet):
    if diet == BASIC_DIET:
        return True
    # Веганское блюдо подходит и вегетарианцу, даже если второй отметки нет
    return diet in recipe["diets"] or "веган" in recipe["diets"]


def add_missing(recipe, available):
    """Добавляет рецепту missing — чего не хватает — и missing_cost, сколько это стоит."""
    missing = [
        item for item in recipe["priced_ingredients"]
        if db.product_key(item["name"]) not in available
    ]
    return {
        **recipe,
        "missing": list(dict.fromkeys(item["name"] for item in missing)),  # без повторов
        "missing_cost": sum(item["cost"] or 0 for item in missing),  # без неизвестных цен
    }


def apply_filters(recipes, filters):
    """Рецепты, которые подходят под все фильтры. Нужны рецепты с cost_per_serving."""
    if filters.equipment is not None:
        recipes = filter_by_equipment(recipes, filters.equipment)
    if filters.have:
        available = {
            db.product_key(name) for name in [*filters.have, *filters.always_have]
        } | db.FREE_PRODUCTS
        recipes = [add_missing(recipe, available) for recipe in recipes]
    allergies = set(filters.allergies)
    return [
        recipe for recipe in recipes
        if (filters.max_cost is None or shown_cost(recipe) <= filters.max_cost)
        and (filters.max_minutes is None or recipe["ready_in_minutes"] <= filters.max_minutes)
        # Калории известны не полностью — нельзя обещать, что их не больше
        and (filters.max_calories is None or (
            recipe["calories_per_serving"] <= filters.max_calories
            and not recipe["unknown_calories"]
        ))
        and (filters.meal is None or suits_meal(recipe, filters.meal))
        and fits_diet(recipe, filters.diet)
        and not (allergies and allergies & recipe_allergens(recipe))
        and len(recipe["missing"]) <= MAX_MISSING
    ]


def sort_by_cost(recipes):
    """Сначала дешёвые; одинаковая цена на экране — сначала быстрые.

    Если выбраны продукты, впереди те рецепты, для которых меньше докупать.
    """
    return sorted(
        recipes,
        key=lambda recipe: (
            len(recipe["missing"]), shown_cost(recipe), recipe["ready_in_minutes"],
        ),
    )


def describe(filters):
    """Что выбрано в свёрнутых фильтрах, по-русски: ["до 40 ₽", "веган"].

    Продукты и приём пищи не называем: их видно на странице и так.
    """
    parts = []
    if filters.max_cost is not None:
        parts.append(f"до {filters.max_cost} ₽")
    if filters.max_minutes is not None:
        parts.append(f"до {filters.max_minutes} мин")
    if filters.max_calories is not None:
        parts.append(f"до {filters.max_calories} ккал")
    if filters.diet != BASIC_DIET:
        parts.append(filters.diet)
    if filters.allergies:
        parts.append(f"аллергии: {', '.join(filters.allergies)}")
    if filters.equipment is not None and set(filters.equipment) != set(EQUIPMENT):
        parts.append(f"техника: {', '.join(filters.equipment) or 'никакой'}")
    return parts


def what_to_relax(recipes, filters):
    """Подсказка, когда ничего не нашлось: без какого фильтра рецепты появятся.

    Аллергии не предлагаем: отключать их ради рецепта опасно.
    """
    off = Filters()
    return [
        title for name, title in TITLES.items()
        if name != "allergies"
        and getattr(filters, name) != getattr(off, name)
        and apply_filters(recipes, replace(filters, **{name: getattr(off, name)}))
    ]
