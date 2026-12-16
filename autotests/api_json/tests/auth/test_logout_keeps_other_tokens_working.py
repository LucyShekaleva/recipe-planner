"""POST /api/auth/logout."""

from autotests.api_json.actions.auth import login


def test_logout_keeps_other_tokens_working(client):
    phone = login(client, "user", "user123")    # вошли с телефона
    laptop = login(client, "user", "user123")   # и с ноутбука

    client.post("/api/auth/logout", headers=phone)

    assert client.get("/api/me", headers=phone).status_code == 401
    assert client.get("/api/me", headers=laptop).status_code == 200
