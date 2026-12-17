"""Страницы сайта: меню на неделю."""

from typing import Annotated, Literal

from fastapi import APIRouter, Form, Request

from app import menu
from app.account_pages import redirect
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)


@router.get("/menu")
def menu_page(request: Request, no_other: bool = False):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return templates.TemplateResponse(
        request,
        "menu.html",
        {
            "menu": menu.get_menu(user["id"]),
            "no_other": no_other,
            "max_servings": menu.MAX_MENU_SERVINGS,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.post("/menu")
def create_menu(
    request: Request,
    servings: Annotated[int, Form(ge=1, le=menu.MAX_MENU_SERVINGS)],
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    menu.create_menu(user["id"], servings)
    return redirect("/menu")


@router.post("/menu/replace")
def replace_dish(
    request: Request,
    day: Annotated[int, Form(ge=1, le=menu.DAYS)],
    meal: Annotated[Literal[tuple(menu.PLACES)], Form()],
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    if menu.read_menu(user["id"]) is None:  # меню удалили в другой вкладке
        return redirect("/menu")
    replaced = menu.replace_dish(user["id"], day, meal)
    return redirect(f"/menu#day-{day}" if replaced else "/menu?no_other=1")


@router.post("/menu/remove")
def remove_dish(
    request: Request,
    day: Annotated[int, Form(ge=1, le=menu.DAYS)],
    meal: Annotated[Literal[tuple(menu.PLACES)], Form()],
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    menu.remove_dish(user["id"], day, meal)
    return redirect(f"/menu#day-{day}")


@router.post("/menu/shopping")
def send_to_shopping(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    if menu.read_menu(user["id"]) is None:
        return redirect("/menu")
    menu.send_to_shopping(user["id"])
    return redirect("/shopping")
