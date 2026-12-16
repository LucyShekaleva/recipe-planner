"""GET /api/me."""

from autotests.api_json import api_schemas


def test_me_for_admin(client, admin_headers):
    me = api_schemas.User.model_validate(client.get("/api/me", headers=admin_headers).json())

    assert (me.username, me.role) == ("admin", "admin")
