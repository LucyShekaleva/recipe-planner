"""POST /api/auth/login."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "username, password",
    [
        ("user", "wrong"),       # неверный пароль
        ("nobody", "user123"),   # нет такого пользователя
        ("user", "USER123"),     # пароль чувствителен к регистру
        ("USER", "user123"),     # логин тоже
        ("user", "user123 "),    # лишний пробел — уже другой пароль
    ],
)
def test_wrong_credentials_return_401(client, username, password):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )

    assert response.status_code == 401
    body = api_schemas.Error.model_validate(response.json())
    # Один текст для всех случаев: по ответу не понять, есть ли такой логин
    assert body.detail == "Неверный логин или пароль"
