"""Ожидаемые схемы JSON-ответов API — со стороны тестировщика.

Специально НЕ импортируем app/schemas.py: иначе тест сверял бы код сам с собой
и не заметил бы, что разработчик поменял схему.

Схемы строже, чем в приложении:
- extra="forbid" — лишнее поле в ответе = ошибка (в ответ не утекло лишнего);
- strict=True    — без подмены типов: "10" вместо 10 = ошибка;
- поля без значения по умолчанию обязательны: пропавшее поле = ошибка.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class RecipeCard(StrictModel):
    id: int = Field(ge=1)
    title: str = Field(min_length=1)
    ready_in_minutes: int = Field(gt=0)
    calories_per_serving: int = Field(gt=0)
    equipment: list[str]
    diets: list[Literal["вегетарианское", "веган"]]
    cost_per_serving: float = Field(ge=0)
    missing: list[str]
    missing_cost: float = Field(ge=0)
    unknown_prices: list[str]


class RecipeList(StrictModel):
    total: int = Field(ge=0)
    items: list[RecipeCard]


class Ingredient(StrictModel):
    name: str = Field(min_length=1)
    amount: float = Field(gt=0)
    unit: Literal["г", "мл", "шт"]
    cost: float | None = Field(ge=0)  # обязательное поле, но может быть null


class RecipeDetail(StrictModel):
    id: int = Field(ge=1)
    title: str = Field(min_length=1)
    author: str = Field(min_length=1)
    photo_url: str | None  # обязательное поле, но может быть null
    servings: int = Field(ge=1, le=20)
    source_servings: int = Field(ge=1)
    ready_in_minutes: int = Field(gt=0)
    calories_per_serving: int = Field(gt=0)
    sugar_per_serving_g: int = Field(ge=0)
    calories_per_100g: int = Field(gt=0)
    cost: float = Field(ge=0)
    cost_per_serving: float = Field(ge=0)
    ingredients: list[Ingredient] = Field(min_length=1)
    steps: list[str] = Field(min_length=1)
    equipment: list[str]
    cooking_methods: list[str]
    diets: list[Literal["вегетарианское", "веган"]]
    meals: list[Literal["завтрак", "обед", "ужин", "перекус"]]
    unknown_prices: list[str]
    calculated_fields: list[str]
    unknown_calories: list[str]
    protein_g: float = Field(ge=0)
    fat_g: float = Field(ge=0)
    carbs_g: float = Field(ge=0)
    unknown_macros: list[str]


class Error(StrictModel):
    detail: str


class ValidationError(StrictModel):
    """Ответ 422 от FastAPI: список того, что не так с запросом."""

    model_config = ConfigDict(extra="allow", strict=True)  # формат задаёт FastAPI
    detail: list[dict]


class Token(StrictModel):
    access_token: str = Field(min_length=20)  # короткий токен легко подобрать
    token_type: Literal["bearer"]


class User(StrictModel):
    """extra="forbid" здесь особенно важен: хеш пароля в ответе = падение теста."""

    id: int = Field(ge=1)
    username: str = Field(min_length=1)


class PhotoInfo(StrictModel):
    recipe_id: int = Field(ge=1)
    url: str
    content_type: Literal["image/jpeg", "image/png"]
    size_bytes: int = Field(gt=0, le=2 * 1024 * 1024)
    width: int = Field(gt=0, le=5000)
    height: int = Field(gt=0, le=5000)
