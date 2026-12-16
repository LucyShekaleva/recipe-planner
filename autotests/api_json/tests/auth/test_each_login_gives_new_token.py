"""POST /api/auth/login."""

from autotests.api_json.actions.auth import login


def test_each_login_gives_new_token(client):
    first = login(client, "user", "user123")
    second = login(client, "user", "user123")

    assert first != second
