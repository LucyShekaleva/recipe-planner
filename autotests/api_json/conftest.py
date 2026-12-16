"""Фикстуры только для API-тестов (api_json)."""

import pytest

from autotests.api_json.actions.auth import login


@pytest.fixture
def admin_headers(client):
    """Заголовки вошедшего админа: client.get(url, headers=admin_headers)."""
    return login(client, "admin", "admin123")


@pytest.fixture
def user_headers(client):
    """Заголовки вошедшего обычного пользователя."""
    return login(client, "user", "user123")
