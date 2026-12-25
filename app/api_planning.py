"""Ручки API: настройки, приготовленные блюда, бюджет и список покупок.

Расчёты общие с сайтом: они в profiles.py, spending.py и shopping.py.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response

from app import db, prices, profiles, shopping, spending
from app.api_common import MAX_ID, NOT_FOUND, UNAUTHORIZED, CurrentUser, find_recipe_or_404
from app.recipes import scale_ingredients
from app.schemas import (
    BoughtIn,
    Budget,
    CookedDish,
    CookedDishIn,
    CookedDishList,
    ErrorResponse,
    Settings,
    ShoppingList,
    ShoppingRecipeIn,
)

router = APIRouter()


def product_names(names):
    """Названия маленькими буквами, без повторов, по алфавиту."""
    return sorted({db.product_key(name) for name in names})


# ---------- Настройки ----------


@router.get("/api/me/settings", response_model=Settings, responses=UNAUTHORIZED, tags=["Настройки"])
def api_get_settings(user: CurrentUser):
    """Мои настройки. Ещё не сохраняли — значения по умолчанию."""
    return profiles.get_profile(user["id"])


@router.put("/api/me/settings", response_model=Settings, responses=UNAUTHORIZED, tags=["Настройки"])
def api_save_settings(data: Settings, user: CurrentUser):
    """Заменить настройки целиком: нужны все поля, даже если меняется одно."""
    products = product_names(data.products)
    unknown = profiles.unknown_products(user["id"], products)
    if unknown:
        raise HTTPException(status_code=422, detail=f"Нет таких продуктов: {', '.join(unknown)}")
    allergies = [item for item in profiles.ALLERGIES if item in data.allergies]
    profiles.save_profile(
        user["id"], data.diet, allergies, products,
        data.budget_amount, data.budget_period,
        data.goal, data.calories_min, data.calories_max,
    )
    return profiles.get_profile(user["id"])


# ---------- Траты и бюджет ----------


@router.get(
    "/api/cooked-dishes", response_model=CookedDishList, responses=UNAUTHORIZED, tags=["Траты"]
)
def api_list_dishes(user: CurrentUser):
    """Последние 50 приготовленных блюд, новые сверху."""
    dishes = spending.list_dishes(user["id"])
    return {"total": len(dishes), "items": dishes}


@router.post(
    "/api/cooked-dishes",
    status_code=201,
    response_model=CookedDish,
    responses={**UNAUTHORIZED, **NOT_FOUND},
    tags=["Траты"],
)
def api_add_dish(data: CookedDishIn, user: CurrentUser):
    """Записать приготовленное блюдо. Дату и стоимость сервер ставит сам."""
    recipe = find_recipe_or_404(data.recipe_id)
    _, cost, _ = prices.with_costs(
        scale_ingredients(recipe, data.servings), data.servings, prices.load_prices(user["id"])
    )
    return spending.add_dish(user["id"], recipe, data.servings, cost)


@router.delete(
    "/api/cooked-dishes/{dish_id}",
    status_code=204,
    responses={**UNAUTHORIZED, 404: {"model": ErrorResponse, "description": "Записи нет"}},
    tags=["Траты"],
)
def api_delete_dish(dish_id: int, user: CurrentUser):
    """Удалить запись о блюде. Чужая запись — тоже 404."""
    if abs(dish_id) > MAX_ID or not spending.remove_dish(user["id"], dish_id):
        raise HTTPException(status_code=404, detail="Запись не найдена")
    return Response(status_code=204)


@router.get("/api/budget", response_model=Budget, responses=UNAUTHORIZED, tags=["Траты"])
def api_get_budget(
    user: CurrentUser,
    period: Annotated[
        Literal[tuple(profiles.BUDGET_PERIODS)] | None,
        Query(description="Не указан — период из настроек"),
    ] = None,
):
    """Бюджет за период: сколько всего, потрачено и осталось."""
    status = spending.budget_status(user["id"], period)
    if status is None:  # бюджет не задан, но траты показать можно
        period = period or profiles.get_profile(user["id"])["budget_period"]
        spent = spending.spent(user["id"], period)
        return {"period": period, "total": None, "spent": spent, "left": None}
    return status


# ---------- Список покупок ----------


def my_list(user):
    return shopping.get_list(user["id"], profiles.get_profile(user["id"])["products"])


@router.get(
    "/api/shopping-list", response_model=ShoppingList, responses=UNAUTHORIZED, tags=["Покупки"]
)
def api_get_shopping_list(user: CurrentUser):
    """Мой список покупок: блюда, продукты для них и суммы."""
    result = my_list(user)
    return {
        "recipes": result["recipes"],
        "products": [
            {
                **row,
                "cost": None if row["cost"] is None else round(row["cost"], 2),
                "amounts": [
                    {**part, "amount": round(part["amount"], 2)} for part in row["amounts"]
                ],
            }
            for row in result["products"]
        ],
        "at_home": result["at_home"],
        "total_cost": round(result["total"], 2),
        "left_cost": round(result["left"], 2),
        "unknown_prices": result["unknown_prices"],
    }


@router.delete("/api/shopping-list", status_code=204, responses=UNAUTHORIZED, tags=["Покупки"])
def api_clear_shopping_list(user: CurrentUser):
    """Очистить список. Он уже пустой — тоже 204."""
    shopping.clear(user["id"])
    return Response(status_code=204)


@router.put(
    "/api/shopping-list/recipes/{recipe_id}",
    status_code=204,
    responses={**UNAUTHORIZED, **NOT_FOUND},
    tags=["Покупки"],
)
def api_put_shopping_recipe(recipe_id: int, data: ShoppingRecipeIn, user: CurrentUser):
    """Добавить блюдо в список или поменять у него число порций."""
    shopping.set_recipe(user["id"], find_recipe_or_404(recipe_id), data.servings)
    return Response(status_code=204)


@router.delete(
    "/api/shopping-list/recipes/{recipe_id}",
    status_code=204,
    responses={**UNAUTHORIZED, **NOT_FOUND},
    tags=["Покупки"],
)
def api_remove_shopping_recipe(recipe_id: int, user: CurrentUser):
    """Убрать блюдо из списка. Его там не было — тоже 204."""
    find_recipe_or_404(recipe_id)
    shopping.remove_recipe(user["id"], recipe_id)
    return Response(status_code=204)


@router.put("/api/shopping-list/bought", status_code=204, responses=UNAUTHORIZED, tags=["Покупки"])
def api_save_bought(data: BoughtIn, user: CurrentUser):
    """Отметить купленное. Присылается весь набор отметок, прежние заменяются."""
    products = product_names(data.products)
    in_list = {row["product"] for row in my_list(user)["products"]}
    unknown = [name for name in products if name not in in_list]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Нет в списке покупок: {', '.join(unknown)}")
    shopping.save_bought(user["id"], products)
    return Response(status_code=204)
