from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.templating import Jinja2Templates

from app.formatting import format_amount, servings_phrase
from app.recipes import (
    EQUIPMENT,
    filter_by_equipment,
    get_recipe,
    load_recipes,
    scale_ingredients,
)
from app.schemas import ErrorResponse, RecipeDetail, RecipeList

DEFAULT_SERVINGS = 2  # ТЗ 5.6
MIN_SERVINGS = 1
MAX_SERVINGS = 20

ServingsQuery = Annotated[
    int,
    Query(ge=MIN_SERVINGS, le=MAX_SERVINGS, description="Число порций, от 1 до 20"),
]

app = FastAPI(
    title="Вкусно и экономно — API",
    description="Учебное API рецептов. HTML-страницы сайта здесь не показаны.",
)
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["amount"] = format_amount
templates.env.filters["servings_phrase"] = servings_phrase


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
            "recipes": recipes,
            "all_equipment": EQUIPMENT,
            "selected_equipment": selected_equipment,
        },
    )


@app.get("/recipes/{recipe_id}", include_in_schema=False)
def recipe_page(
    request: Request,
    recipe_id: int,
    servings: ServingsQuery = DEFAULT_SERVINGS,
):
    recipe = get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    return templates.TemplateResponse(
        request,
        "recipe.html",
        {
            "recipe": recipe,
            "servings": servings,
            "ingredients": scale_ingredients(recipe, servings),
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
    return {"total": len(recipes), "items": recipes}


@app.get(
    "/api/recipes/{recipe_id}",
    response_model=RecipeDetail,
    responses={404: {"model": ErrorResponse, "description": "Рецепта нет"}},
    tags=["Рецепты"],
)
def api_get_recipe(recipe_id: int, servings: ServingsQuery = DEFAULT_SERVINGS):
    """Один рецепт; ингредиенты пересчитаны на `servings` порций (ТЗ 5.6)."""
    recipe = get_recipe(recipe_id)
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")

    ingredients = [
        # Округляем до сотых, чтобы не отдавать 33.333333333333336
        {**ingredient, "amount": round(ingredient["amount"], 2)}
        for ingredient in scale_ingredients(recipe, servings)
    ]
    return {
        **recipe,
        "servings": servings,
        "source_servings": recipe["servings"],
        "ingredients": ingredients,
    }
