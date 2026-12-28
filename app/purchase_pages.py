"""Страницы сайта: «Мои покупки» — что купили и за сколько (ТЗ 4.12)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, Request

from app import db, own_products, purchases, sections, shopping
from app.account_pages import redirect
from app.price_pages import parse_number, safe_next
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

FormText = Annotated[str, Form()]


def read_nutrition(kcal, piece_weight_g):
    """Калории и вес штуки из формы: (ккал, вес, ошибка). Пусто — None, это не ошибка."""
    numbers = parse_number(kcal), parse_number(piece_weight_g)
    if numbers[0] is False:
        return None, None, "Калории на 100 г: число, например 120"
    if numbers[1] is False:
        return None, None, "Вес штуки: число в граммах, например 400"
    return *numbers, None


def show_page(request, user, form=None, error=None, status=200):
    """Страница: форма (покупка, новый товар или изменение), список покупок и свои товары."""
    return templates.TemplateResponse(
        request,
        "purchases.html",
        {
            "purchases": purchases.list_purchases(user["id"]),
            "form": form or {"bought_on": date.today().isoformat(), "unit": "кг"},
            "units": purchases.UNITS,
            "all_products": sorted(own_products.known_products(user["id"])),
            "own_products": own_products.list_own(user["id"]),
            "sections": sections.section_names(),
            "today": date.today().isoformat(),
            "error": error,
        },
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/purchases")
def purchases_page(request: Request, edit: int | None = None, new: bool = False):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    form = None
    if new:
        form = {"new_product": True, "bought_on": date.today().isoformat(), "unit": "шт"}
    if edit is not None:
        item = purchases.get_purchase(user["id"], edit)
        if item is None:
            return redirect("/purchases")
        form = {
            **item,
            "bought_on": item["bought_on"].isoformat(),
            "amount": f"{item['amount']:g}".replace(".", ","),
            "paid": f"{item['paid']:g}".replace(".", ","),
        }
    return show_page(request, user, form)


@router.post("/purchases")
def save_purchase(
    request: Request,
    purchase_id: FormText = "",
    bought_on: FormText = "",
    product: FormText = "",
    amount: FormText = "",
    unit: FormText = "",
    paid: FormText = "",
    new_product: FormText = "",  # форма «Новый товар»: заодно запомнить товар
    section: FormText = "",
    kcal: FormText = "",
    piece_weight_g: FormText = "",
    mark_bought: FormText = "",  # из списка покупок: заодно отметить «куплено»
    next_url: Annotated[str, Form(alias="next")] = "/purchases",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    entered = {
        "id": purchase_id, "bought_on": bought_on, "product": product,
        "amount": amount, "unit": unit, "paid": paid,
        "new_product": bool(new_product), "section": section,
        "kcal": kcal, "piece_weight_g": piece_weight_g,
    }
    try:
        day = date.fromisoformat(bought_on) if bought_on else date.today()
    except ValueError:
        day = None
    number, money = parse_number(amount), parse_number(paid)
    if day is None:
        error = "Дата: выберите день покупки"
    elif number in (None, False):
        error = "Количество: число больше 0, например 2 или 0,5"
    elif money in (None, False):
        error = "Сумма: сколько заплатили, например 130 или 89,90"
    else:
        error = purchases.check(day, product, number, unit, money)
    if new_product and not error:
        calories, weight, error = read_nutrition(kcal, piece_weight_g)
        error = error or own_products.check(product, section, calories, weight)
        if not error and own_products.exists(user["id"], product):
            error = f"«{product}» уже есть в списке продуктов. Запишите его обычной покупкой"
    if error:
        return show_page(request, user, entered, error, status=422)

    if purchase_id.isdigit():
        if purchases.update_purchase(user["id"], int(purchase_id), day, product, number, unit, money) is None:
            return redirect("/purchases")  # покупку удалили в другой вкладке
    else:
        if new_product:  # сначала товар: тогда цена из покупки сохранится
            own_products.add(user["id"], product, section, calories, weight)
        purchases.add_purchase(user["id"], day, product, number, unit, money)
    if mark_bought:
        shopping.mark_bought(user["id"], product)
    # Возвращаемся только на свой сайт, не на чужой адрес
    return redirect(next_url if safe_next(next_url) == next_url else "/purchases")


@router.post("/purchases/{purchase_id}/delete")
def delete_purchase(request: Request, purchase_id: int):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    purchases.delete_purchase(user["id"], purchase_id)
    return redirect("/purchases")


@router.post("/my-products")
def save_own_product(
    request: Request,
    product: FormText = "",
    section: FormText = "",
    kcal: FormText = "",
    piece_weight_g: FormText = "",
):
    """Поменять раздел, калории и вес штуки своего товара."""
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    calories, weight, error = read_nutrition(kcal, piece_weight_g)
    error = error or own_products.check(product, section, calories, weight)
    if error:
        return show_page(request, user, error=f"{product}: {error}", status=422)
    own_products.update(user["id"], product, section, calories, weight)
    return redirect("/purchases#my-products")


@router.post("/my-products/delete")
def delete_own_product(request: Request, product: FormText = ""):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    own_products.delete(user["id"], db.product_key(product))
    return redirect("/purchases#my-products")
