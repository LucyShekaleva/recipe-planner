"""Фикстуры только для API-тестов (api_json)."""

import pytest

from autotests.api_json.actions.auth import login

# Фикстуры из других файлов: pytest ищет фикстуры только в conftest.py,
# поэтому импортируем их сюда — так они доступны всем API-тестам.
from autotests.api_json.fixtures.recipes import user_recipe  # noqa: F401


@pytest.fixture
def admin_headers(client):
    """Заголовки вошедшего админа: client.get(url, headers=admin_headers)."""
    return login(client, "admin", "admin123")


@pytest.fixture
def user_headers(client):
    """Заголовки вошедшего обычного пользователя."""
    return login(client, "user", "user123")
