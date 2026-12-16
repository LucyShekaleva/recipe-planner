"""Объекты страниц (Page Object) для HTML-тестов.

Здесь собрано знание о том, где на странице что лежит.
Тесты пишут page.ingredients, а не ищут элементы сами:
поменяется вёрстка — правим только этот файл, а не все тесты.

Элементы ищем по атрибуту data-testid — он нужен только тестам,
поэтому не поменяется, когда дизайнер переделает классы и оформление.
"""

from bs4 import BeautifulSoup


def clean(text):
    """Убирает лишние пробелы и переносы строк: «  10 мин\\n  · » -> «10 мин ·»."""
    return " ".join(text.split())


class Page:
    def __init__(self, response):
        self.response = response
        # html.parser встроен в Python, ставить ничего не нужно
        self.soup = BeautifulSoup(response.text, "html.parser")

    def find(self, testid):
        """Один элемент по data-testid; None, если его нет."""
        return self.soup.select_one(f'[data-testid="{testid}"]')

    def find_all(self, testid):
        return self.soup.select(f'[data-testid="{testid}"]')

    def text(self, testid):
        """Текст элемента без лишних пробелов; None, если элемента нет."""
        element = self.find(testid)
        return None if element is None else clean(element.get_text())

    @property
    def title(self):
        """Заголовок вкладки браузера — <title>."""
        return clean(self.soup.title.get_text())

    @property
    def heading(self):
        """Главный заголовок страницы — <h1>."""
        return clean(self.soup.h1.get_text())


class HomePage(Page):
    """Главная: фильтр техники и карточки рецептов."""

    @property
    def cards(self):
        """Карточки рецептов по порядку: название, ссылка, «N мин · N ккал»."""
        return [
            {
                "title": clean(card.a.get_text()),
                "link": card.a["href"],
                "meta": clean(card.select_one('[data-testid="recipe-card-meta"]').get_text()),
            }
            for card in self.find_all("recipe-card")
        ]

    @property
    def card_titles(self):
        return [card["title"] for card in self.cards]

    @property
    def equipment_options(self):
        """Вся техника в фильтре, по порядку."""
        return [box["value"] for box in self.soup.select('input[name="equipment"]')]

    @property
    def checked_equipment(self):
        """Отмеченная техника."""
        return [box["value"] for box in self.soup.select('input[name="equipment"][checked]')]

    @property
    def empty_state(self):
        """Текст «Ничего не нашлось» или None, если рецепты есть."""
        return self.text("empty-state")


class RecipePage(Page):
    """Страница рецепта."""

    @property
    def meta(self):
        return self.text("recipe-meta")

    @property
    def servings_input(self):
        """Поле «Порций»: значение и границы."""
        field = self.find("servings-form").select_one('input[name="servings"]')
        return {"value": field["value"], "min": field["min"], "max": field["max"]}

    @property
    def ingredients_title(self):
        return self.text("ingredients-title")

    @property
    def ingredients(self):
        """Пункты списка ингредиентов: ["яйца — 3 шт", ...]."""
        return [clean(item.get_text()) for item in self.find("ingredients").find_all("li")]

    @property
    def equipment(self):
        return self.text("equipment")

    @property
    def steps(self):
        return [clean(item.get_text()) for item in self.find("steps").find_all("li")]

    @property
    def photo(self):
        """Фото рецепта: адрес и подпись; None, если фото нет."""
        image = self.find("recipe-photo")
        return None if image is None else {"src": image["src"], "alt": image["alt"]}

    @property
    def back_link(self):
        return self.find("back-link")["href"]
