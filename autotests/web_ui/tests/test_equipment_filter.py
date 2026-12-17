"""Фильтр «Кухонная техника» на главной странице (ТЗ 5.2, критерий приёмки №2)."""

from app.recipes import EQUIPMENT
from autotests.web_ui.pages import HomePage


def test_filter_lists_all_equipment_from_spec(client):
    page = HomePage(client.get("/"))

    assert page.equipment_options == EQUIPMENT


def test_first_visit_shows_all_recipes_with_all_equipment_checked(client):
    page = HomePage(client.get("/"))

    assert page.checked_equipment == EQUIPMENT
    assert page.card_titles == ["Сырники", "Запечённый картофель", "Омлет"]  # сначала дешёвые
    assert page.empty_state is None


def test_no_oven_hides_oven_recipes(client):
    # Критерий №2: духовка не отмечена -> запечённого картофеля нет
    response = client.get("/", params={"filtered": 1, "equipment": ["плита"]})

    page = HomePage(response)
    assert page.card_titles == ["Сырники", "Омлет"]
    # Отмеченное остаётся отмеченным, снятое — снятым
    assert page.checked_equipment == ["плита"]


def test_nothing_checked_shows_empty_state(client):
    page = HomePage(client.get("/", params={"filtered": 1}))

    assert page.card_titles == []
    assert page.checked_equipment == []
    assert page.empty_state == "Ничего не нашлось"
