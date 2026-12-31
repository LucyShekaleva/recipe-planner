from enum import StrEnum


class Meal(StrEnum):
    """Приём пищи"""

    BREAKFAST = "завтрак"
    LUNCH = "обед"
    DINNER = "ужин"
    SNACK = "перекус"


class Diet(StrEnum):
    """Тип питания"""

    BASE = "базовое"
    VEGETARIAN = "вегетарианское"
    VEGAN = "веган"


class Sort(StrEnum):
    """Сортировка рецептов"""

    ID = "id"
    COST = "cost"


class Equipment(StrEnum):
    """Кухонное оборудование"""

    STOVE = "плита"
    OVEN = "духовка"
    MICROWAVE = "микроволновка"
    BLENDER = "блендер"
    MIXER = "миксер"
    MULTICOOKER = "мультиварка"
    GRILL = "гриль"
    STEAMER = "пароварка"


class Allergy(StrEnum):
    """Аллергии на продукты"""

    MILK = "молоко"
    EGGS = "яйца"
    GLUTEN = "глютен"
    NUTS = "орехи"
    PEANUTS = "арахис"
    FISH = "рыба"
    SEAFOOD = "морепродукты"
    SOY = "соя"
    SESAME = "кунжут"
    HONEY = "мёд"
    CITRUS = "цитрусовые"
