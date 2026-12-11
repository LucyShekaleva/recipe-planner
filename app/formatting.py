"""Как показывать числа на экране. Здесь ничего не считается, только оформляется."""

import math

BIG_UNITS = {"г": "кг", "мл": "л"}  # ТЗ 4.3: от 1000 г — кг, от 1000 мл — л


def round_half_up(value):
    """Обычное «школьное» округление: 2,5 -> 3 (встроенный round() дал бы 2)."""
    return math.floor(value + 0.5)


def format_amount(amount, unit):
    """Количество ингредиента для экрана: «400 г», «1,5 кг», «2 шт»."""
    if unit == "шт":
        return f"{round_half_up(amount)} шт"

    # Граммы и миллилитры — целые, но не меньше 1 (чтобы не было «соль — 0 г»)
    value = max(1, round_half_up(amount))
    if value >= 1000 and unit in BIG_UNITS:
        big = f"{value / 1000:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        return f"{big} {BIG_UNITS[unit]}"
    return f"{value} {unit}"


def servings_phrase(count):
    """«на 1 порцию», «на 2 порции», «на 5 порций», «на 21 порцию»."""
    if count % 10 == 1 and count % 100 != 11:
        word = "порцию"
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = "порции"
    else:
        word = "порций"
    return f"на {count} {word}"
