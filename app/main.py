from typing import Annotated, Literal

from fastapi import Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import account_pages, auth, favorites, photos, prices, profiles, spending, spending_pages
from app.recipes import (
    EQUIPMENT,
    MAX_SERVINGS,
    MIN_SERVINGS,
    filter_by_equipment,
    get_recipe,
    load_recipes,
    scale_ingredients,
)
from app import recipes as recipes_store
from app.schemas import (
    ErrorResponse,
    LoginRequest,
    PhotoInfo,
    RecipeDetail,
    RecipeIn,
    RecipeList,
    RegisterRequest,
    Token,
    User,
    UserUpdate,
)
from app.templating import site_user, templates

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


app.include_router(account_pages.router)  # регистрация, вход и профиль на сайте
app.include_router(spending_pages.router)  # «Приготовила» и траты


# ---------- HTML-страницы (для человека) ----------
# include_in_schema=False — не показывать их в Swagger.


@app.get("/", include_in_schema=False)
def index(
    request: Request,
    filtered: bool = False,
    equipment: Annotated[list[str] | None, Query()] = None,
):
    # Первый заход (форму ещё не отправляли) — вся техника отмечена (ТЗ 5.2).
    # Форма отправлена — берём ровно отмеченное, даже если не отмечено ничего.
    selected_equipment = (equipment or []) if filtered else EQUIPMENT

    recipes = filter_by_equipment(load_recipes(), selected_equipment)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "recipes": with_serving_cost(recipes),
            "all_equipment": EQUIPMENT,
            "selected_equipment": selected_equipment,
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
    price_list = prices.load_prices()
    ingredients, cost, cost_per_serving = prices.with_costs(
        scale_ingredients(recipe, servings), servings, price_list
    )
    user = site_user(request)
    return templates.TemplateResponse(
        request,
        "recipe.html",
        {
            "recipe": recipe,
            "servings": servings,
            "ingredients": ingredients,
            "cost": cost,
            "cost_per_serving": cost_per_serving,
            "budget": spending.budget_after(user["id"], cost, budget) if user else None,
            "just_cooked": cooked and user is not None,
            "budget_periods": list(profiles.BUDGET_PERIODS),
            "temporary_prices": prices.has_temporary_prices(ingredients, price_list),
            "photo_url": photos.photo_url(recipe_id) if photos.has_photo(recipe_id) else None,
            "min_servings": MIN_SERVINGS,
            "max_servings": MAX_SERVINGS,
        },
    )


# ---------- JSON API (для программ и автотестов) ----------


@app.get("/api/recipes", response_model=RecipeList, tags=["Рецепты"])
def api_list_recipes(
    equipment: Annotated[
        list[str] | None,
        Query(description="Доступная техника. Не указана — фильтра нет (ТЗ 5.2)"),
    ] = None,
):
    """Список рецептов. С `equipment` — только те, для которых хватает техники."""
    recipes = load_recipes()
    if equipment is not None:
        recipes = filter_by_equipment(recipes, equipment)
    return recipe_list(recipes)


@app.get(
    "/api/recipes/{recipe_id}",
    response_model=RecipeDetail,
    responses={404: {"model": ErrorResponse, "description": "Рецепта нет"}},
    tags=["Рецепты"],
)
def api_get_recipe(recipe_id: int, servings: ServingsQuery = DEFAULT_SERVINGS):
    """Один рецепт; ингредиенты пересчитаны на `servings` порций (ТЗ 5.6)."""
    return recipe_detail(find_recipe_or_404(recipe_id), servings)


def find_recipe_or_404(recipe_id):
    recipe = get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    return recipe


def with_serving_cost(recipes):
    """Добавляет рецептам стоимость порции — для карточек.

    Считаем на число порций по умолчанию: столько же покажет страница рецепта.
    """
    price_list = prices.load_prices()
    result = []
    for recipe in recipes:
        scaled = scale_ingredients(recipe, DEFAULT_SERVINGS)
        _, _, cost_per_serving = prices.with_costs(scaled, DEFAULT_SERVINGS, price_list)
        result.append({**recipe, "cost_per_serving": cost_per_serving})
    return result


def recipe_list(recipes):
    """Ответ «список рецептов»; стоимость — до копеек."""
    items = [
        {**recipe, "cost_per_serving": round(recipe["cost_per_serving"], 2)}
        for recipe in with_serving_cost(recipes)
    ]
    return {"total": len(items), "items": items}


def recipe_detail(recipe, servings):
    """Ответ «рецепт целиком», ингредиенты и стоимость — на servings порций."""
    priced, cost, cost_per_serving = prices.with_costs(
        scale_ingredients(recipe, servings), servings, prices.load_prices()
    )
    ingredients = [
        # Округляем до сотых, чтобы не отдавать 33.333333333333336
        {**item, "amount": round(item["amount"], 2), "cost": round(item["cost"], 2)}
        for item in priced
    ]
    return {
        **recipe,
        "servings": servings,
        "source_servings": recipe["servings"],
        "cost": round(cost, 2),
        "cost_per_serving": round(cost_per_serving, 2),
        "ingredients": ingredients,
        "photo_url": photos.photo_url(recipe["id"]) if photos.has_photo(recipe["id"]) else None,
    }


# ---------- Вход и пользователь ----------

# Достаёт токен из заголовка «Authorization: Bearer <токен>».
# Благодаря ему в Swagger появляется кнопка Authorize.
# auto_error=False: если заголовка нет, ошибку 401 вернём сами, с понятным текстом.
bearer = HTTPBearer(auto_error=False, description="Токен из POST /api/auth/login")

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Нет токена или он недействителен"}}


def current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    """Пользователь по токену из запроса. Нет токена или он неверный — 401."""
    user = None if credentials is None else auth.get_user_by_token(credentials.credentials)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Нужен вход: передайте токен в заголовке Authorization",
            headers={"WWW-Authenticate": "Bearer"},  # так требует стандарт для 401
        )
    return {**dict(user), "token": credentials.credentials}


CurrentUser = Annotated[dict, Depends(current_user)]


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
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Рецепта нет"}}
CONFLICT = {409: {"model": ErrorResponse, "description": "Рецепт с таким названием уже есть"}}


def check_title_free(title, except_id=None):
    if recipes_store.title_taken(title, except_id):
        raise HTTPException(status_code=409, detail="Рецепт с таким названием уже есть")


def check_can_edit(user, recipe):
    """Менять и удалять рецепт может его автор или админ. Остальным — 403."""
    if user["role"] != "admin" and recipe["owner_id"] != user["id"]:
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
    return recipe_detail(recipe, recipe["servings"])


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
    return recipe_detail(updated, updated["servings"])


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
    return recipe_list(items)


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
