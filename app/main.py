import mimetypes
from collections import Counter
from dataclasses import replace
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile
from fastapi.exception_handlers import http_exception_handler
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import (
    account_pages,
    analytics_pages,
    api_analytics,
    api_menu,
    api_planning,
    api_prices,
    api_products,
    api_purchases,
    auth,
    favorites,
    price_history,
    price_history_pages,
    api_price_history,
    filters,
    menu_pages,
    photos,
    price_pages,
    prices,
    profiles,
    purchase_pages,
    own_prices,
    recipe_form_pages,
    sections,
    shopping,
    shopping_pages,
    spending,
    spending_pages,
)
from app.api_common import (
    NOT_FOUND,
    UNAUTHORIZED,
    CurrentUser,
    OptionalUser,
    find_recipe_or_404,
)
from app.recipes import (
    EQUIPMENT,
    MEALS,
    MAX_SERVINGS,
    MIN_SERVINGS,
    get_recipe,
    list_products,
    load_recipes,
    scale_ingredients,
    suits_meal,
)
from app import recipes as recipes_store
from app.account_pages import redirect
from app.schemas import (
    ErrorResponse,
    LoginRequest,
    PhotoInfo,
    ProductList,
    ProductSectionList,
    RecipeDetail,
    RecipeIn,
    RecipeList,
    RegisterRequest,
    Token,
    User,
    UserUpdate,
)
from app.templating import STATIC_DIR, site_user, templates

DEFAULT_SERVINGS = 2  # ТЗ 5.6

ServingsQuery = Annotated[
    int,
    Query(ge=MIN_SERVINGS, le=MAX_SERVINGS, description="Число порций, от 1 до 20"),
]

app = FastAPI(
    title="Вкусно и экономно — API",
    description="Учебное API рецептов. HTML-страницы сайта здесь не показаны.",
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    """Добавляет защитные заголовки к каждому ответу сервера.

    nosniff — браузер не будет «угадывать» тип файла по содержимому и поверит
    Content-Type: картинка останется картинкой, даже если внутри похоже на HTML.
    """
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


# Типы файлов Windows берёт из реестра, и там бывает ошибка. С nosniff браузер
# не применит стили с неверным типом, поэтому указываем его сами.
mimetypes.add_type("text/css", ".css")
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(StarletteHTTPException)
async def not_found_page(request: Request, error: StarletteHTTPException):
    """Человеку в браузере на 404 — страница с бабушкой. API отвечает JSON, как и раньше."""
    wants_page = "text/html" in request.headers.get("accept", "")
    if error.status_code == 404 and wants_page and not request.url.path.startswith("/api/"):
        return templates.TemplateResponse(request, "not_found.html", status_code=404)
    return await http_exception_handler(request, error)


app.include_router(account_pages.router)  # регистрация, вход и профиль на сайте
app.include_router(recipe_form_pages.router)  # свой рецепт: добавить, изменить, удалить
app.include_router(menu_pages.router)  # меню на неделю
app.include_router(shopping_pages.router)  # список покупок
app.include_router(spending_pages.router)  # «Приготовила» и траты
app.include_router(api_planning.router)  # API: настройки, траты, бюджет, покупки
app.include_router(api_menu.router)  # API: меню на неделю
app.include_router(price_pages.router)  # «Мои цены» на сайте
app.include_router(api_prices.router)  # API: свои цены
app.include_router(api_products.router)  # API: свои товары
app.include_router(purchase_pages.router)  # «Мои покупки» на сайте
app.include_router(api_purchases.router)  # API: фактические покупки
app.include_router(analytics_pages.router)  # «Аналитика» на сайте
app.include_router(api_analytics.router)  # API: аналитика бюджета
app.include_router(price_history_pages.router)  # «Цены продуктов» и страница продукта
app.include_router(api_price_history.router)  # API: история цен


# ---------- HTML-страницы (для человека) ----------
# include_in_schema=False — не показывать их в Swagger.


FILTER_LIMIT = 100_000  # больше в фильтрах-числах вводить незачем


def read_limit(text, title, errors):
    """Число из поля фильтра. Пусто — None; не число — сообщение в errors."""
    text = text.strip()
    if not text:
        return None
    if text.isascii() and text.isdigit() and len(text) <= 6 and 1 <= int(text) <= FILTER_LIMIT:
        return int(text)
    errors.append(f"{title}: нужно целое число от 1 до {FILTER_LIMIT}")
    return None


@app.get("/", include_in_schema=False)
def index(
    request: Request,
    filtered: bool = False,
    equipment: Annotated[list[str] | None, Query()] = None,
    max_cost: str = "",
    max_minutes: str = "",
    max_calories: str = "",
    meal: str = "",
    diet: str = profiles.BASIC_DIET,
    allergies: Annotated[list[str] | None, Query()] = None,
    have: Annotated[list[str] | None, Query()] = None,
):
    errors = []
    from_profile = False
    user = site_user(request)
    profile = profiles.get_profile(user["id"]) if user else None
    always_have = profile["products"] if profile else []
    all_products = list_products()
    if filtered:
        # Форма отправлена — берём ровно то, что в ней, даже если не отмечено ничего.
        selected = filters.Filters(
            equipment=equipment or [],
            max_cost=read_limit(max_cost, "Цена порции", errors),
            max_minutes=read_limit(max_minutes, "Время", errors),
            max_calories=read_limit(max_calories, "Калории", errors),
            meal=meal if meal in MEALS else None,
            diet=diet if diet in profiles.PROFILE_DIETS else profiles.BASIC_DIET,
            allergies=[item for item in profiles.ALLERGIES if item in (allergies or [])],
            have=[item for item in all_products if item in (have or [])],
            always_have=always_have,
        )
    else:
        # Первый заход: вся техника отмечена, питание и аллергии — из профиля.
        selected = filters.Filters(
            equipment=EQUIPMENT,
            diet=profile["diet"] if profile else profiles.BASIC_DIET,
            allergies=profile["allergies"] if profile else [],
            always_have=always_have,
        )
        from_profile = selected.diet != profiles.BASIC_DIET or bool(selected.allergies)

    all_recipes = with_serving_cost(load_recipes(), user and user["id"])
    # Сначала без приёма пищи: так видно, сколько рецептов будет на каждой вкладке
    any_meal = filters.sort_by_cost(
        filters.apply_filters(all_recipes, replace(selected, meal=None))
    )
    by_meal = {item: [r for r in any_meal if suits_meal(r, item)] for item in MEALS}
    recipes = by_meal[selected.meal] if selected.meal else any_meal
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "recipes": recipes,
            "favorites": favorites.recipe_ids(user["id"]) if user else None,
            "total_any_meal": len(any_meal),
            "meal_counts": {item: len(found) for item, found in by_meal.items()},
            "filters": selected,
            "chosen_filters": filters.describe(selected),
            "from_profile": from_profile,
            "errors": errors,
            "relax": [] if recipes else filters.what_to_relax(all_recipes, selected),
            "all_products": all_products,
            "all_equipment": EQUIPMENT,
            "diets": profiles.PROFILE_DIETS,
            "all_allergies": profiles.ALLERGIES,
            "filter_limit": FILTER_LIMIT,
        },
    )


@app.get("/recipes/{recipe_id}", include_in_schema=False)
def recipe_page(
    request: Request,
    recipe_id: int,
    servings: ServingsQuery = DEFAULT_SERVINGS,
    budget: Literal[tuple(profiles.BUDGET_PERIODS)] | None = None,  # за какой период
    cooked: bool = False,  # только что нажали «Приготовила»
):
    recipe = get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    user = site_user(request)
    price_list = prices.load_prices(user and user["id"])
    ingredients, cost, cost_per_serving = prices.with_costs(
        scale_ingredients(recipe, servings), servings, price_list
    )
    return templates.TemplateResponse(
        request,
        "recipe.html",
        {
            "recipe": recipe,
            "favorites": favorites.recipe_ids(user["id"]) if user else None,
            "servings": servings,
            "ingredients": ingredients,
            "cost": cost,
            "cost_per_serving": cost_per_serving,
            "budget": spending.budget_after(user["id"], cost, budget) if user else None,
            "in_shopping_list": shopping.servings_in_list(user["id"], recipe_id) if user else None,
            "just_cooked": cooked and user is not None,
            "budget_periods": list(profiles.BUDGET_PERIODS),
            "price_notes": prices.price_notes(ingredients, price_list),
            "unknown_prices": prices.unknown(ingredients),
            "unknown_units": own_prices.suggested_units(prices.unknown(ingredients)),
            "price_units": own_prices.UNITS,
            "photo_url": photos.photo_url(recipe_id) if photos.has_photo(recipe_id) else None,
            "min_servings": MIN_SERVINGS,
            "max_servings": MAX_SERVINGS,
        },
    )


@app.get("/favorites", include_in_schema=False)
def favorites_page(request: Request):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    recipes = with_serving_cost(favorites.list_recipes(user["id"]), user["id"])
    return templates.TemplateResponse(
        request,
        "favorites.html",
        {"recipes": recipes, "favorites": {recipe["id"] for recipe in recipes}},
        headers={"Cache-Control": "no-store"},
    )


@app.post("/recipes/{recipe_id}/favorite", include_in_schema=False)
def change_favorite(request: Request, recipe_id: int, add: Annotated[bool, Form()]):
    """Сердечко: add — добавить в избранное или убрать."""
    user = site_user(request)
    if user is None:
        return redirect("/login")
    find_recipe_or_404(recipe_id)
    if add:
        favorites.add(user["id"], recipe_id)
    else:
        favorites.remove(user["id"], recipe_id)
    return redirect(f"/recipes/{recipe_id}")


# ---------- JSON API (для программ и автотестов) ----------


LimitQuery = Annotated[int | None, Query(ge=1, le=FILTER_LIMIT)]


@app.get("/api/recipes", response_model=RecipeList, tags=["Рецепты"])
def api_list_recipes(
    equipment: Annotated[
        list[str] | None,
        Query(description="Доступная техника. Не указана — фильтра нет"),
    ] = None,
    max_cost: LimitQuery = None,
    max_minutes: LimitQuery = None,
    max_calories: LimitQuery = None,
    meal: Annotated[
        Literal[tuple(MEALS)] | None, Query(description="Не указан — рецепты для любого")
    ] = None,
    diet: Literal[tuple(profiles.PROFILE_DIETS)] = profiles.BASIC_DIET,
    allergies: Annotated[
        list[Literal[tuple(profiles.ALLERGIES)]] | None,
        Query(description="Рецепты с этими аллергенами не показываются"),
    ] = None,
    have: Annotated[
        list[str] | None,
        Query(description="Продукты, которые есть. Не хватает больше двух — рецепта нет в списке"),
    ] = None,
    sort: Annotated[
        Literal["id", "cost"], Query(description="cost — сначала дешёвые")
    ] = "id",
    user: OptionalUser = None,
):
    """Список рецептов. Можно передать любые фильтры, они действуют вместе.

    С токеном стоимость считается и по своим ценам пользователя.
    """
    selected = filters.Filters(
        equipment=equipment,
        max_cost=max_cost,
        max_minutes=max_minutes,
        max_calories=max_calories,
        meal=meal,
        diet=diet,
        allergies=allergies or [],
        have=have or [],
    )
    recipes = filters.apply_filters(
        with_serving_cost(load_recipes(), user and user["id"]), selected
    )
    if sort == "cost":
        recipes = filters.sort_by_cost(recipes)
    return recipe_list(recipes)


@app.get("/api/me/recipes", response_model=RecipeList, responses=UNAUTHORIZED, tags=["Рецепты"])
def api_list_own_recipes(user: CurrentUser):
    """Рецепты, которые создал я, новые сверху."""
    own = [recipe for recipe in load_recipes() if recipe["owner_id"] == user["id"]]
    return recipe_list(with_serving_cost(reversed(own), user["id"]))


@app.get("/api/products", response_model=ProductList, tags=["Продукты"])
def api_list_products(
    section: Annotated[
        Literal[tuple(sections.section_names())] | None,
        Query(description="Только продукты этого раздела; список разделов — GET /api/product-sections"),
    ] = None,
    sort: Annotated[
        Literal["name", "change_year", "change_month"],
        Query(description="name — по алфавиту; change_year, change_month — сильнее подорожавшие сверху"),
    ] = "name",
):
    """Все продукты из рецептов с общими ценами, разделом и изменением цены. Воды нет: она бесплатная.

    Цены нет — price, unit и price_date равны null, source — «неизвестна».
    Свои цены пользователя — в GET /api/me/prices. История цены — GET /api/products/{product}/prices.
    При сортировке по изменению продукты без истории — в конце.
    """
    price_list = prices.load_prices()
    changes = {item["product"]: item for item in price_history.product_list(sort)}
    items = [
        {
            **price_list.get(product, unknown_price(product)),
            "section": sections.section_of(product),
            "change_month_percent": changes[product]["change_month_percent"],
            "change_year_percent": changes[product]["change_year_percent"],
        }
        for product in changes  # уже в нужном порядке
    ]
    if section is not None:
        items = [item for item in items if item["section"] == section]
    return {"total": len(items), "items": items}


def unknown_price(product):
    return {
        "product": product, "price": None, "unit": None,
        "piece_weight_g": None, "price_date": None, "source": "неизвестна",
    }


@app.get("/api/product-sections", response_model=ProductSectionList, tags=["Продукты"])
def api_list_sections():
    """Разделы продуктов, как в магазине, по порядку. «Другое» — последний."""
    count = Counter(sections.section_of(product) for product in list_products())
    items = [
        {"section": name, "products_count": count[name]} for name in sections.section_names()
    ]
    return {"total": len(items), "items": items}


@app.get(
    "/api/recipes/{recipe_id}",
    response_model=RecipeDetail,
    responses={404: {"model": ErrorResponse, "description": "Рецепта нет"}},
    tags=["Рецепты"],
)
def api_get_recipe(
    recipe_id: int, user: OptionalUser = None, servings: ServingsQuery = DEFAULT_SERVINGS
):
    """Один рецепт; ингредиенты пересчитаны на `servings` порций (ТЗ 5.6).

    С токеном стоимость считается и по своим ценам пользователя.
    """
    return recipe_detail(find_recipe_or_404(recipe_id), servings, user and user["id"])


def with_serving_cost(recipes, user_id=None):
    """Добавляет рецептам стоимость порции — для карточек.

    Считаем на число порций по умолчанию: столько же покажет страница рецепта.
    user_id — учесть свои цены пользователя.
    """
    price_list = prices.load_prices(user_id)
    result = []
    for recipe in recipes:
        scaled = scale_ingredients(recipe, DEFAULT_SERVINGS)
        priced, _, cost_per_serving = prices.with_costs(scaled, DEFAULT_SERVINGS, price_list)
        result.append({
            **recipe,
            "cost_per_serving": cost_per_serving,
            "unknown_prices": prices.unknown(priced),
            "priced_ingredients": priced,
            "missing": [],  # заполнит фильтр по продуктам
            "missing_cost": 0,
        })
    return result


def recipe_list(recipes):
    """Ответ «список рецептов» из рецептов с cost_per_serving; стоимость — до копеек."""
    items = [
        {
            **recipe,
            "cost_per_serving": round(recipe["cost_per_serving"], 2),
            "missing_cost": round(recipe["missing_cost"], 2),
        }
        for recipe in recipes
    ]
    return {"total": len(items), "items": items}


def recipe_detail(recipe, servings, user_id=None):
    """Ответ «рецепт целиком», ингредиенты и стоимость — на servings порций."""
    priced, cost, cost_per_serving = prices.with_costs(
        scale_ingredients(recipe, servings), servings, prices.load_prices(user_id)
    )
    ingredients = [
        # Округляем до сотых, чтобы не отдавать 33.333333333333336
        {
            **item,
            "amount": round(item["amount"], 2),
            "cost": None if item["cost"] is None else round(item["cost"], 2),
        }
        for item in priced
    ]
    return {
        **recipe,
        "servings": servings,
        "source_servings": recipe["servings"],
        "cost": round(cost, 2),
        "cost_per_serving": round(cost_per_serving, 2),
        "unknown_prices": prices.unknown(priced),
        "ingredients": ingredients,
        "photo_url": photos.photo_url(recipe["id"]) if photos.has_photo(recipe["id"]) else None,
    }


# ---------- Вход и пользователь ----------

@app.post(
    "/api/auth/register",
    status_code=201,
    response_model=User,
    responses={409: {"model": ErrorResponse, "description": "Логин занят"}},
    tags=["Вход"],
)
def api_register(data: RegisterRequest):
    """Регистрация. Токен не выдаётся: после неё нужно войти через /api/auth/login."""
    user = auth.register(data.username, data.password)
    if user is None:
        raise HTTPException(status_code=409, detail="Этот логин уже занят")
    return user


@app.post(
    "/api/auth/login",
    response_model=Token,
    responses={401: {"model": ErrorResponse, "description": "Неверный логин или пароль"}},
    tags=["Вход"],
)
def api_login(credentials: LoginRequest):
    """Вход по логину и паролю. В ответе — токен для остальных запросов."""
    user = auth.authenticate(credentials.username, credentials.password)
    if user is None:
        # Один и тот же ответ для «нет такого пользователя» и «неверный пароль»:
        # иначе по ответу можно узнать, какие логины существуют.
        raise HTTPException(status_code=401, detail="Неверный логин или пароль")
    return {"access_token": auth.create_token(user["id"]), "token_type": "bearer"}


@app.post("/api/auth/logout", status_code=204, responses=UNAUTHORIZED, tags=["Вход"])
def api_logout(user: CurrentUser):
    """Выход: токен перестаёт работать. Ответ 204 — без тела."""
    auth.revoke_token(user["token"])
    return Response(status_code=204)


@app.get("/api/me", response_model=User, responses=UNAUTHORIZED, tags=["Вход"])
def api_me(user: CurrentUser):
    """Кто я: пользователь, которому выдан токен."""
    return user


@app.patch(
    "/api/me",
    response_model=User,
    responses={
        **UNAUTHORIZED,
        403: {"model": ErrorResponse, "description": "Неверный текущий пароль"},
        409: {"model": ErrorResponse, "description": "Логин занят"},
    },
    tags=["Вход"],
)
def api_update_me(data: UserUpdate, user: CurrentUser):
    """Изменить свой логин и/или пароль. Присылаются только те поля, что меняются.

    Для смены пароля нужен `current_password`. После неё остальные входы
    (другие токены) перестают работать, а этот токен остаётся.
    """
    if data.new_password is not None and not auth.check_password(
        user["id"], data.current_password
    ):
        # Не 401: с токеном всё в порядке, неверный только пароль
        raise HTTPException(status_code=403, detail="Неверный текущий пароль")
    if not auth.update_user(
        user["id"], data.username, data.new_password, keep_token=user["token"]
    ):
        raise HTTPException(status_code=409, detail="Этот логин уже занят")
    return {**user, "username": data.username or user["username"]}


# ---------- Создание, изменение, удаление рецептов ----------

FORBIDDEN = {403: {"model": ErrorResponse, "description": "Рецепт чужой"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Рецепт с таким названием уже есть"}}


def check_title_free(title, except_id=None):
    if recipes_store.title_taken(title, except_id):
        raise HTTPException(status_code=409, detail="Рецепт с таким названием уже есть")


def check_can_edit(user, recipe):
    """Менять и удалять рецепт может только его автор. Остальным — 403."""
    if recipe["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Можно менять только свои рецепты")


@app.post(
    "/api/recipes",
    status_code=201,
    response_model=RecipeDetail,
    responses={**UNAUTHORIZED, **CONFLICT},
    tags=["Рецепты"],
)
def api_create_recipe(data: RecipeIn, user: CurrentUser, response: Response):
    """Создать рецепт. Автор — тот, кто вошёл. Ответ 201 и заголовок Location."""
    check_title_free(data.title)
    recipe = recipes_store.create_recipe(data.model_dump(), owner_id=user["id"])
    # Location — адрес нового рецепта: по нему его можно сразу получить через GET
    response.headers["Location"] = f"/api/recipes/{recipe['id']}"
    return recipe_detail(recipe, recipe["servings"], user["id"])


@app.put(
    "/api/recipes/{recipe_id}",
    response_model=RecipeDetail,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND, **CONFLICT},
    tags=["Рецепты"],
)
def api_update_recipe(recipe_id: int, data: RecipeIn, user: CurrentUser):
    """Заменить рецепт целиком: присылается полный рецепт, как в POST."""
    recipe = find_recipe_or_404(recipe_id)
    check_can_edit(user, recipe)
    check_title_free(data.title, except_id=recipe_id)
    updated = recipes_store.update_recipe(recipe_id, data.model_dump())
    return recipe_detail(updated, updated["servings"], user["id"])


@app.delete(
    "/api/recipes/{recipe_id}",
    status_code=204,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
    tags=["Рецепты"],
)
def api_delete_recipe(recipe_id: int, user: CurrentUser):
    """Удалить рецепт. Ответ 204 — без тела."""
    recipe = find_recipe_or_404(recipe_id)
    check_can_edit(user, recipe)
    recipes_store.delete_recipe(recipe_id)
    return Response(status_code=204)


# ---------- Фото рецепта ----------


@app.post(
    "/api/recipes/{recipe_id}/photo",
    status_code=201,
    response_model=PhotoInfo,
    responses={
        **UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND,
        413: {"model": ErrorResponse, "description": "Файл больше 2 МБ"},
        415: {"model": ErrorResponse, "description": "Не JPEG и не PNG"},
    },
    tags=["Фото"],
)
def api_upload_photo(
    recipe_id: int,
    user: CurrentUser,
    response: Response,
    file: Annotated[UploadFile, File(description="Картинка JPEG или PNG, до 2 МБ")],
):
    """Загрузить фото рецепта (multipart/form-data, поле `file`).

    Если фото уже было — заменяется. Формат определяется по содержимому файла,
    а не по имени и не по типу, который прислал клиент. Картинка пересохраняется
    начисто: метаданные (EXIF, GPS) и всё спрятанное в файле удаляются.
    """
    recipe = find_recipe_or_404(recipe_id)
    check_can_edit(user, recipe)

    # Читаем на 1 байт больше лимита: этого хватит, чтобы понять «слишком большой»,
    # и не придётся читать в память весь огромный файл.
    data = file.file.read(photos.MAX_PHOTO_BYTES + 1)
    try:
        clean_data, content_type, width, height = photos.prepare_photo(data)
    except photos.PhotoError as error:
        raise HTTPException(status_code=error.status, detail=error.detail)

    photos.save_photo(recipe_id, clean_data, content_type, width, height)
    response.headers["Location"] = photos.photo_url(recipe_id)
    return photos.photo_info(recipe_id, photos.get_photo(recipe_id))


@app.get(
    "/api/recipes/{recipe_id}/photo",
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}, "image/png": {}}, "description": "Сама картинка"},
        **NOT_FOUND,
    },
    tags=["Фото"],
)
def api_get_photo(recipe_id: int):
    """Фото рецепта — байты картинки с нужным Content-Type."""
    find_recipe_or_404(recipe_id)
    photo = photos.get_photo(recipe_id)
    if photo is None:
        raise HTTPException(status_code=404, detail="У рецепта нет фото")
    return Response(content=photo["data"], media_type=photo["content_type"])


@app.delete(
    "/api/recipes/{recipe_id}/photo",
    status_code=204,
    responses={**UNAUTHORIZED, **FORBIDDEN, **NOT_FOUND},
    tags=["Фото"],
)
def api_delete_photo(recipe_id: int, user: CurrentUser):
    """Удалить фото рецепта. Сам рецепт остаётся."""
    recipe = find_recipe_or_404(recipe_id)
    check_can_edit(user, recipe)
    if not photos.has_photo(recipe_id):
        raise HTTPException(status_code=404, detail="У рецепта нет фото")
    photos.delete_photo(recipe_id)
    return Response(status_code=204)


# ---------- Избранное ----------
# PUT и DELETE идемпотентны: повторный одинаковый запрос ничего не меняет
# и отвечает так же — 204. Ошибка только если такого рецепта вообще нет (404).


@app.get("/api/favorites", response_model=RecipeList, responses=UNAUTHORIZED, tags=["Избранное"])
def api_list_favorites(user: CurrentUser):
    """Мои избранные рецепты, последние добавленные — первыми."""
    items = favorites.list_recipes(user["id"])
    return recipe_list(with_serving_cost(items, user["id"]))


@app.put(
    "/api/favorites/{recipe_id}",
    status_code=204,
    responses={**UNAUTHORIZED, **NOT_FOUND},
    tags=["Избранное"],
)
def api_add_favorite(recipe_id: int, user: CurrentUser):
    """Добавить рецепт в избранное. Уже там — тоже 204."""
    find_recipe_or_404(recipe_id)
    favorites.add(user["id"], recipe_id)
    return Response(status_code=204)


@app.delete(
    "/api/favorites/{recipe_id}",
    status_code=204,
    responses={**UNAUTHORIZED, **NOT_FOUND},
    tags=["Избранное"],
)
def api_remove_favorite(recipe_id: int, user: CurrentUser):
    """Убрать рецепт из избранного. Его там не было — тоже 204."""
    find_recipe_or_404(recipe_id)
    favorites.remove(user["id"], recipe_id)
    return Response(status_code=204)
