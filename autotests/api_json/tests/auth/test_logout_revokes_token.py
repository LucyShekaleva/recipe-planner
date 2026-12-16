"""POST /api/auth/logout."""


def test_logout_revokes_token(client, user_headers):
    response = client.post("/api/auth/logout", headers=user_headers)

    assert response.status_code == 204
    assert response.content == b""  # 204 — ответ без тела
    assert client.get("/api/me", headers=user_headers).status_code == 401
