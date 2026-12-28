"""Страницы сайта: «Мои покупки» — что купили и за сколько (ТЗ 4.12)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request

from app import db, own_products, purchases, sections, shopping
from app.account_pages import redirect
from app.price_pages import parse_number, safe_next
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

FormText = Annotated[str, Form()]


def read_facts(
    kcal_per_100g: FormText = "",
    protein_per_100g: FormText = "",
    fat_per_100g: FormText = "",
    carbs_per_100g: FormText = "",
    piece_weight_g: FormText = "",
):
    """Калории, БЖУ и вес штуки из формы — текстом, как ввели."""
    return {
        "kcal_per_100g": kcal_per_100g, "protein_per_100g": protein_per_100g,
        "fat_per_100g": fat_per_100g, "carbs_per_100g": carbs_per_100g,
        "piece_weight_g": piece_weight_g,
    }


FactsForm = Annotated[dict, Depends(read_facts)]


def parse_facts(texts):
    """Текст -> числа: (числа, ошибка). Пусто — None, это не ошибка."""
    facts = {column: parse_number(text) for column, text in texts.items()}
    for column, title, _ in own_products.FACTS:
        if facts[column] is False:
            return facts, f"{title}: число, например 12 или 3,5"
    return facts, None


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
            "price": f"{item['unit_price']:.2f}".rstrip("0").rstrip(".").replace(".", ","),
            "amount": f"{item['amount']:g}".replace(".", ","),
            "paid": f"{item['paid']:g}".replace(".", ","),
        }
    return show_page(request, user, form)


@router.post("/purchases")
def save_purchase(
    request: Request,
    facts_form: FactsForm,
    purchase_id: FormText = "",
    bought_on: FormText = "",
    product: FormText = "",
    amount: FormText = "",
    unit: FormText = "",
    price: FormText = "",  # за кг, л или шт
    paid: FormText = "",  # всего; пусто — посчитаем из цены и количества
    new_product: FormText = "",  # форма «Новый товар»: заодно запомнить товар
    section: FormText = "",
    mark_bought: FormText = "",  # из списка покупок: заодно отметить «куплено»
    next_url: Annotated[str, Form(alias="next")] = "/purchases",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    entered = {
        "id": purchase_id, "bought_on": bought_on, "product": product,
        "amount": amount, "unit": unit, "price": price, "paid": paid,
        "new_product": bool(new_product), "section": section,
        **facts_form,
    }
    try:
        day = date.fromisoformat(bought_on) if bought_on else date.today()
    except ValueError:
        day = None
    number, money, unit_price = parse_number(amount), parse_number(paid), parse_number(price)
    if money is None and unit_price and number and unit in purchases.UNITS:
        money = purchases.total_paid(number, unit, unit_price)
    if day is None:
        error = "Дата: выберите день покупки"
    elif number in (None, False):
        error = "Количество: число больше 0, например 2 или 0,5"
    elif money in (None, False):
        error = "Укажите цену за кг, л или штуку либо сколько заплатили всего, например 89,90"
    else:
        error = purchases.check(day, product, number, unit, money)
    if new_product and not error:
        facts, error = parse_facts(facts_form)
        error = error or own_products.check(product, section, facts)
        if not error and own_products.exists(user["id"], product):
            error = f"«{product}» уже есть в списке продуктов. Запишите его обычной покупкой"
    if error:
        return show_page(request, user, entered, error, status=422)

    if purchase_id.isdigit():
        if purchases.update_purchase(user["id"], int(purchase_id), day, product, number, unit, money) is None:
            return redirect("/purchases")  # покупку удалили в другой вкладке
    else:
        if new_product:  # сначала товар: тогда цена из покупки сохранится
            own_products.add(user["id"], product, section, facts)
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
    facts_form: FactsForm,
    product: FormText = "",
    section: FormText = "",
):
    """Поменять раздел, калории, БЖУ и вес штуки своего товара."""
    user = site_user(request)
    if user is None:
        return redirect("/login")
    product = db.product_key(product)
    facts, error = parse_facts(facts_form)
    error = error or own_products.check(product, section, facts)
    if error:
        return show_page(request, user, error=f"{product}: {error}", status=422)
    own_products.update(user["id"], product, section, facts)
    return redirect("/purchases#my-products")


@router.post("/my-products/delete")
def delete_own_product(request: Request, product: FormText = ""):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    own_products.delete(user["id"], db.product_key(product))
    return redirect("/purchases#my-products")
