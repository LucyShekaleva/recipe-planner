"""Страницы сайта: «Мои цены» — свои цены для продуктов без общей цены (ТЗ 4.12)."""

from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Form, Request

from app import db, own_prices
from app.account_pages import redirect
from app.formatting import price_anchor
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

FormText = Annotated[str, Form()]


def safe_next(url):
    """Куда вернуться после сохранения: только на свой сайт, не на чужой адрес."""
    return url if url.startswith("/") and not url.startswith("//") else "/prices"


def back_to(product):
    """Адрес «Моих цен» с прокруткой к продукту."""
    return "/prices#" + quote(price_anchor(product))


def parse_number(text):
    """Число из формы: «120», «120,5». Пусто — None, ошибка — False."""
    text = text.strip().replace(",", ".").replace(" ", "")
    if not text:
        return None
    try:
        value = float(text)
    except ValueError:
        return False
    return value if value == value and abs(value) != float("inf") else False  # не NaN и не ∞


def show_prices(request, user, error=None, entered=None, status=200):
    return templates.TemplateResponse(
        request,
        "prices.html",
        {
            "without_price": own_prices.without_price(user["id"]),
            "own": own_prices.list_prices(user["id"]),
            "units": own_prices.UNITS,
            "error": error,
            "entered": entered or {},
        },
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/prices")
def prices_page(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return show_prices(request, user)


@router.post("/prices")
def save_price(
    request: Request,
    product: FormText = "",
    price: FormText = "",
    unit: FormText = "",
    piece_weight_g: FormText = "",
    next_url: Annotated[str, Form(alias="next")] = "/prices",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    value, weight = parse_number(price), parse_number(piece_weight_g)
    if weight:
        # Указан вес — значит, цена за эту штуку или упаковку: «150 ₽ за упаковку 120 г».
        # Пересчитывать в цену за кг в уме не нужно, это сделает расчёт стоимости.
        unit = "шт"
    if value is None or value is False:
        error = "Цена: число больше 0, например 120 или 89,90"
    elif weight is False:
        error = "Вес штуки: число в граммах, например 400"
    else:
        error = own_prices.check(user["id"], product, value, unit, weight)
    if error:
        entered = {"product": product, "price": price, "unit": unit, "piece_weight_g": piece_weight_g}
        return show_prices(request, user, error, entered, status=422)
    own_prices.save_price(user["id"], product, value, unit, weight)
    target = safe_next(next_url)
    return redirect(back_to(product) if target == "/prices" else target)


@router.post("/prices/delete")
def delete_price(request: Request, product: FormText = ""):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    own_prices.delete_price(user["id"], product)
    # Продукт переезжает в «Цена неизвестна» — туда и возвращаемся, а не наверх страницы
    return redirect(back_to(product))
