"""Страницы сайта: добавить свой рецепт, изменить его и удалить."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import ValidationError

from app import nutrition, own_products, photos
from app import recipes as recipes_store
from app.account_pages import redirect
from app.schemas import RecipeIn
from app.templating import site_user, templates

router = APIRouter(include_in_schema=False)

UNITS = ["г", "мл", "шт"]
EMPTY_ROWS = 5  # сколько пустых строк для продуктов показать сразу
TITLE_TAKEN = "Рецепт с таким названием уже есть"

# Поле -> что написать, если оно не прошло проверку. Сами границы — в RecipeIn.
RULES = {
    "title": "Название: от 1 до 100 символов",
    "servings": "Порций: целое число от 1 до 20",
    "ready_in_minutes": "Время: целое число минут от 1 до 1440",
    "calories_per_serving": "Калории на порцию: целое число от 1 до 5000",
    "sugar_per_serving_g": "Сахар на порцию: целое число граммов от 0 до 500",
    "calories_per_100g": "Калории на 100 г: целое число от 1 до 900",
    "ingredients": "Продукты: нужно от 1 до 50",
    "steps": "Приготовление: нужно от 1 до 50 шагов",
    "equipment": "Выберите технику из списка",
    "cooking_methods": "Выберите способ приготовления из списка",
    "diets": "Выберите тип питания из списка",
    "meals": "Выберите завтрак, обед, ужин или перекус",
}

FormText = Annotated[str, Form()]
FormList = Annotated[list[str] | None, Form()]


def error_text(error):
    """Ошибка проверки RecipeIn -> понятная фраза."""
    place = error["loc"]
    if len(place) > 1 and place[0] == "ingredients":
        return (
            f"Продукт {place[1] + 1}: нужны название до 50 символов"
            " и количество больше нуля, не больше 100 000"
        )
    if len(place) > 1 and place[0] == "steps":
        return f"Шаг {place[1] + 1}: не длиннее 500 символов"
    return RULES[place[0]]


def read_form(
    title: FormText = "",
    servings: FormText = "",
    ready_in_minutes: FormText = "",
    calories_per_serving: FormText = "",
    sugar_per_serving_g: FormText = "",
    calories_per_100g: FormText = "",
    ingredient_name: FormList = None,
    ingredient_amount: FormList = None,
    ingredient_unit: FormList = None,
    steps: FormText = "",
    equipment: FormList = None,
    cooking_methods: FormList = None,
    diets: FormList = None,
    meals: FormList = None,
):
    """Собирает рецепт из полей формы. Пустые строки продуктов и шагов пропускает."""
    rows = zip(ingredient_name or [], ingredient_amount or [], ingredient_unit or [])
    return {
        "title": title,
        "servings": servings.strip(),
        "ready_in_minutes": ready_in_minutes.strip(),
        # Пустое поле — None: посчитаем по продуктам
        "calories_per_serving": calories_per_serving.strip() or None,
        "sugar_per_serving_g": sugar_per_serving_g.strip() or None,
        "calories_per_100g": calories_per_100g.strip() or None,
        "ingredients": [
            {"name": name.strip(), "amount": amount.strip().replace(",", "."), "unit": unit}
            for name, amount, unit in rows
            if name.strip() or amount.strip()
        ],
        "steps": [line.strip() for line in steps.splitlines() if line.strip()],
        "equipment": equipment or [],
        "cooking_methods": cooking_methods or [],
        "diets": diets or [],
        "meals": meals or [],
    }


RecipeForm = Annotated[dict, Depends(read_form)]
PhotoFile = Annotated[UploadFile | None, File()]


def read_photo(file):
    """Проверенное фото или None, если файл не выбрали. Плохой файл — PhotoError."""
    if file is None or not file.filename:
        return None
    # На 1 байт больше лимита: хватит, чтобы понять «слишком большой»
    return photos.prepare_photo(file.file.read(photos.MAX_PHOTO_BYTES + 1))


def show_form(request, form, recipe=None, errors=(), status=200):
    """Страница с формой. recipe — какой рецепт меняем; None — создаём новый."""
    return templates.TemplateResponse(
        request,
        "recipe_form.html",
        {
            "form": form,
            "recipe": recipe,
            "has_photo": recipe is not None and photos.has_photo(recipe["id"]),
            "errors": errors,
            "units": UNITS,
            "empty_rows": 1 if form.get("ingredients") else EMPTY_ROWS,
            "products": sorted(
                {*own_products.known_products(site_user(request)["id"]), *nutrition.load_nutrition()}
            ),
            "all_equipment": recipes_store.EQUIPMENT,
            "all_methods": recipes_store.COOKING_METHODS,
            "all_diets": recipes_store.DIETS,
            "all_meals": recipes_store.MEALS,
        },
        status_code=status,
    )


def save(request, user, form, file, recipe=None, remove_photo=False):
    """Проверяет форму и сохраняет рецепт. Есть ошибки — показывает форму ещё раз."""
    errors, data, photo, status = [], None, None, 422
    try:
        data = RecipeIn.model_validate(form).model_dump()
    except ValidationError as error:
        errors = list(dict.fromkeys(error_text(item) for item in error.errors()))
    try:
        photo = read_photo(file)
    except photos.PhotoError as error:
        errors.append(f"Фото: {error.detail}")
    if not errors and recipes_store.title_taken(data["title"], recipe["id"] if recipe else None):
        errors, status = [TITLE_TAKEN], 409
    if errors:
        return show_form(request, form, recipe, errors, status)

    if recipe is None:
        saved = recipes_store.create_recipe(data, owner_id=user["id"])
    else:
        saved = recipes_store.update_recipe(recipe["id"], data)
    if photo:
        photos.save_photo(saved["id"], *photo)
    elif remove_photo:
        photos.delete_photo(saved["id"])
    return redirect(f"/recipes/{saved['id']}?servings={saved['servings']}")


def own_recipe(user, recipe_id):
    """Рецепт пользователя. Нет такого — 404, чужой — 403."""
    recipe = recipes_store.get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    if recipe["owner_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Можно менять только свои рецепты")
    return recipe


@router.get("/recipes/new")
def new_recipe_page(request: Request):
    if site_user(request) is None:
        return redirect("/login")
    return show_form(request, {"servings": 2})


@router.post("/recipes/new")
def create_recipe(request: Request, form: RecipeForm, photo: PhotoFile = None):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return save(request, user, form, photo)


@router.get("/recipes/{recipe_id}/edit")
def edit_recipe_page(request: Request, recipe_id: int):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    recipe = own_recipe(user, recipe_id)
    # Посчитанное сайтом показываем пустым: сохранят другие продукты — посчитаем заново
    form = {**recipe, **{field: None for field in recipe["calculated_fields"]}}
    return show_form(request, form, recipe)


@router.post("/recipes/{recipe_id}/edit")
def update_recipe(
    request: Request,
    recipe_id: int,
    form: RecipeForm,
    photo: PhotoFile = None,
    remove_photo: Annotated[bool, Form()] = False,
):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    return save(request, user, form, photo, own_recipe(user, recipe_id), remove_photo)


@router.post("/recipes/{recipe_id}/delete")
def delete_recipe(request: Request, recipe_id: int):
    user = site_user(request)
    if user is None:
        return redirect("/login")
    own_recipe(user, recipe_id)
    recipes_store.delete_recipe(recipe_id)
    return redirect("/profile?saved=recipe_deleted")
