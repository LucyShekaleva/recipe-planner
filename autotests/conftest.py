"""Общие настройки для всех тестов. pytest находит этот файл сам."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth, db
from app.main import app


# Три рецепта только для тестов. Новые рецепты в data/recipes.json тесты не сломают.
TEST_RECIPES_FILE = Path(__file__).parent / "common" / "data" / "seed_recipes.json"
# Цены для тестов: всё по 10 ₽. Обновление настоящих цен тесты не сломает.
TEST_PRICES_FILE = Path(__file__).parent / "common" / "data" / "test_prices.json"


@pytest.fixture(autouse=True)
def test_database(tmp_path, monkeypatch):
    """Каждый тест работает со своей новой базой во временной папке.

    autouse=True — фикстура включается для всех тестов сама.
    Настоящая база data/recipes.db тестами не трогается.
    """
    test_db_file = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_FILE", test_db_file)
    monkeypatch.setattr(db, "SEED_FILE", TEST_RECIPES_FILE)
    monkeypatch.setattr(db, "PRICES_FILE", TEST_PRICES_FILE)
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


