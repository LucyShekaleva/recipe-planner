from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.templating import Jinja2Templates

from app.recipes import load_recipes

app = FastAPI()
templates = Jinja2Templates(directory=Path(__file__).parent / "templates")


@app.get("/")
def index(request: Request):
    recipes = load_recipes()
    return templates.TemplateResponse(request, "index.html", {"recipes": recipes})
