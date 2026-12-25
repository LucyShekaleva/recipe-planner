"""POST /api/auth/login."""

import pytest

from autotests.api_json import api_schemas


@pytest.mark.parametrize(
    "username, password",
    [("admin", "admin123"), ("user", "user123")],
)
def test_login_returns_token(client, username, password):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )

    assert response.status_code == 200
    token = api_schemas.Token.model_validate(response.json())
    assert token.token_type == "bearer"
