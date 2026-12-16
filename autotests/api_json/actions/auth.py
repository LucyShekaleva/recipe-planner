"""Действия авторизации для API-тестов."""


def login(client, username, password):
    """Входит и возвращает заголовки с токеном для следующих запросов."""
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
