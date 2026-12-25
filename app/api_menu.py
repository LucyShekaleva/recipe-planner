"""Ручки API: меню по неделям. Подбор блюд — в menu.py, он общий с сайтом."""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Response

from app import menu
from app.api_common import UNAUTHORIZED, CurrentUser
from app.schemas import ErrorResponse, Menu, MenuIn, MenuList

router = APIRouter(tags=["Меню"])

NO_MENU = {404: {"model": ErrorResponse, "description": "Меню на эту неделю не составлено"}}
PAST_WEEK = {409: {"model": ErrorResponse, "description": "Прошлая неделя: план не меняется"}}
BAD_WEEK = {422: {"model": ErrorResponse, "description": "week — не понедельник"}}

WeekQuery = Annotated[date | None, Query(
    description="Понедельник недели, например 2026-12-21; не указан — текущая неделя",
)]


def week_or_422(week):
    """Неделя из запроса: не указана — текущая, указана — должна быть понедельником."""
    if week is None:
        return menu.current_week()
    if week.weekday() != 0:
        raise HTTPException(
            status_code=422, detail="week — понедельник недели, например 2026-12-21"
        )
    return week


def editable_or_409(week):
    if not menu.is_editable(week):
        raise HTTPException(status_code=409, detail="План прошлой недели не меняется")


def rounded(result):
    """Меню для ответа: суммы — до копеек."""
    for day in result["days"]:
        day["cost"] = round(day["cost"], 2)
        for dish in day["dishes"]:
            if dish["recipe"]:
                dish["recipe"]["cost"] = round(dish["recipe"]["cost"], 2)
    return {**result, "total_cost": round(result["total_cost"], 2)}


def cooked_or_409(user, week, day, meal):
    """Приготовленное блюдо не меняем и не убираем: сначала «Отменить»."""
    if menu.is_cooked(user["id"], week, day, meal):
        raise HTTPException(
            status_code=409, detail="Блюдо уже приготовлено: сначала отмените «Готово»"
        )


def menu_or_404(user, week):
    result = menu.get_menu(user["id"], week)
    if result is None:
        raise HTTPException(status_code=404, detail="Меню на эту неделю не составлено")
    return rounded(result)


@router.get("/api/menus", response_model=MenuList, responses=UNAUTHORIZED)
def api_list_menus(user: CurrentUser):
    """История меню: все недели, сначала новые. Прошлые недели — план, он не меняется."""
    items = [
        {**item, "total_cost": round(item["total_cost"], 2)}
        for item in menu.list_menus(user["id"])
    ]
    return {"total": len(items), "items": items}


@router.get("/api/menu", response_model=Menu, responses={**UNAUTHORIZED, **NO_MENU, **BAD_WEEK})
def api_get_menu(user: CurrentUser, week: WeekQuery = None):
    """Меню на неделю: по умолчанию на текущую."""
    return menu_or_404(user, week_or_422(week))


@router.post(
    "/api/menu",
    status_code=201,
    response_model=Menu,
    responses={**UNAUTHORIZED, 422: {
        "model": ErrorResponse,
        "description": "week — не понедельник текущей или следующей недели",
    }},
)
def api_create_menu(data: MenuIn, user: CurrentUser):
    """Составить меню на текущую или следующую неделю. Прежнее меню этой недели заменяется.

    Блюда каждый раз могут быть разными.
    """
    week = data.week or menu.current_week()
    if not menu.is_editable(week):
        raise HTTPException(
            status_code=422,
            detail="Меню можно составить только на текущую или следующую неделю:"
            " week — понедельник одной из них",
        )
    menu.create_menu(user["id"], data.servings, week)
    return menu_or_404(user, week)


@router.delete(
    "/api/menu", status_code=204, responses={**UNAUTHORIZED, **PAST_WEEK, **BAD_WEEK}
)
def api_delete_menu(user: CurrentUser, week: WeekQuery = None):
    """Удалить меню текущей или следующей недели. Его нет — тоже 204."""
    week = week_or_422(week)
    editable_or_409(week)
    menu.delete_menu(user["id"], week)
    return Response(status_code=204)


@router.post(
    "/api/menu/{day}/{meal}/replace",
    response_model=Menu,
    responses={
        **UNAUTHORIZED, **NO_MENU, **BAD_WEEK,
        409: {"model": ErrorResponse, "description": "Заменить не на что или неделя прошла"},
    },
)
def api_replace_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
    week: WeekQuery = None,
):
    """Заменить одно блюдо другим, а на пустое место — подобрать. В ответе — всё меню."""
    week = week_or_422(week)
    menu_or_404(user, week)
    editable_or_409(week)
    cooked_or_409(user, week, day, meal)
    if not menu.replace_dish(user["id"], week, day, meal):
        raise HTTPException(status_code=409, detail="Других подходящих рецептов нет")
    return menu_or_404(user, week)


@router.delete(
    "/api/menu/{day}/{meal}",
    status_code=204,
    responses={**UNAUTHORIZED, **NO_MENU, **PAST_WEEK, **BAD_WEEK},
)
def api_remove_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
    week: WeekQuery = None,
):
    """Убрать блюдо или перекус из меню. Его там нет — тоже 204."""
    week = week_or_422(week)
    menu_or_404(user, week)
    editable_or_409(week)
    cooked_or_409(user, week, day, meal)
    menu.remove_dish(user["id"], week, day, meal)
    return Response(status_code=204)


@router.post(
    "/api/menu/shopping-list",
    status_code=204,
    responses={**UNAUTHORIZED, **NO_MENU, **PAST_WEEK, **BAD_WEEK},
)
def api_menu_to_shopping(user: CurrentUser, week: WeekQuery = None):
    """Добавить все блюда меню в список покупок."""
    week = week_or_422(week)
    menu_or_404(user, week)
    editable_or_409(week)
    menu.send_to_shopping(user["id"], week)
    return Response(status_code=204)


COOK_ERRORS = {
    "нет блюда": (404, "Блюда на этом месте нет"),
    "уже готово": (409, "Блюдо уже отмечено «Готово»"),
    "день не наступил": (409, "Этот день ещё не наступил"),
}


@router.post(
    "/api/menu/{day}/{meal}/cooked",
    response_model=Menu,
    responses={
        **UNAUTHORIZED, **BAD_WEEK,
        404: {"model": ErrorResponse, "description": "Меню не составлено или блюда на этом месте нет"},
        409: {"model": ErrorResponse, "description": "Уже отмечено или день ещё не наступил"},
    },
)
def api_cook_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
    week: WeekQuery = None,
):
    """«Готово»: блюдо меню записывается в траты (GET /api/spending).

    На столько человек, на сколько меню, по стоимости из меню; дата — день меню.
    Можно и для прошлых недель, но не для дней, которые ещё не наступили.
    """
    week = week_or_422(week)
    menu_or_404(user, week)
    error = menu.cook_dish(user["id"], week, day, meal)
    if error:
        status, detail = COOK_ERRORS[error]
        raise HTTPException(status_code=status, detail=detail)
    return menu_or_404(user, week)


@router.delete(
    "/api/menu/{day}/{meal}/cooked",
    response_model=Menu,
    responses={
        **UNAUTHORIZED, **BAD_WEEK,
        404: {"model": ErrorResponse, "description": "Меню не составлено или блюдо не отмечено «Готово»"},
    },
)
def api_uncook_dish(
    day: Annotated[int, Path(ge=1, le=menu.DAYS)],
    meal: Literal[tuple(menu.PLACES)],
    user: CurrentUser,
    week: WeekQuery = None,
):
    """Отменить «Готово»: запись удаляется из трат."""
    week = week_or_422(week)
    menu_or_404(user, week)
    if not menu.uncook_dish(user["id"], week, day, meal):
        raise HTTPException(status_code=404, detail="Блюдо не отмечено «Готово»")
    return menu_or_404(user, week)
