"""Общие настройки для всех тестов. pytest находит этот файл сам."""

import pytest

from app import db


@pytest.fixture(autouse=True)
def test_database(tmp_path, monkeypatch):
    """Каждый тест работает со своей новой базой во временной папке.

    autouse=True — фикстура включается для всех тестов сама.
    Настоящая база data/recipes.db тестами не трогается.
    """
    test_db_file = tmp_path / "test.db"
    monkeypatch.setattr(db, "DB_FILE", test_db_file)
    return test_db_file
