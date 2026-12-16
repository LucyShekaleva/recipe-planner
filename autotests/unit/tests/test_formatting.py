"""Юнит-тесты отображения количеств (ТЗ 4.3) и окончаний «порция»."""

import pytest

from app.formatting import format_amount, servings_phrase


@pytest.mark.parametrize(
    ("amount", "unit", "expected"),
    [
        (400, "г", "400 г"),
        (1.5, "г", "2 г"),          # округление «по-школьному», вверх от половины
        (1.4, "г", "1 г"),
        (0.3, "г", "1 г"),          # не меньше 1, чтобы не было «0 г»
        (1500, "г", "1,5 кг"),      # критерий №8
        (1000, "г", "1 кг"),
        (999.6, "г", "1 кг"),       # после округления стало 1000 -> уже кг
        (999.4, "г", "999 г"),
        (1200, "мл", "1,2 л"),
        (1250, "мл", "1,25 л"),
        (2, "шт", "2 шт"),
    ],
)
def test_format_amount(amount, unit, expected):
    assert format_amount(amount, unit) == expected


@pytest.mark.parametrize(
    ("count", "expected"),
    [
        (1, "на 1 порцию"),
        (2, "на 2 порции"),
        (4, "на 4 порции"),
        (5, "на 5 порций"),
        (11, "на 11 порций"),
        (12, "на 12 порций"),
        (14, "на 14 порций"),
        (20, "на 20 порций"),
        (21, "на 21 порцию"),
        (22, "на 22 порции"),
    ],
)
def test_servings_phrase(count, expected):
    assert servings_phrase(count) == expected
