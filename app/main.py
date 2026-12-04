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

DEFAULT_SERVINGS = 2  # ТЗ 5.6
MIN_SERVINGS = 1
MAX_SERVINGS = 20

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["amount"] = format_amount
templates.env.filters["servings_phrase"] = servings_phrase


@app.get("/")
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


@app.get("/recipes/{recipe_id}")
def recipe_page(
    request: Request,
    recipe_id: int,
    servings: Annotated[int, Query(ge=MIN_SERVINGS, le=MAX_SERVINGS)] = DEFAULT_SERVINGS,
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
