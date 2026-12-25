"""Страницы сайта: «Мои покупки» — что купили и за сколько (ТЗ 4.12)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, Request

from app import db, purchases, shopping
from app.account_pages import redirect
from app.price_pages import parse_number, safe_next
from app.recipes import list_products
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

FormText = Annotated[str, Form()]


def show_page(request, user, form=None, error=None, status=200):
    """Страница: форма (новая покупка или изменение) и список покупок."""
    return templates.TemplateResponse(
        request,
        "purchases.html",
        {
            "purchases": purchases.list_purchases(user["id"]),
            "form": form or {"bought_on": date.today().isoformat(), "unit": "кг"},
            "units": purchases.UNITS,
            "all_products": list_products(),
            "today": date.today().isoformat(),
            "error": error,
        },
        status_code=status,
        headers={"Cache-Control": "no-store"},
    )


@router.get("/purchases")
def purchases_page(request: Request, edit: int | None = None):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    form = None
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
    if error:
        return show_page(request, user, entered, error, status=422)

    if purchase_id.isdigit():
        if purchases.update_purchase(user["id"], int(purchase_id), day, product, number, unit, money) is None:
            return redirect("/purchases")  # покупку удалили в другой вкладке
    else:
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
