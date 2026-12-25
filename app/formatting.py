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


def format_rubles(value):
    """Сумма для экрана: целые рубли; «< 1 ₽», если меньше рубля (ТЗ 4.3)."""
    value = round(value, 6)  # убираем хвосты вроде 13.499999999999998
    if value == 0:
        return "0 ₽"
    if value < 1:
        return "< 1 ₽"
    return f"{round_half_up(value)} ₽"


def format_price(value):
    """Цена за кг, л или штуку: «52,02 ₽», «1120 ₽» — копейки видны, лишние нули нет."""
    if value is None:
        return "—"
    text = f"{value:.2f}".replace(".", ",")
    if text.endswith(",00"):
        text = text[:-3]
    return f"{text} ₽"


def percent_text(value):
    """«+21,7 %», «−3 %», «0 %» — для экрана."""
    if value is None:
        return "—"
    text = f"{abs(value):.1f}".rstrip("0").rstrip(".").replace(".", ",")
    sign = "+" if value > 0 else ("−" if value < 0 else "")
    return f"{sign}{text}%"


def price_anchor(product):
    """Якорь продукта на странице «Мои цены»: «фарш говяжий» -> «price-фарш-говяжий»."""
    return "price-" + product.strip().replace(" ", "-")


MONTHS = [
    "января", "февраля", "марта", "апреля", "мая", "июня",
    "июля", "августа", "сентября", "октября", "ноября", "декабря",
]
WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]


def format_day(day):
    """«21 декабря»."""
    return f"{day.day} {MONTHS[day.month - 1]}"


def format_weekday(day):
    """«Понедельник, 21 декабря»."""
    return f"{WEEKDAYS[day.weekday()].capitalize()}, {format_day(day)}"


def format_week(monday):
    """«21–27 декабря» или «29 декабря – 4 января»."""
    sunday = monday.fromordinal(monday.toordinal() + 6)
    if monday.month == sunday.month:
        return f"{monday.day}–{format_day(sunday)}"
    return f"{format_day(monday)} – {format_day(sunday)}"


def servings_phrase(count):
    """«на 1 порцию», «на 2 порции», «на 5 порций», «на 21 порцию»."""
    if count % 10 == 1 and count % 100 != 11:
        word = "порцию"
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = "порции"
    else:
        word = "порций"
    return f"на {count} {word}"
