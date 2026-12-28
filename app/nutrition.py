"""Калории и сахар рецепта по составу (ТЗ 3.4 и 4.15).

Сколько ккал и сахара в 100 г продукта — в data/nutrition.json, источник указан
у каждого. Считаем по сырым продуктам. Если продукта в файле нет, он в сумму
не входит, а рецепт показывается как «от N ккал» — так же, как с неизвестной ценой.
"""

from app import db
from app.formatting import round_half_up

NUTRITION_FILE = db.DATA_DIR / "nutrition.json"
# Эти поля рецепта можно не заполнять: пустые сайт считает сам
FIELDS = ["calories_per_serving", "sugar_per_serving_g", "calories_per_100g"]


def load_nutrition(own=None):
    """Таблица продуктов. own — свои товары автора рецепта: указанное им важнее."""
    table = {item["product"]: item for item in db.read_json(NUTRITION_FILE)}
    for product, info in (own or {}).items():
        merged = {**table.get(product, {}), **info}
        if "kcal" in merged:  # без калорий от веса штуки толку нет
            table[product] = merged
    return table


def own_nutrition(connection, user_id):
    """Калории и вес штуки своих товаров: {"соус": {"kcal": 120, "piece_weight_g": 400}}."""
    rows = connection.execute(
        "SELECT product, kcal_per_100g AS kcal, piece_weight_g FROM user_products"
        " WHERE user_id = ?", (user_id,),
    )
    return {
        row["product"]: {key: row[key] for key in ("kcal", "piece_weight_g") if row[key] is not None}
        for row in rows
    }


def weight_g(ingredient, info):
    """Вес ингредиента в граммах. Вес штуки неизвестен — None."""
    if ingredient["unit"] == "г":
        return ingredient["amount"]
    if ingredient["unit"] == "мл":  # плотность не указана — считаем как у воды
        return ingredient["amount"] * info.get("density", 1)
    piece = info.get("piece_weight_g")
    return ingredient["amount"] * piece if piece else None


def unknown_products(ingredients, own=None):
    """Продукты, калории которых не посчитать, без повторов."""
    table = load_nutrition(own)
    result = []
    for item in ingredients:
        product = db.product_key(item["name"])
        if product in db.FREE_PRODUCTS:
            continue
        if product not in table or weight_g(item, table[product]) is None:
            result.append(product)
    return list(dict.fromkeys(result))


def calculate(ingredients, servings, own=None):
    """Калории и сахар из состава: {"calories_per_serving": 310, ...}.

    Калории на 100 г — на 100 г всех продуктов вместе с водой: сколько воды
    выкипит, мы не знаем. Продукты, которых нет в таблице, не учитываются.
    """
    table = load_nutrition(own)
    calories = sugar = weight = 0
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
        sugar += grams * (info.get("sugar_g") or 0) / 100  # сахар неизвестен — считаем 0
    return {
        "calories_per_serving": round_half_up(calories / servings),
        "sugar_per_serving_g": round_half_up(sugar / servings),
        "calories_per_100g": round_half_up(calories * 100 / weight) if weight else 0,
    }


def fill(data):
    """Дописывает в рецепт то, что пользователь не указал, и запоминает, что посчитано.

    При чтении рецепта эти поля считаются заново (refresh): у своего товара могли
    появиться калории. В базу пишем число только потому, что колонка обязательная.
    """
    empty = [field for field in FIELDS if data[field] is None]
    counted = calculate(data["ingredients"], data["servings"]) if empty else {}
    return {
        **data,
        **{field: counted[field] for field in empty},
        "calculated_fields": ",".join(empty),
    }


def refresh(connection, recipe):
    """Считает поля, которые автор не указал, по сегодняшним данным о продуктах."""
    recipe["unknown_calories"] = []
    fields = recipe["calculated_fields"]
    if not fields:
        return
    own = own_nutrition(connection, recipe["owner_id"])
    counted = calculate(recipe["ingredients"], recipe["servings"], own)
    recipe.update({field: counted[field] for field in fields})
    if "calories_per_serving" in fields:
        recipe["unknown_calories"] = unknown_products(recipe["ingredients"], own)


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
