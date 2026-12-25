"""Страницы сайта: регистрация, вход, выход и профиль.

Вход на сайте работает на тех же токенах, что и в API. Только токен хранит
браузер в cookie и сам присылает его с каждым запросом.
После удачной отправки формы отвечаем перенаправлением (303): тогда обновление
страницы не отправит форму второй раз.
"""

from typing import Annotated

from fastapi import APIRouter, Form, Request
from fastapi.responses import RedirectResponse
from pydantic import ValidationError

from app import auth, profiles
from app.recipes import list_products, own_recipes_by_meal
from app.schemas import RegisterRequest, UserUpdate
from app.templating import SESSION_COOKIE, site_user, templates

router = APIRouter(include_in_schema=False)

SESSION_SECONDS = 30 * 24 * 60 * 60  # браузер помнит вход 30 дней

USERNAME_RULE = "Логин: от 3 до 30 символов, только латинские буквы, цифры и _"
PASSWORD_RULE = "Пароль: от 8 до 128 символов"
USERNAME_TAKEN = "Этот логин уже занят"
PASSWORDS_DIFFER = "Пароли не совпадают"

# Что показать после сохранения: /profile?saved=settings
SAVED_MESSAGES = {
    "settings": "Настройки сохранены",
    "username": "Логин изменён",
    "recipe_deleted": "Рецепт удалён",
    "password": "Пароль изменён. На других устройствах нужно войти заново",
}

FormText = Annotated[str, Form()]


def redirect(url):
    return RedirectResponse(url, status_code=303)


def start_session(user_id):
    """Выдаёт токен, кладёт его в cookie и открывает профиль."""
    response = redirect("/profile")
    response.set_cookie(
        SESSION_COOKIE,
        auth.create_token(user_id),
        max_age=SESSION_SECONDS,
        httponly=True,   # скрипты на странице не могут прочитать токен
        samesite="lax",  # чужой сайт не может отправить форму от имени пользователя
    )
    return response


# ---------- Регистрация, вход, выход ----------


@router.get("/register")
def register_page(request: Request):
    if site_user(request):
        return redirect("/profile")
    return templates.TemplateResponse(request, "register.html", {"errors": [], "username": ""})


@router.post("/register")
def register(
    request: Request,
    username: FormText = "",
    password: FormText = "",
    password_repeat: FormText = "",
):
    username = username.strip()
    errors, status, user = [], 422, None
    try:
        RegisterRequest(username=username, password=password)
    except ValidationError as error:
        wrong_fields = {item["loc"][0] for item in error.errors()}
        if "username" in wrong_fields:
            errors.append(USERNAME_RULE)
        if "password" in wrong_fields:
            errors.append(PASSWORD_RULE)
    if password != password_repeat:
        errors.append(PASSWORDS_DIFFER)

    if not errors:
        user = auth.register(username, password)
        if user is None:
            errors, status = [USERNAME_TAKEN], 409
    if errors:
        return templates.TemplateResponse(
            request, "register.html", {"errors": errors, "username": username}, status_code=status
        )
    return start_session(user["id"])


@router.get("/login")
def login_page(request: Request):
    if site_user(request):
        return redirect("/profile")
    return templates.TemplateResponse(request, "login.html", {"errors": [], "username": ""})


@router.post("/login")
def login(request: Request, username: FormText = "", password: FormText = ""):
    username = username.strip()
    user = auth.authenticate(username, password)
    if user is None:
        return templates.TemplateResponse(
            request,
            "login.html",
            {"errors": ["Неверный логин или пароль"], "username": username},
            status_code=401,
        )
    return start_session(user["id"])


@router.post("/logout")
def logout(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        auth.revoke_token(token)
    response = redirect("/")
    response.delete_cookie(SESSION_COOKIE)
    return response


# ---------- Профиль ----------


def show_profile(request, user, errors=None, entered=None, saved=None, status=200):
    """Страница профиля.

    errors — ошибки по формам: {"password": [...]}; entered — что пользователь ввёл
    в настройках, чтобы при ошибке не набирать всё заново.
    """
    profile = profiles.get_profile(user["id"])
    return templates.TemplateResponse(
        request,
        "profile.html",
        {
            "user": user,
            "profile": {**profile, **(entered or {})},
            "budget": profiles.budget_by_period(
                profile["budget_amount"], profile["budget_period"]
            ),
            "diets": profiles.PROFILE_DIETS,
            "own_recipes": own_recipes_by_meal(user["id"]),
            "all_allergies": profiles.ALLERGIES,
            # Сохранённый продукт показываем, даже если рецепта с ним больше нет
            "all_products": sorted({*list_products(), *profile["products"]}),
            "periods": list(profiles.BUDGET_PERIODS),
            "max_budget": profiles.MAX_BUDGET,
            "min_calories": profiles.MIN_CALORIES,
            "max_calories": profiles.MAX_CALORIES,
            "goals": profiles.GOALS,
            "errors": errors or {},
            "saved": SAVED_MESSAGES.get(saved),
        },
        status_code=status,
        headers={"Cache-Control": "no-store"},  # после выхода «Назад» не покажет профиль
    )


@router.get("/profile")
def profile_page(request: Request, saved: str | None = None):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return show_profile(request, user, saved=saved)


def parse_calories(text):
    """Поле калорий: (число или None, всё ли в порядке). Пустое поле — граница не задана."""
    text = text.strip()
    if not text:
        return None, True
    if text.isascii() and text.isdigit() and len(text) <= 4:
        value = int(text)
        if profiles.MIN_CALORIES <= value <= profiles.MAX_CALORIES:
            return value, True
    return None, False


@router.post("/profile/settings")
def save_settings(
    request: Request,
    diet: FormText = profiles.BASIC_DIET,
    allergies: Annotated[list[str] | None, Form()] = None,
    products: Annotated[list[str] | None, Form()] = None,
    budget_amount: FormText = "",
    budget_period: FormText = "неделя",
    goal: FormText = "",
    calories_min: FormText = "",
    calories_max: FormText = "",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")

    chosen = set(allergies or [])
    chosen_products = sorted(set(products or []))
    budget_text = budget_amount.strip()
    errors, amount = [], None
    if diet not in profiles.PROFILE_DIETS:
        errors.append("Выберите тип питания из списка")
    if not chosen <= set(profiles.ALLERGIES):
        errors.append("Выберите аллергии из списка")
    if profiles.unknown_products(user["id"], chosen_products):
        errors.append("Выберите продукты из списка")
    if budget_period not in profiles.BUDGET_PERIODS:
        errors.append("Выберите период: день, неделя или месяц")
    if budget_text:  # пустое поле — бюджет не задан
        # isascii: isdigit считает цифрами и символы вроде «²»
        if budget_text.isascii() and budget_text.isdigit() and len(budget_text) <= 7:
            amount = int(budget_text)
        if amount is None or not 1 <= amount <= profiles.MAX_BUDGET:
            errors.append("Бюджет: целое число рублей от 1 до 1 000 000")
    if goal and goal not in profiles.GOALS:
        errors.append("Выберите цель из списка")
    low, low_ok = parse_calories(calories_min)
    high, high_ok = parse_calories(calories_max)
    if not (low_ok and high_ok):
        errors.append(
            f"Калории: целое число от {profiles.MIN_CALORIES} до {profiles.MAX_CALORIES}"
        )
    elif profiles.calories_error(low, high):
        errors.append(profiles.calories_error(low, high))

    if errors:
        entered = {
            "diet": diet, "allergies": chosen, "products": chosen_products,
            "budget_amount": budget_amount, "budget_period": budget_period,
            "goal": goal, "calories_min": calories_min, "calories_max": calories_max,
        }
        return show_profile(request, user, {"settings": errors}, entered, status=422)

    # Порядок — как в списке, а не как прислал браузер
    ordered = [item for item in profiles.ALLERGIES if item in chosen]
    profiles.save_profile(
        user["id"], diet, ordered, chosen_products, amount, budget_period,
        goal or None, low, high,
    )
    return redirect("/profile?saved=settings")


@router.post("/profile/username")
def change_username(request: Request, username: FormText = ""):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    username = username.strip()
    try:
        UserUpdate(username=username)
    except ValidationError:
        return show_profile(request, user, {"username": [USERNAME_RULE]}, status=422)
    if not auth.update_user(user["id"], username=username):
        return show_profile(request, user, {"username": [USERNAME_TAKEN]}, status=409)
    return redirect("/profile?saved=username")


@router.post("/profile/password")
def change_password(
    request: Request,
    current_password: FormText = "",
    new_password: FormText = "",
    new_password_repeat: FormText = "",
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    if not auth.check_password(user["id"], current_password):
        return show_profile(
            request, user, {"password": ["Неверный текущий пароль"]}, status=403
        )
    errors = []
    try:
        UserUpdate(new_password=new_password, current_password=current_password)
    except ValidationError:
        errors.append(PASSWORD_RULE)
    if new_password != new_password_repeat:
        errors.append(PASSWORDS_DIFFER)
    if errors:
        return show_profile(request, user, {"password": errors}, status=422)

    auth.update_user(
        user["id"], new_password=new_password, keep_token=request.cookies[SESSION_COOKIE]
    )
    return redirect("/profile?saved=password")
