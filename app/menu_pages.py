"""Страницы сайта: меню по неделям и история меню."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Form, Request

from app import menu
from app.account_pages import redirect
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

WeekForm = Annotated[date | None, Form()]


def parse_week(text):
    """Неделя из адреса: понедельник в виде 2026-12-21. Нет или ошибка — None."""
    try:
        week = date.fromisoformat(text) if text else None
    except ValueError:
        return None
    return week if week and week.weekday() == 0 else None


def menu_url(week, anchor=""):
    """Адрес страницы меню. Текущая неделя — просто /menu."""
    query = "" if week == menu.current_week() else f"?week={week.isoformat()}"
    return f"/menu{query}{anchor}"


@router.get("/menu")
def menu_page(request: Request, week: str | None = None, no_other: bool = False):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = parse_week(week)
    if week is not None and chosen is None:
        return redirect("/menu")
    chosen = chosen or menu.current_week()
    this_week, next_week = menu.editable_weeks()
    return templates.TemplateResponse(
        request,
        "menu.html",
        {
            "week": chosen,
            "editable": menu.is_editable(chosen),
            "this_week": this_week,
            "next_week": next_week,
            "menu": menu.get_menu(user["id"], chosen),
            "no_other": no_other,
            "max_servings": menu.MAX_MENU_SERVINGS,
        },
        headers={"Cache-Control": "no-store"},
    )


@router.get("/menu/history")
def history_page(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return templates.TemplateResponse(
        request,
        "menu_history.html",
        {"menus": menu.list_menus(user["id"])},
        headers={"Cache-Control": "no-store"},
    )


def editable_week(week):
    """Неделя из формы, если её меню можно менять, иначе None."""
    week = week or menu.current_week()
    return week if menu.is_editable(week) else None


@router.post("/menu")
def create_menu(
    request: Request,
    servings: Annotated[int, Form(ge=1, le=menu.MAX_MENU_SERVINGS)],
    week: WeekForm = None,
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = editable_week(week)
    if chosen is None:  # неделя прошла, пока страница была открыта
        return redirect(menu_url(week))
    menu.create_menu(user["id"], servings, chosen)
    return redirect(menu_url(chosen))


@router.post("/menu/replace")
def replace_dish(
    request: Request,
    day: Annotated[int, Form(ge=1, le=menu.DAYS)],
    meal: Annotated[Literal[tuple(menu.PLACES)], Form()],
    week: WeekForm = None,
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = editable_week(week)
    # меню удалили в другой вкладке или неделя уже прошла
    if chosen is None or menu.read_menu(user["id"], chosen) is None:
        return redirect(menu_url(week or menu.current_week()))
    if menu.is_cooked(user["id"], chosen, day, meal):  # кнопки нет, но форму могли отправить из старой вкладки
        return redirect(menu_url(chosen, f"#day-{day}"))
    replaced = menu.replace_dish(user["id"], chosen, day, meal)
    if not replaced:
        url = menu_url(chosen)
        return redirect(url + ("&" if "?" in url else "?") + "no_other=1")
    return redirect(menu_url(chosen, f"#day-{day}"))


@router.post("/menu/remove")
def remove_dish(
    request: Request,
    day: Annotated[int, Form(ge=1, le=menu.DAYS)],
    meal: Annotated[Literal[tuple(menu.PLACES)], Form()],
    week: WeekForm = None,
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = editable_week(week)
    if chosen is None:
        return redirect(menu_url(week))
    if not menu.is_cooked(user["id"], chosen, day, meal):
        menu.remove_dish(user["id"], chosen, day, meal)
    return redirect(menu_url(chosen, f"#day-{day}"))


@router.post("/menu/cooked")
def cook_dish(
    request: Request,
    day: Annotated[int, Form(ge=1, le=menu.DAYS)],
    meal: Annotated[Literal[tuple(menu.PLACES)], Form()],
    week: WeekForm = None,
    undo: Annotated[bool, Form()] = False,
):
    """«Готово» и «Отменить» в строке меню. Возвращаемся к тому же дню, а не наверх."""
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = week or menu.current_week()
    if chosen.weekday() != 0:
        return redirect("/menu")
    if undo:
        menu.uncook_dish(user["id"], chosen, day, meal)
    else:
        menu.cook_dish(user["id"], chosen, day, meal)  # не вышло — строка просто останется как была
    return redirect(menu_url(chosen, f"#day-{day}"))


@router.post("/menu/shopping")
def send_to_shopping(request: Request, week: WeekForm = None):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    chosen = editable_week(week)
    if chosen is None or menu.read_menu(user["id"], chosen) is None:
        return redirect(menu_url(week or menu.current_week()))
    menu.send_to_shopping(user["id"], chosen)
    return redirect("/shopping")
