"""POST /api/auth/login."""


def test_login_with_get_method_is_not_allowed(client):
    response = client.get("/api/auth/login")

    assert response.status_code == 405  # Method Not Allowed: ручка есть, но только POST
