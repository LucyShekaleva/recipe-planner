"""Схемы JSON-ответов API (Pydantic).

FastAPI по ним проверяет и собирает ответ и показывает их в Swagger (/docs).
"""

from typing import Literal

from pydantic import BaseModel, Field


class RecipeCard(BaseModel):
    """Рецепт в списке: только то, что нужно для карточки."""

    id: int = Field(examples=[1])
    title: str = Field(examples=["Омлет"])
    ready_in_minutes: int = Field(description="Время приготовления, мин", examples=[10])
    calories_per_serving: int = Field(description="ккал на порцию", examples=[220])
    equipment: list[str] = Field(examples=[["плита"]])
    diets: list[str] = Field(examples=[["вегетарианское"]])


class RecipeList(BaseModel):
    """Ответ GET /api/recipes."""

    total: int = Field(description="Сколько рецептов в списке", examples=[3])
    items: list[RecipeCard]


class Ingredient(BaseModel):
    name: str = Field(examples=["молоко"])
    amount: float = Field(description="Количество на выбранное число порций", examples=[100])
    unit: Literal["г", "мл", "шт"]


class RecipeDetail(BaseModel):
    """Ответ GET /api/recipes/{id}: рецепт, пересчитанный на servings порций."""

    id: int
    title: str
    servings: int = Field(description="На сколько порций пересчитаны ингредиенты", examples=[2])
    source_servings: int = Field(description="На сколько порций рецепт в источнике", examples=[4])
    ready_in_minutes: int
    calories_per_serving: int
    sugar_per_serving_g: int
    calories_per_100g: int
    ingredients: list[Ingredient]
    steps: list[str]
    equipment: list[str]
    cooking_methods: list[str]
    diets: list[str]


class ErrorResponse(BaseModel):
    """Ответ с ошибкой, например 404."""

    detail: str = Field(examples=["Рецепт не найден"])


# ---------- Вход ----------


class LoginRequest(BaseModel):
    """Тело запроса POST /api/auth/login."""

    username: str = Field(min_length=1, examples=["user"])
    password: str = Field(min_length=1, examples=["user123"])


class Token(BaseModel):
    """Ответ на успешный вход."""

    access_token: str = Field(description="Передавайте в заголовке Authorization: Bearer <токен>")
    token_type: Literal["bearer"] = "bearer"


class User(BaseModel):
    """Ответ GET /api/me. Хеша пароля здесь нет и быть не должно."""

    id: int = Field(examples=[2])
    username: str = Field(examples=["user"])
    role: Literal["admin", "user"]
