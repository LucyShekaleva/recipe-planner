"""Вход по токену: POST /api/auth/login, GET /api/me, POST /api/auth/logout."""

from contextlib import closing

import pytest

from app import db
from autotests.api_json import api_schemas
from autotests.api_json.actions.auth import login

# ---------- POST /api/auth/login ----------


@pytest.mark.parametrize(
    "username, password, role",
    [("admin", "admin123", "admin"), ("user", "user123", "user")],
)
def test_login_returns_token(client, username, password, role):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )

    assert response.status_code == 200
    token = api_schemas.Token.model_validate(response.json())
    assert token.token_type == "bearer"


def test_each_login_gives_new_token(client):
    first = login(client, "user", "user123")
    second = login(client, "user", "user123")

    assert first != second


@pytest.mark.parametrize(
    "username, password",
    [
        ("user", "wrong"),       # неверный пароль
        ("nobody", "user123"),   # нет такого пользователя
        ("user", "USER123"),     # пароль чувствителен к регистру
        ("USER", "user123"),     # логин тоже
        ("user", "user123 "),    # лишний пробел — уже другой пароль
    ],
)
def test_wrong_credentials_return_401(client, username, password):
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )

    assert response.status_code == 401
    body = api_schemas.Error.model_validate(response.json())
    # Один текст для всех случаев: по ответу не понять, есть ли такой логин
    assert body.detail == "Неверный логин или пароль"


@pytest.mark.parametrize(
    "payload",
    [
        {},                                     # пустое тело
        {"username": "user"},                   # нет пароля
        {"password": "user123"},                # нет логина
        {"username": "", "password": "user123"},  # пустой логин
        {"username": "user", "password": ""},     # пустой пароль
        {"username": 123, "password": "user123"},  # логин не строка
    ],
)
def test_invalid_login_body_returns_422(client, payload):
    response = client.post("/api/auth/login", json=payload)

    assert response.status_code == 422
    api_schemas.ValidationError.model_validate(response.json())


def test_login_with_get_method_is_not_allowed(client):
    response = client.get("/api/auth/login")

    assert response.status_code == 405  # Method Not Allowed: ручка есть, но только POST


# ---------- GET /api/me ----------


def test_me_returns_current_user(client, user_headers):
    response = client.get("/api/me", headers=user_headers)

    assert response.status_code == 200
    me = api_schemas.User.model_validate(response.json())
    assert me.username == "user"
    assert me.role == "user"


def test_me_for_admin(client, admin_headers):
    me = api_schemas.User.model_validate(client.get("/api/me", headers=admin_headers).json())

    assert (me.username, me.role) == ("admin", "admin")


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


# ---------- POST /api/auth/logout ----------


def test_logout_revokes_token(client, user_headers):
    response = client.post("/api/auth/logout", headers=user_headers)

    assert response.status_code == 204
    assert response.content == b""  # 204 — ответ без тела
    assert client.get("/api/me", headers=user_headers).status_code == 401


def test_logout_keeps_other_tokens_working(client):
    phone = login(client, "user", "user123")    # вошли с телефона
    laptop = login(client, "user", "user123")   # и с ноутбука

    client.post("/api/auth/logout", headers=phone)

    assert client.get("/api/me", headers=phone).status_code == 401
    assert client.get("/api/me", headers=laptop).status_code == 200


def test_logout_without_token_returns_401(client):
    assert client.post("/api/auth/logout").status_code == 401


# ---------- Хранение паролей ----------


def test_passwords_are_not_stored_in_plain_text(client):
    client.get("/api/recipes")  # первый запрос создаёт базу с пользователями

    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT username, password_hash FROM users").fetchall()

    passwords = {user["username"]: user["password"] for user in db.SEED_USERS}
    for row in rows:
        assert passwords[row["username"]] not in row["password_hash"]
        assert row["password_hash"].startswith("pbkdf2_sha256$")
