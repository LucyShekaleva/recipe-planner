"""POST /api/auth/logout."""


def test_logout_without_token_returns_401(client):
    assert client.post("/api/auth/logout").status_code == 401
