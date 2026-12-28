"""Ручки API: свои цены пользователя для продуктов без общей цены (ТЗ 4.12)."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app import db, own_prices, own_products
from app.api_common import UNAUTHORIZED, CurrentUser
from app.schemas import ErrorResponse, OwnPrice, OwnPriceIn, OwnPriceList, UnknownPriceList

router = APIRouter(tags=["Свои цены"])

ProductPath = Annotated[str, Path(description="Продукт, например «чечевица»; регистр не важен")]
NO_PRODUCT = {404: {"model": ErrorResponse, "description": "Такого продукта нет ни в рецептах, ни среди своих товаров"}}
HAS_PRICE = {409: {"model": ErrorResponse, "description": "У продукта есть цена Росстата"}}


@router.get("/api/me/prices", response_model=OwnPriceList, responses=UNAUTHORIZED)
def api_list_prices(user: CurrentUser):
    """Мои цены, по разделам, как в магазине."""
    items = own_prices.list_prices(user["id"])
    return {"total": len(items), "items": items}


@router.get("/api/me/prices/unknown", response_model=UnknownPriceList, responses=UNAUTHORIZED)
def api_unknown_prices(user: CurrentUser):
    """Продукты из рецептов и свои товары, у которых нет ни общей цены, ни моей."""
    items = own_prices.without_price(user["id"])
    return {"total": len(items), "items": items}


@router.put(
    "/api/me/prices/{product}",
    response_model=OwnPrice,
    responses={**UNAUTHORIZED, **NO_PRODUCT, **HAS_PRICE},
)
def api_save_price(product: ProductPath, data: OwnPriceIn, user: CurrentUser):
    """Указать свою цену. Уже была — заменяется. Повтор ничего не меняет."""
    product = db.product_key(product)
    error = own_prices.check(user["id"], product, data.price, data.unit, data.piece_weight_g)
    if product not in own_products.known_products(user["id"]):
        raise HTTPException(status_code=404, detail=error)
    if product in own_prices.common_products():
        raise HTTPException(status_code=409, detail=error)
    if error:
        raise HTTPException(status_code=422, detail=error)
    own_prices.save_price(user["id"], product, data.price, data.unit, data.piece_weight_g)
    return own_prices.get_price(user["id"], product)


@router.delete("/api/me/prices/{product}", status_code=204, responses=UNAUTHORIZED)
def api_delete_price(product: ProductPath, user: CurrentUser):
    """Удалить свою цену: продукт снова без цены. Её нет — тоже 204."""
    own_prices.delete_price(user["id"], db.product_key(product))
    return Response(status_code=204)
