"""Фикстуры рецептов. Подключены импортом в autotests/api_json/conftest.py."""

import pytest

from autotests.common.data.recipes import new_recipe


@pytest.fixture
def user_recipe(client, user_headers):
    """Рецепт, созданный пользователем user. Возвращает тело ответа."""
    response = client.post("/api/recipes", json=new_recipe(), headers=user_headers)
    assert response.status_code == 201, response.text
    return response.json()
