"""Ручки API: история цен продукта (ТЗ 4.14). Расчёты — в price_history.py, они общие с сайтом."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query

from app import price_history
from app.api_common import OptionalUser
from app.schemas import ErrorResponse, ProductPrices

router = APIRouter(tags=["Продукты"])


@router.get(
    "/api/products/{product}/prices",
    response_model=ProductPrices,
    responses={404: {"model": ErrorResponse, "description": "Такого продукта нет в рецептах"}},
)
def api_product_prices(
    product: str,
    user: OptionalUser,
    period: Annotated[
        Literal["год", "всё"], Query(description="год — последние 365 дней; всё — вся история с 2022 года")
    ] = "год",
):
    """Цена Росстата по неделям, изменение за месяц и за год.

    С токеном — ещё мои покупки этого продукта (my_purchases) и своя цена (own_price).
    У продукта без цены Росстата prices пустой: истории нет.
    """
    result = price_history.product_prices(product, period, user and user["id"])
    if result is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    return result
