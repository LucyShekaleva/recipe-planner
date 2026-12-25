"""Страницы сайта: кнопка «Приготовила» и список трат."""

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request

from app import prices, spending
from app.account_pages import redirect
from app.profiles import BUDGET_PERIODS
from app.recipes import MAX_SERVINGS, MIN_SERVINGS, get_recipe, scale_ingredients
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)


@router.post("/recipes/{recipe_id}/cooked")
def cook(
    request: Request,
    recipe_id: int,
    servings: Annotated[int, Form(ge=MIN_SERVINGS, le=MAX_SERVINGS)],
    budget: Annotated[str, Form()] = "",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    recipe = get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    # Стоимость считаем сами, а не берём из формы: форму можно подделать
    _, cost, _ = prices.with_costs(
        scale_ingredients(recipe, servings), servings, prices.load_prices(user["id"])
    )
    spending.add_dish(user["id"], recipe, servings, cost)

    params = {"servings": servings, "cooked": 1}
    if budget in BUDGET_PERIODS:
        params["budget"] = budget
    return redirect(f"/recipes/{recipe_id}?{urlencode(params)}")


@router.get("/spending")
def spending_page(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return templates.TemplateResponse(
        request,
        "spending.html",
        {
            "dishes": spending.list_dishes(user["id"]),
            "spent": {period: spending.spent(user["id"], period) for period in BUDGET_PERIODS},
            "budgets": {
                period: spending.budget_status(user["id"], period) for period in BUDGET_PERIODS
            },
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/spending/{dish_id}/delete")
def delete_dish(request: Request, dish_id: int):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    spending.remove_dish(user["id"], dish_id)
    return redirect("/spending")
