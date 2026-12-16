"""POST /api/auth/login."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "payload",
    [
        {},                                     # пустое тело
        {"username": "user"},                   # нет пароля
        {"password": "user123"},                # нет логина
        {"username": "", "password": "user123"},  # пустой логин
        {"username": "user", "password": ""},     # пустой пароль
        {"username": 123, "password": "user123"},  # логин не строка
    ],
)
def test_invalid_login_body_returns_422(client, payload):
    response = client.post("/api/auth/login", json=payload)

    assert response.status_code == 422
    api_schemas.ValidationError.model_validate(response.json())
