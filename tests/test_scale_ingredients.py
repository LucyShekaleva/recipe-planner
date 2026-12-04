"""Юнит-тесты пересчёта порций (ТЗ 5.6, критерии приёмки №6 и №7)."""

from app.recipes import scale_ingredients


def make_recipe(servings, *ingredients):
    """Собирает маленький «искусственный» рецепт для теста."""
    return {
        "servings": servings,
        "ingredients": [
            {"name": name, "amount": amount, "unit": unit}
            for name, amount, unit in ingredients
        ],
    }


def test_four_servings_scaled_down_to_two():
    # Критерий №7: рецепт на 4 порции, картофель 800 г -> на 2 порции 400 г
    recipe = make_recipe(4, ("картофель", 800, "г"))

    scaled = scale_ingredients(recipe, servings=2)

    assert scaled[0]["amount"] == 400


def test_eggs_are_rounded_up():
    # Критерий №6: рецепт на 2 порции, 1 яйцо -> на 3 порции 1,5 -> 2 яйца
    recipe = make_recipe(2, ("яйца", 1, "шт"))

    scaled = scale_ingredients(recipe, servings=3)

    assert scaled[0]["amount"] == 2


def test_eggs_dividing_evenly_are_not_rounded_up():
    recipe = make_recipe(4, ("яйца", 4, "шт"))

    scaled = scale_ingredients(recipe, servings=2)

    assert scaled[0]["amount"] == 2


def test_grams_and_millilitres_are_not_rounded():
    # Точные значения нужны для проверки наличия (ТЗ 5.1), округляем только на экране
    recipe = make_recipe(2, ("соль", 1, "г"), ("молоко", 5, "мл"))

    scaled = scale_ingredients(recipe, servings=3)

    assert scaled[0]["amount"] == 1.5
    assert scaled[1]["amount"] == 7.5


def test_same_servings_keep_amounts():
    recipe = make_recipe(2, ("яйца", 3, "шт"), ("молоко", 100, "мл"))

    scaled = scale_ingredients(recipe, servings=2)

    assert [i["amount"] for i in scaled] == [3, 100]


def test_original_recipe_is_not_changed():
    recipe = make_recipe(4, ("картофель", 800, "г"))

    scale_ingredients(recipe, servings=2)

    assert recipe["ingredients"][0]["amount"] == 800
