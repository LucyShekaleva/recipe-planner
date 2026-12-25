"""Общее для всех ручек API: кто прислал запрос, поиск рецепта, описания ошибок."""

from typing import Annotated

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app import auth
from app.recipes import get_recipe
from app.schemas import ErrorResponse

MAX_ID = 2**63 - 1  # больше SQLite хранить не умеет

# Достаёт токен из заголовка «Authorization: Bearer <токен>».
# Благодаря ему в Swagger появляется кнопка Authorize.
# auto_error=False: если заголовка нет, ошибку 401 вернём сами, с понятным текстом.
bearer = HTTPBearer(auto_error=False, description="Токен из POST /api/auth/login")

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Нет токена или он недействителен"}}
NOT_FOUND = {404: {"model": ErrorResponse, "description": "Рецепта нет"}}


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


def optional_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
):
    """Для ручек, открытых всем: пользователь по токену или None. Ошибки 401 нет."""
    user = None if credentials is None else auth.get_user_by_token(credentials.credentials)
    return dict(user) if user else None


# С токеном ответ учитывает свои цены пользователя, без токена — только общие
OptionalUser = Annotated[dict | None, Depends(optional_user)]


def find_recipe_or_404(recipe_id):
    recipe = get_recipe(recipe_id) if abs(recipe_id) <= MAX_ID else None
    if recipe is None:
        raise HTTPException(status_code=404, detail="Рецепт не найден")
    return recipe
