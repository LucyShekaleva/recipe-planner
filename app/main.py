from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.templating import Jinja2Templates

from app.formatting import format_amount, servings_phrase
from app.recipes import get_recipe, load_recipes, scale_ingredients

DEFAULT_SERVINGS = 2  # ТЗ 5.6
MIN_SERVINGS = 1
MAX_SERVINGS = 20

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")
templates.env.filters["amount"] = format_amount
templates.env.filters["servings_phrase"] = servings_phrase


@app.get("/")
def index(request: Request):
    recipes = load_recipes()
    return templates.TemplateResponse(request, "index.html", {"recipes": recipes})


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
