"""GET /api/me."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "headers",
    [
        {},                                         # нет заголовка
        {"Authorization": "Bearer not-a-real-token"},  # выдуманный токен
        {"Authorization": "Bearer "},               # пустой токен
        {"Authorization": "Basic dXNlcjp1c2VyMTIz"},  # другая схема (логин:пароль)
        {"Authorization": "not-a-real-token"},      # без слова Bearer
    ],
)
def test_me_without_valid_token_returns_401(client, headers):
    response = client.get("/api/me", headers=headers)

    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"
    api_schemas.Error.model_validate(response.json())
