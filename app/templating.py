"""Шаблоны HTML-страниц и то, что доступно в каждом из них."""

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

from app import auth, nutrition
from app import sections
from app.formatting import (
    format_amount,
    format_rubles,
    format_week,
    format_price,
    percent_text,
    format_weekday,
    price_anchor,
    servings_phrase,
)

STATIC_DIR = Path(__file__).parent / "static"  # стили и картинки сайта

SESSION_COOKIE = "session"  # в ней браузер хранит токен вошедшего пользователя


def site_user(request: Request):
    """Кто вошёл на сайт: пользователь по токену из cookie или None."""
    token = request.cookies.get(SESSION_COOKIE)
    return None if token is None else auth.get_user_by_token(token)


def by_section(items, attribute=None):
    """Для шаблонов: {% for group in products | by_section("product") %}."""
    return sections.group(items, (lambda item: item[attribute]) if attribute else (lambda item: item))


def common_context(request: Request):
    """Переменные, которые есть в каждом шаблоне. По site_user строится меню вверху."""
    return {"site_user": site_user(request)}


templates = Jinja2Templates(
    directory=Path(__file__).parent / "templates",
    context_processors=[common_context],
)


def static_version():
    """Время изменения стилей — в адрес файла: поправили CSS — браузер не возьмёт старый из кеша."""
    return int((STATIC_DIR / "style.css").stat().st_mtime)


templates.env.globals["static_version"] = static_version
templates.env.filters["amount"] = format_amount
templates.env.filters["rubles"] = format_rubles
templates.env.filters["servings_phrase"] = servings_phrase
templates.env.filters["weekday"] = format_weekday
templates.env.filters["by_section"] = by_section
templates.env.filters["price_anchor"] = price_anchor
templates.env.filters["calories"] = nutrition.calories_text
templates.env.filters["macros"] = nutrition.macros_text
templates.env.filters["week"] = format_week
templates.env.filters["percent"] = percent_text
templates.env.filters["price"] = format_price
