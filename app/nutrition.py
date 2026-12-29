"""Калории, белки, жиры, углеводы и сахар рецепта по составу (ТЗ 3.4 и 4.15).

Сколько ккал, БЖУ и сахара в 100 г продукта — в data/nutrition.json, источник указан
у каждого. Считаем по сырым продуктам. Если продукта в файле нет, он в сумму
не входит, а рецепт показывается как «от N ккал» — так же, как с неизвестной ценой.
"""

from app import db
from app.formatting import round_half_up

NUTRITION_FILE = db.DATA_DIR / "nutrition.json"
# Эти поля рецепта можно не заполнять: пустые сайт считает сам
FIELDS = ["calories_per_serving", "sugar_per_serving_g", "calories_per_100g"]
MACROS = ["protein_g", "fat_g", "carbs_g"]  # углеводы — без клетчатки, как на упаковках


def load_nutrition(own=None):
    """Таблица продуктов. own — свои товары автора рецепта: указанное им важнее."""
    table = {item["product"]: item for item in db.read_json(NUTRITION_FILE)}
    for product, info in (own or {}).items():
        merged = {**table.get(product, {}), **info}
        if "kcal" in merged:  # без калорий от веса штуки толку нет
            table[product] = merged
    return table


# Колонка своего товара -> название в таблице продуктов
OWN_COLUMNS = {
    "kcal_per_100g": "kcal", "protein_per_100g": "protein_g", "fat_per_100g": "fat_g",
    "carbs_per_100g": "carbs_g", "piece_weight_g": "piece_weight_g",
}


def own_nutrition(connection, user_id):
    """Что указано у своих товаров: {"соус": {"kcal": 120, "piece_weight_g": 400}}."""
    rows = connection.execute("SELECT * FROM user_products WHERE user_id = ?", (user_id,))
    result = {}
    for row in rows:
        info = {name: row[column] for column, name in OWN_COLUMNS.items() if row[column] is not None}
        if "kcal" not in info and all(name in info for name in MACROS):
            # Калории не указали, но они следуют из БЖУ: 4, 9 и 4 ккал в грамме
            info["kcal"] = 4 * info["protein_g"] + 9 * info["fat_g"] + 4 * info["carbs_g"]
        result[row["product"]] = info
    return result


def weight_g(ingredient, info):
    """Вес ингредиента в граммах. Вес штуки неизвестен — None."""
    if ingredient["unit"] == "г":
        return ingredient["amount"]
    if ingredient["unit"] == "мл":  # плотность не указана — считаем как у воды
        return ingredient["amount"] * info.get("density", 1)
    piece = info.get("piece_weight_g")
    return ingredient["amount"] * piece if piece else None


def unknown_products(ingredients, table, needed=("kcal",)):
    """Продукты, для которых не посчитать калории (needed — или БЖУ), без повторов."""
    result = []
    for item in ingredients:
        product = db.product_key(item["name"])
        if product in db.FREE_PRODUCTS:
            continue
        info = table.get(product)
        if (
            info is None or weight_g(item, info) is None
            or any(info.get(name) is None for name in needed)
        ):
            result.append(product)
    return list(dict.fromkeys(result))


def calculate(ingredients, servings, table):
    """Калории, БЖУ и сахар порции из состава: {"calories_per_serving": 310, ...}.

    Калории на 100 г — на 100 г всех продуктов вместе с водой: сколько воды
    выкипит, мы не знаем. Продукты, которых нет в таблице, не учитываются.
    """
    calories = sugar = weight = 0
    macros = dict.fromkeys(MACROS, 0)
    for item in ingredients:
        product = db.product_key(item["name"])
        if product in db.FREE_PRODUCTS:
            weight += weight_g(item, {}) or 0
            continue
        info = table.get(product)
        grams = weight_g(item, info) if info else None
        if grams is None:
            continue
        weight += grams
        calories += grams * info["kcal"] / 100
        for name in MACROS:
            macros[name] += grams * (info.get(name) or 0) / 100
        sugar += grams * (info.get("sugar_g") or 0) / 100  # сахар неизвестен — считаем 0
    return {
        "calories_per_serving": round_half_up(calories / servings),
        "sugar_per_serving_g": round_half_up(sugar / servings),
        "calories_per_100g": round_half_up(calories * 100 / weight) if weight else 0,
        **{name: round(value / servings, 1) for name, value in macros.items()},
    }


def fill(data):
    """Дописывает в рецепт то, что пользователь не указал, и запоминает, что посчитано.

    При чтении рецепта эти поля считаются заново (refresh): у своего товара могли
    появиться калории. В базу пишем число только потому, что колонка обязательная.
    """
    empty = [field for field in FIELDS if data[field] is None]
    counted = calculate(data["ingredients"], data["servings"], load_nutrition()) if empty else {}
    return {
        **data,
        **{field: counted[field] for field in empty},
        "calculated_fields": ",".join(empty),
    }


def refresh(connection, recipe):
    """Считает БЖУ и поля, которые автор не указал, по сегодняшним данным о продуктах."""
    fields = recipe["calculated_fields"]
    ingredients = recipe["ingredients"]
    table = load_nutrition(own_nutrition(connection, recipe["owner_id"]))
    counted = calculate(ingredients, recipe["servings"], table)
    recipe.update({field: counted[field] for field in [*fields, *MACROS]})
    recipe["unknown_calories"] = (
        unknown_products(ingredients, table) if "calories_per_serving" in fields else []
    )
    recipe["unknown_macros"] = unknown_products(ingredients, table, ["kcal", *MACROS])


def is_incomplete(recipe):
    """Калории посчитаны не по всем продуктам: на самом деле их больше."""
    return bool(recipe["unknown_calories"])


def calories_text(recipe):
    """Калории порции для экрана: «310 ккал», «≈ 310 ккал», «от 250 ккал»."""
    value = recipe["calories_per_serving"]
    if is_incomplete(recipe):
        return f"от {value} ккал на порцию" if value else "калории неизвестны"
    if "calories_per_serving" in recipe["calculated_fields"]:
        return f"≈ {value} ккал на порцию"
    return f"{value} ккал на порцию"


def macros_text(recipe):
    """БЖУ порции для экрана: «Белки 12 г · жиры 9 г · углеводы 30 г»."""
    values = [recipe[name] for name in MACROS]
    if recipe["unknown_macros"] and not any(values):
        return "Белки, жиры и углеводы неизвестны"
    prefix = "от " if recipe["unknown_macros"] else ""
    return " · ".join(
        f"{title} {prefix}{round_half_up(value)} г"
        for title, value in zip(("Белки", "жиры", "углеводы"), values)
    )
