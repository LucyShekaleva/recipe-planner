"""Ручки API: свои товары пользователя (ТЗ 4.12)."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Response

from app import db, own_products
from app.api_common import UNAUTHORIZED, CurrentUser
from app.schemas import ErrorResponse, OwnProduct, OwnProductIn, OwnProductList, OwnProductUpdate

router = APIRouter(tags=["Свои товары"])

ProductPath = Annotated[str, Path(description="Свой товар; регистр не важен")]
NO_PRODUCT = {404: {"model": ErrorResponse, "description": "Такого своего товара нет"}}
EXISTS = {409: {"model": ErrorResponse, "description": "Такой продукт уже есть"}}


def not_found():
    return HTTPException(status_code=404, detail="Такого своего товара нет")


def check(product, section):
    error = own_products.check(product, section)
    if error:
        raise HTTPException(status_code=422, detail=error)


@router.get("/api/me/products", response_model=OwnProductList, responses=UNAUTHORIZED)
def api_list_own_products(user: CurrentUser):
    """Мои товары, по разделам, как в магазине."""
    items = own_products.list_own(user["id"])
    return {"total": len(items), "items": items}


@router.post(
    "/api/me/products", status_code=201, response_model=OwnProduct,
    responses={**UNAUTHORIZED, **EXISTS},
)
def api_add_own_product(data: OwnProductIn, user: CurrentUser):
    """Добавить товар, которого ещё нет. Цена появится после покупки: POST /api/purchases."""
    product = db.product_key(data.product)
    check(product, data.section)
    if own_products.exists(user["id"], product) or not own_products.add(
        user["id"], product, data.section, data.kcal_per_100g, data.piece_weight_g
    ):
        raise HTTPException(status_code=409, detail="Такой продукт уже есть")
    return own_products.get(user["id"], product)


@router.put(
    "/api/me/products/{product}", response_model=OwnProduct,
    responses={**UNAUTHORIZED, **NO_PRODUCT},
)
def api_update_own_product(product: ProductPath, data: OwnProductUpdate, user: CurrentUser):
    """Поменять раздел, калории и вес штуки. Не прислали калории или вес — они сотрутся."""
    product = db.product_key(product)
    check(product, data.section)
    if not own_products.update(
        user["id"], product, data.section, data.kcal_per_100g, data.piece_weight_g
    ):
        raise not_found()
    return own_products.get(user["id"], product)


@router.delete(
    "/api/me/products/{product}", status_code=204, responses={**UNAUTHORIZED, **NO_PRODUCT}
)
def api_delete_own_product(product: ProductPath, user: CurrentUser):
    """Удалить свой товар и его цену. Покупки остаются."""
    if not own_products.delete(user["id"], db.product_key(product)):
        raise not_found()
    return Response(status_code=204)
