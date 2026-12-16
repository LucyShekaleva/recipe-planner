"""GET /api/me."""

from autotests.api_json import api_schemas


def test_me_returns_current_user(client, user_headers):
    response = client.get("/api/me", headers=user_headers)

    assert response.status_code == 200
    me = api_schemas.User.model_validate(response.json())
    assert me.username == "user"
    assert me.role == "user"
