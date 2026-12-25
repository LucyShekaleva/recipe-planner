"""Страницы сайта: «Цены продуктов» и страница продукта с графиком цены (ТЗ 4.14).

Обе открываются и без входа: цены Росстата общие. Вошедший видит ещё свои покупки и свою цену.
"""

from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request

from app import price_history
from app.account_pages import redirect
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)


@router.get("/products")
def products_page(request: Request, sort: str = "name"):
    if sort not in price_history.SORTS:
        sort = "name"
    items = price_history.product_list(sort)
    history = price_history.load_history()
    for item in items:
        item["sparkline"] = price_history.sparkline(history.get(item["product"], []))
    return templates.TemplateResponse(
        request, "products.html", {"items": items, "sort": sort},
    )


@router.get("/products/{product}")
def product_page(request: Request, product: str, period: str = "год"):
    if period not in price_history.RANGES:
        period = "год"
    user = site_user(request)
    page = price_history.product_prices(product, period, user and user["id"])
    if page is None:
        raise HTTPException(status_code=404, detail="Продукт не найден")
    if page["product"] != product:  # «Картофель » -> «картофель»: один адрес на продукт
        return redirect(f"/products/{quote(page['product'])}?period={quote(period)}")
    return templates.TemplateResponse(
        request,
        "product.html",
        {
            "page": page,
            "chart": price_history.chart(page),
            "table": price_history.monthly_table(page),
        },
        headers={"Cache-Control": "no-store"} if user else None,
    )
