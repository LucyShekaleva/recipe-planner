"""Фильтры и сортировка рецептов (ТЗ 4.5 и 4.7)."""

from dataclasses import dataclass, field, replace

from app.allergens import recipe_allergens
from app.formatting import round_half_up
from app.profiles import BASIC_DIET
from app.recipes import filter_by_equipment


@dataclass(frozen=True)
class Filters:
    """Выбранные фильтры. Значение по умолчанию — фильтр выключен."""

    equipment: list[str] | None = None
    max_cost: int | None = None
    max_minutes: int | None = None
    max_calories: int | None = None
    diet: str = BASIC_DIET
    allergies: list[str] = field(default_factory=list)


# Поле фильтра -> как он называется на экране
TITLES = {
    "equipment": "Кухонная техника",
    "max_cost": "Цена порции",
    "max_minutes": "Время",
    "max_calories": "Калории",
    "diet": "Тип питания",
    "allergies": "Аллергии",
}


def shown_cost(recipe):
    """Стоимость порции в целых рублях — та, что видит пользователь."""
    return round_half_up(round(recipe["cost_per_serving"], 6))


def fits_diet(recipe, diet):
    if diet == BASIC_DIET:
        return True
    # Веганское блюдо подходит и вегетарианцу, даже если второй отметки нет
    return diet in recipe["diets"] or "веган" in recipe["diets"]


def apply_filters(recipes, filters):
    """Рецепты, которые подходят под все фильтры. Нужны рецепты с cost_per_serving."""
    if filters.equipment is not None:
        recipes = filter_by_equipment(recipes, filters.equipment)
    allergies = set(filters.allergies)
    return [
        recipe for recipe in recipes
        if (filters.max_cost is None or shown_cost(recipe) <= filters.max_cost)
        and (filters.max_minutes is None or recipe["ready_in_minutes"] <= filters.max_minutes)
        and (filters.max_calories is None or recipe["calories_per_serving"] <= filters.max_calories)
        and fits_diet(recipe, filters.diet)
        and not (allergies and allergies & recipe_allergens(recipe))
    ]


def sort_by_cost(recipes):
    """Сначала дешёвые; одинаковая цена на экране — сначала быстрые."""
    return sorted(recipes, key=lambda recipe: (shown_cost(recipe), recipe["ready_in_minutes"]))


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
