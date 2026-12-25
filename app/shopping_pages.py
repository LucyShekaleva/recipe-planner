"""Страницы сайта: список покупок и кнопка «В список покупок»."""

from typing import Annotated
from urllib.parse import urlencode

from fastapi import APIRouter, Form, HTTPException, Request

from app import purchases, shopping
from app.account_pages import redirect
from app.profiles import BUDGET_PERIODS, get_profile
from app.recipes import MAX_SERVINGS, MIN_SERVINGS, get_recipe
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)


def user_list(user):
    return shopping.get_list(user["id"], get_profile(user["id"])["products"])


@router.post("/recipes/{recipe_id}/shopping")
def add_to_list(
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
    shopping.set_recipe(user["id"], recipe, servings)

    params = {"servings": servings}
    if budget in BUDGET_PERIODS:
        params["budget"] = budget
    return redirect(f"/recipes/{recipe_id}?{urlencode(params)}")


@router.get("/shopping")
def shopping_page(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return templates.TemplateResponse(
        request,
        "shopping.html",
        {**user_list(user), "purchase_units": purchases.UNITS},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/shopping/bought")
def save_bought(request: Request, bought: Annotated[list[str] | None, Form()] = None):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    # Отмечать можно только то, что есть в списке: форму можно подделать
    in_list = {row["product"] for row in user_list(user)["products"]}
    shopping.save_bought(user["id"], in_list & set(bought or []))
    return redirect("/shopping")


@router.post("/shopping/clear")
def clear_list(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    shopping.clear(user["id"])
    return redirect("/shopping")


@router.post("/shopping/recipes/{recipe_id}/delete")
def remove_from_list(request: Request, recipe_id: int):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    shopping.remove_recipe(user["id"], recipe_id)
    return redirect("/shopping")
