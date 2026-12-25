"""Разделы продуктов, как в магазине: «Овощи и грибы», «Молочное и яйца»…

Какой продукт в каком разделе — в data/product_sections.json. Порядок разделов —
примерно как идёшь по магазину. Продукта нет в файле (например, новый из
рецепта пользователя) — он в разделе «Другое», последнем.
"""

from app import db

SECTIONS_FILE = db.DATA_DIR / "product_sections.json"
OTHER = "Другое"


def load_sections():
    return db.read_json(SECTIONS_FILE)


def section_names():
    """Все разделы по порядку, «Другое» — последний."""
    return [item["section"] for item in load_sections()] + [OTHER]


def section_of(product):
    """Раздел продукта. Регистр и пробелы по краям не важны."""
    product = db.product_key(product)
    for item in load_sections():
        if product in item["products"]:
            return item["section"]
    return OTHER


def sort_key(product):
    """Для сортировки: сначала по разделам, внутри раздела — по алфавиту."""
    return section_names().index(section_of(product)), db.product_key(product)


def group(items, name=lambda item: item):
    """Раскладывает по разделам: [{"section", "items"}], пустых разделов нет.

    name — как из элемента получить название продукта (по умолчанию элемент — само название).
    """
    groups = {section: [] for section in section_names()}
    for item in sorted(items, key=lambda item: sort_key(name(item))):
        groups[section_of(name(item))].append(item)
    return [{"section": section, "items": found} for section, found in groups.items() if found]
