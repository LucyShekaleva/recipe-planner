"""Ручки API: фактические покупки (ТЗ 4.12). Расчёты — в purchases.py, они общие с сайтом."""

from datetime import date

from fastapi import APIRouter, HTTPException, Response

from app import purchases
from app.api_common import MAX_ID, UNAUTHORIZED, CurrentUser
from app.schemas import ErrorResponse, Purchase, PurchaseIn, PurchaseList

router = APIRouter(tags=["Фактические покупки"])

NO_PURCHASE = {404: {"model": ErrorResponse, "description": "Покупки нет или она чужая"}}


def rounded(item):
    """Суммы — до копеек."""
    return {
        **item,
        "unit_price": round(item["unit_price"], 2),
        "common_price": None if item["common_price"] is None else round(item["common_price"], 2),
    }


def checked(data):
    """Дата покупки (сегодня, если не указана) или 422, если данные не годятся."""
    bought_on = data.bought_on or date.today()
    error = purchases.check(bought_on, data.product, data.amount, data.unit, data.paid)
    if error:
        raise HTTPException(status_code=422, detail=error)
    return bought_on


def purchase_or_404(user, purchase_id):
    item = purchases.get_purchase(user["id"], purchase_id) if abs(purchase_id) <= MAX_ID else None
    if item is None:
        raise HTTPException(status_code=404, detail="Покупка не найдена")
    return item


@router.get("/api/purchases", response_model=PurchaseList, responses=UNAUTHORIZED)
def api_list_purchases(user: CurrentUser):
    """Мои последние 100 покупок, новые сверху."""
    items = [rounded(item) for item in purchases.list_purchases(user["id"])]
    return {"total": len(items), "items": items}


@router.post("/api/purchases", status_code=201, response_model=Purchase, responses=UNAUTHORIZED)
def api_add_purchase(data: PurchaseIn, user: CurrentUser, response: Response):
    """Записать покупку. Если у продукта нет цены Росстата, его своя цена станет ценой из покупки."""
    bought_on = checked(data)
    item = purchases.add_purchase(
        user["id"], bought_on, data.product, data.amount, data.unit, data.paid
    )
    response.headers["Location"] = f"/api/purchases/{item['id']}"
    return rounded(item)


@router.get(
    "/api/purchases/{purchase_id}", response_model=Purchase,
    responses={**UNAUTHORIZED, **NO_PURCHASE},
)
def api_get_purchase(purchase_id: int, user: CurrentUser):
    """Одна покупка."""
    return rounded(purchase_or_404(user, purchase_id))


@router.put(
    "/api/purchases/{purchase_id}", response_model=Purchase,
    responses={**UNAUTHORIZED, **NO_PURCHASE},
)
def api_update_purchase(purchase_id: int, data: PurchaseIn, user: CurrentUser):
    """Изменить покупку целиком: нужны все поля, как в POST."""
    purchase_or_404(user, purchase_id)
    bought_on = checked(data)
    item = purchases.update_purchase(
        user["id"], purchase_id, bought_on, data.product, data.amount, data.unit, data.paid
    )
    return rounded(item)


@router.delete(
    "/api/purchases/{purchase_id}", status_code=204, responses={**UNAUTHORIZED, **NO_PURCHASE}
)
def api_delete_purchase(purchase_id: int, user: CurrentUser):
    """Удалить покупку. Своя цена, посчитанная из неё, остаётся."""
    purchase_or_404(user, purchase_id)
    purchases.delete_purchase(user["id"], purchase_id)
    return Response(status_code=204)
