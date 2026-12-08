"""Общие настройки для всех тестов. pytest находит этот файл сам."""

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import app

# Фикстуры из других файлов: pytest ищет фикстуры только в conftest.py,
# поэтому импортируем их сюда — так они доступны всем тестам.
from autotests.main_api.fixtures.recipes import user_recipe  # noqa: F401


@pytest.fixture(autouse=True)
def test_database(tmp_path, monkeypatch):
    """Каждый тест работает со своей новой базой во временной папке.

    autouse=True — фикстура включается для всех тестов сама.
    Настоящая база data/recipes.db тестами не трогается.
    """
    test_db_file = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_FILE", test_db_file)
    return test_db_file


@pytest.fixture(autouse=True)
def fast_password_hashing(monkeypatch):
    """В тестах хешируем пароли быстро: 1 000 повторов вместо 200 000.

    Надёжность хеша тестам не важна, а каждый тест создаёт свою базу
    с пользователями — с полной стойкостью все тесты шли бы в 4 раза дольше.
    """
    monkeypatch.setattr(auth, "PASSWORD_ITERATIONS", 1_000)


@pytest.fixture
def client():
    return TestClient(app)


def login(client, username, password):
    """Входит и возвращает заголовки с токеном для следующих запросов."""
    response = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def admin_headers(client):
    """Заголовки вошедшего админа: client.get(url, headers=admin_headers)."""
    return login(client, "admin", "admin123")


@pytest.fixture
def user_headers(client):
    """Заголовки вошедшего обычного пользователя."""
    return login(client, "user", "user123")
