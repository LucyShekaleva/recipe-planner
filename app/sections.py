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


def section_of(product, own=None):
    """Раздел продукта. Регистр и пробелы по краям не важны.

    own — разделы своих товаров пользователя: {"корм для кота": "Другое"}.
    """
    product = db.product_key(product)
    for item in load_sections():
        if product in item["products"]:
            return item["section"]
    return (own or {}).get(product, OTHER)


def sort_key(product, own=None):
    """Для сортировки: сначала по разделам, внутри раздела — по алфавиту."""
    return section_names().index(section_of(product, own)), db.product_key(product)


def group(items, name=lambda item: item):
    """Раскладывает по разделам: [{"section", "items"}], пустых разделов нет.

    name — как из элемента получить название продукта (по умолчанию элемент — само название).
    Если у элемента уже есть "section" (там учтены свои товары), берём его.
    """
    def section(item):
        known = item.get("section") if isinstance(item, dict) else None
        return known or section_of(name(item))

    groups = {title: [] for title in section_names()}
    for item in sorted(items, key=lambda item: db.product_key(name(item))):
        groups[section(item)].append(item)
    return [{"section": title, "items": found} for title, found in groups.items() if found]
