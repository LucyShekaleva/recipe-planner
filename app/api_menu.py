"""Ручки API: меню на неделю. Подбор блюд — в menu.py, он общий с сайтом."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Response

from app import menu
from app.api_common import UNAUTHORIZED, CurrentUser
from app.schemas import ErrorResponse, Menu, MenuIn

router = APIRouter(tags=["Меню"])

NO_MENU = {404: {"model": ErrorResponse, "description": "Меню ещё не составлено"}}


def menu_or_404(user):
    """Меню для ответа: суммы — до копеек."""
    result = menu.get_menu(user["id"])
    if result is None:
        raise HTTPException(status_code=404, detail="Меню ещё не составлено")
    for day in result["days"]:
        day["cost"] = round(day["cost"], 2)
        for dish in day["dishes"]:
            if dish["recipe"]:
                dish["recipe"]["cost"] = round(dish["recipe"]["cost"], 2)
    return {**result, "total_cost": round(result["total_cost"], 2)}


@router.get("/api/menu", response_model=Menu, responses={**UNAUTHORIZED, **NO_MENU})
def api_get_menu(user: CurrentUser):
    """Моё меню на неделю."""
    return menu_or_404(user)


@router.post("/api/menu", status_code=201, response_model=Menu, responses=UNAUTHORIZED)
def api_create_menu(data: MenuIn, user: CurrentUser):
    """Составить новое меню, прежнее заменяется. Блюда каждый раз могут быть разными."""
    menu.create_menu(user["id"], data.servings)
    return menu_or_404(user)


@router.delete("/api/menu", status_code=204, responses=UNAUTHORIZED)
def api_delete_menu(user: CurrentUser):
    """Удалить меню. Его нет — тоже 204."""
    menu.delete_menu(user["id"])
    return Response(status_code=204)


@router.post(
    "/api/menu/{day}/{meal}/replace",
    response_model=Menu,
    responses={
        **UNAUTHORIZED, **NO_MENU,
        409: {"model": ErrorResponse, "description": "Заменить не на что"},
    },
)
def api_replace_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
):
    """Заменить одно блюдо другим, а на пустое место — подобрать. В ответе — всё меню."""
    menu_or_404(user)
    if not menu.replace_dish(user["id"], day, meal):
        raise HTTPException(status_code=409, detail="Других подходящих рецептов нет")
    return menu_or_404(user)


@router.delete(
    "/api/menu/{day}/{meal}", status_code=204, responses={**UNAUTHORIZED, **NO_MENU}
)
def api_remove_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
):
    """Убрать блюдо или перекус из меню. Его там нет — тоже 204."""
    menu_or_404(user)
    menu.remove_dish(user["id"], day, meal)
    return Response(status_code=204)


@router.post("/api/menu/shopping-list", status_code=204, responses={**UNAUTHORIZED, **NO_MENU})
def api_menu_to_shopping(user: CurrentUser):
    """Добавить все блюда меню в список покупок."""
    menu_or_404(user)
    menu.send_to_shopping(user["id"])
    return Response(status_code=204)
