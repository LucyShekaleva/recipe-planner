"""Схемы JSON-ответов API (Pydantic).

FastAPI по ним проверяет и собирает ответ и показывает их в Swagger (/docs).
"""

import datetime
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.profiles import (
    ALLERGIES,
    BUDGET_PERIODS,
    GOALS,
    MAX_BUDGET,
    MAX_CALORIES,
    MIN_CALORIES,
    PROFILE_DIETS,
    calories_error,
)
from app.recipes import COOKING_METHODS, DIETS, EQUIPMENT, MEALS


class RecipeCard(BaseModel):
    """Рецепт в списке: только то, что нужно для карточки."""

    id: int = Field(examples=[1])
    title: str = Field(examples=["Омлет"])
    ready_in_minutes: int = Field(description="Время приготовления, мин", examples=[10])
    calories_per_serving: int = Field(description="ккал на порцию", examples=[220])
    equipment: list[str] = Field(examples=[["плита"]])
    diets: list[str] = Field(examples=[["вегетарианское"]])
    cost_per_serving: float = Field(description="Стоимость порции, ₽ (при готовке на 2 порции)", examples=[22.63])
    unknown_prices: list[str] = Field(
        description="Продукты без цены: стоимость посчитана без них, на экране — «от N ₽»",
        examples=[["чечевица"]],
    )
    missing: list[str] = Field(description="Чего не хватает; заполняется, если передан have", examples=[["молоко"]])
    missing_cost: float = Field(description="Сколько стоит недостающее на 2 порции, ₽", examples=[10.11])


class RecipeList(BaseModel):
    """Ответ GET /api/recipes."""

    total: int = Field(description="Сколько рецептов в списке", examples=[3])
    items: list[RecipeCard]


class Ingredient(BaseModel):
    name: str = Field(examples=["молоко"])
    amount: float = Field(description="Количество на выбранное число порций", examples=[100])
    unit: Literal["г", "мл", "шт"]
    cost: float | None = Field(
        description="Стоимость этого количества, ₽; null — цена неизвестна", examples=[10.11]
    )


class RecipeDetail(BaseModel):
    """Ответ GET /api/recipes/{id}: рецепт, пересчитанный на servings порций."""

    id: int
    title: str
    author: str = Field(description="Логин того, кто создал рецепт", examples=["admin"])
    photo_url: str | None = Field(description="Адрес фото; null — фото нет", examples=["/api/recipes/1/photo"])
    servings: int = Field(description="На сколько порций пересчитаны ингредиенты", examples=[2])
    source_servings: int = Field(description="На сколько порций рецепт в источнике", examples=[4])
    ready_in_minutes: int
    calories_per_serving: int
    sugar_per_serving_g: int
    calories_per_100g: int
    calculated_fields: list[str] = Field(
        description="Какие из трёх полей выше посчитаны по продуктам, а не указаны автором",
        examples=[["calories_per_serving"]],
    )
    unknown_calories: list[str] = Field(
        description="Продукты, не вошедшие в расчёт калорий: на экране — «от N ккал»", examples=[[]]
    )
    protein_g: float = Field(description="Белки на порцию, г; считаются по продуктам", examples=[9.7])
    fat_g: float = Field(description="Жиры на порцию, г", examples=[8.1])
    carbs_g: float = Field(description="Углеводы на порцию без клетчатки, г", examples=[3.1])
    unknown_macros: list[str] = Field(
        description="Продукты, для которых белки, жиры и углеводы не посчитать: на деле их больше",
        examples=[[]],
    )
    cost: float = Field(description="Стоимость блюда на servings порций, ₽", examples=[45.25])
    cost_per_serving: float = Field(description="Стоимость одной порции, ₽", examples=[22.63])
    unknown_prices: list[str] = Field(
        description="Продукты без цены: стоимость посчитана без них, на экране — «от N ₽»",
        examples=[["чечевица"]],
    )
    ingredients: list[Ingredient]
    steps: list[str]
    equipment: list[str]
    cooking_methods: list[str]
    diets: list[str]
    meals: list[str] = Field(description="Когда едят; пусто — обед и ужин", examples=[["завтрак"]])


class ErrorResponse(BaseModel):
    """Ответ с ошибкой, например 404."""

    detail: str = Field(examples=["Рецепт не найден"])


# ---------- Вход ----------


class LoginRequest(BaseModel):
    """Тело запроса POST /api/auth/login."""

    username: str = Field(min_length=1, examples=["user"])
    password: str = Field(min_length=1, examples=["user123"])


# Правила для логина и пароля: одни и те же при регистрации и при изменении профиля.
Username = Annotated[
    str,
    Field(
        min_length=3,
        max_length=30,
        pattern=r"^[A-Za-z0-9_]+$",
        description="Латинские буквы, цифры и _",
        examples=["new_user"],
    ),
]
Password = Annotated[str, Field(min_length=8, max_length=128, examples=["secret123"])]


class RegisterRequest(BaseModel):
    """Тело запроса POST /api/auth/register. Неизвестное поле — ошибка 422."""

    model_config = ConfigDict(extra="forbid")

    username: Username
    password: Password


class UserUpdate(BaseModel):
    """Тело запроса PATCH /api/me: только те поля, которые нужно поменять."""

    model_config = ConfigDict(extra="forbid")

    # None — поле не прислали. Прислать null нельзя: тип — строка, будет 422.
    username: Username = None
    new_password: Password = None
    current_password: str = Field(
        default=None,
        min_length=1,
        description="Нужен только для смены пароля",
        examples=["old_secret123"],
    )

    @model_validator(mode="after")
    def check_fields(self):
        if self.username is None and self.new_password is None:
            raise ValueError("Нечего менять: передайте username или new_password")
        if self.new_password is not None and self.current_password is None:
            raise ValueError("Для смены пароля нужен current_password")
        return self


class Token(BaseModel):
    """Ответ на успешный вход."""

    access_token: str = Field(description="Передавайте в заголовке Authorization: Bearer <токен>")
    token_type: Literal["bearer"] = "bearer"


class User(BaseModel):
    """Ответ GET и PATCH /api/me и регистрации. Хеша пароля здесь нет и быть не должно."""

    id: int = Field(examples=[2])
    username: str = Field(examples=["user"])


# ---------- Создание и изменение рецепта (тело POST и PUT) ----------

# Строка без пробелов по краям: «  Омлет » -> «Омлет»; после этого не пустая.
def text(max_length):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=max_length)]


class IngredientIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: text(50) = Field(examples=["яйца"])
    amount: float = Field(gt=0, le=100_000, description="Количество на servings порций", examples=[3])
    unit: Literal["г", "мл", "шт"]


class RecipeIn(BaseModel):
    """Рецепт, который присылает клиент. Неизвестное поле — ошибка 422."""

    model_config = ConfigDict(extra="forbid")

    title: text(100) = Field(examples=["Гречка с грибами"])
    servings: int = Field(ge=1, le=20, description="На сколько порций рецепт", examples=[3])
    ready_in_minutes: int = Field(ge=1, le=1440, examples=[30])
    # Не прислали или null — посчитаем по составу (app/nutrition.py)
    calories_per_serving: int | None = Field(
        default=None, ge=1, le=5000, description="Не указано — посчитаем по продуктам", examples=[310]
    )
    sugar_per_serving_g: int | None = Field(
        default=None, ge=0, le=500, description="Не указано — посчитаем по продуктам", examples=[2]
    )
    calories_per_100g: int | None = Field(
        default=None, ge=1, le=900, description="Не указано — посчитаем по продуктам", examples=[120]
    )
    ingredients: list[IngredientIn] = Field(min_length=1, max_length=50)
    steps: list[text(500)] = Field(min_length=1, max_length=50, examples=[["Сварить гречку."]])
    equipment: list[Literal[tuple(EQUIPMENT)]] = Field(default=[], examples=[["плита"]])
    cooking_methods: list[Literal[tuple(COOKING_METHODS)]] = Field(default=[], examples=[[]])
    diets: list[Literal[tuple(DIETS)]] = Field(default=[], examples=[["веган"]])
    meals: list[Literal[tuple(MEALS)]] = Field(default=[], examples=[["обед", "ужин"]])


# ---------- Фото ----------


class PhotoInfo(BaseModel):
    """Ответ на загрузку фото."""

    recipe_id: int = Field(examples=[1])
    url: str = Field(description="Адрес, по которому фото можно получить", examples=["/api/recipes/1/photo"])
    content_type: Literal["image/jpeg", "image/png"] = Field(description="Формат по содержимому файла")
    size_bytes: int = Field(examples=[48213])
    width: int = Field(description="Ширина, пикселей", examples=[800])
    height: int = Field(description="Высота, пикселей", examples=[600])


# ---------- Продукты ----------


class Product(BaseModel):
    """Продукт и его цена."""

    product: str = Field(examples=["картофель"])
    section: str = Field(description="Раздел, как в магазине", examples=["Овощи и грибы"])
    price: float | None = Field(description="Цена за unit, ₽; null — неизвестна", examples=[52.02])
    unit: Literal["кг", "л", "шт"] | None
    piece_weight_g: float | None = Field(
        description="Сколько весит штука; null — не указано", examples=[150]
    )
    price_date: date | None
    source: Literal["Росстат", "неизвестна"] = Field(examples=["Росстат"])
    change_month_percent: float | None = Field(
        description="На сколько процентов цена выше, чем месяц назад; null — истории нет", examples=[3.3]
    )
    change_year_percent: float | None = Field(
        description="На сколько процентов цена выше, чем год назад; null — истории нет", examples=[21.7]
    )


class ProductList(BaseModel):
    """Ответ GET /api/products."""

    total: int = Field(description="Сколько продуктов в списке", examples=[47])
    items: list[Product]


class ProductSection(BaseModel):
    section: str = Field(examples=["Овощи и грибы"])
    products_count: int = Field(description="Сколько в разделе продуктов из рецептов", examples=[13])


class ProductSectionList(BaseModel):
    """Ответ GET /api/product-sections: разделы в том порядке, как идёшь по магазину."""

    total: int = Field(examples=[10])
    items: list[ProductSection]


# ---------- Настройки ----------


Calories = Annotated[int, Field(ge=MIN_CALORIES, le=MAX_CALORIES)]


class Settings(BaseModel):
    """Настройки: ответ GET и тело PUT /api/me/settings. В PUT нужны все поля."""

    model_config = ConfigDict(extra="forbid")

    diet: Literal[tuple(PROFILE_DIETS)] = Field(examples=["базовое"])
    allergies: list[Literal[tuple(ALLERGIES)]] = Field(examples=[["орехи"]])
    products: list[str] = Field(description="Продукты, которые есть всегда", examples=[["соль", "сахар"]])
    budget_amount: Annotated[int, Field(ge=1, le=MAX_BUDGET)] | None = Field(
        description="Бюджет на еду, ₽; null — не задан", examples=[7000]
    )
    budget_period: Literal[tuple(BUDGET_PERIODS)] = Field(examples=["неделя"])
    goal: Literal[tuple(GOALS)] | None = Field(
        description="Цель; null — не выбрана", examples=["худею"]
    )
    calories_min: Calories | None = Field(
        description="Калорий на день не меньше; null — не задано", examples=[1500]
    )
    calories_max: Calories | None = Field(
        description="Калорий на день не больше; null — не задано", examples=[1800]
    )

    @model_validator(mode="after")
    def check_calories(self):
        error = calories_error(self.calories_min, self.calories_max)
        if error:
            raise ValueError(error)
        return self


# ---------- Траты и бюджет ----------

Servings = Annotated[int, Field(ge=1, le=20, description="Число порций, от 1 до 20", examples=[2])]


class CookedDishIn(BaseModel):
    """Тело запроса POST /api/cooked-dishes."""

    model_config = ConfigDict(extra="forbid")

    recipe_id: int = Field(examples=[1])
    servings: Servings


class CookedDish(BaseModel):
    """Приготовленное блюдо. Название и стоимость — какими были в тот день."""

    id: int = Field(examples=[1])
    recipe_id: int | None = Field(description="null — рецепт потом удалили", examples=[1])
    title: str = Field(examples=["Омлет"])
    servings: int = Field(examples=[2])
    cost: float = Field(description="Стоимость всего блюда, ₽", examples=[45.26])
    cooked_on: date


class CookedDishList(BaseModel):
    """Ответ GET /api/cooked-dishes."""

    total: int = Field(description="Сколько записей в ответе, не больше 50", examples=[1])
    items: list[CookedDish]


class Budget(BaseModel):
    """Бюджет за период в целых рублях."""

    period: Literal[tuple(BUDGET_PERIODS)] = Field(examples=["неделя"])
    total: int | None = Field(description="null — бюджет не задан", examples=[7000])
    spent: int = Field(description="Потрачено с начала периода", examples=[200])
    left: int | None = Field(
        description="Осталось; меньше нуля — перерасход; null — бюджет не задан", examples=[6800]
    )


# ---------- Список покупок ----------


class ShoppingRecipeIn(BaseModel):
    """Тело запроса PUT /api/shopping-list/recipes/{recipe_id}."""

    model_config = ConfigDict(extra="forbid")

    servings: Servings


class BoughtIn(BaseModel):
    """Тело запроса PUT /api/shopping-list/bought: всё, что уже куплено."""

    model_config = ConfigDict(extra="forbid")

    products: list[str] = Field(examples=[["яйца"]])


class ShoppingRecipe(BaseModel):
    id: int = Field(description="Номер рецепта", examples=[1])
    title: str = Field(examples=["Омлет"])
    servings: int = Field(examples=[2])


class ProductAmount(BaseModel):
    amount: float = Field(examples=[3])
    unit: Literal["г", "мл", "шт"] = Field(examples=["шт"])


class ShoppingProduct(BaseModel):
    product: str = Field(examples=["яйца"])
    section: str = Field(description="Раздел, как в магазине", examples=["Молочное и яйца"])
    amounts: list[ProductAmount] = Field(
        description="Обычно одно; несколько — если единицы в рецептах разные"
    )
    cost: float | None = Field(
        description="Стоимость этого количества, ₽; null — цена неизвестна", examples=[35.1]
    )
    bought: bool = Field(examples=[False])


class ShoppingList(BaseModel):
    """Ответ GET /api/shopping-list."""

    recipes: list[ShoppingRecipe]
    products: list[ShoppingProduct]
    at_home: list[str] = Field(description="Нужны, но есть всегда: покупать не надо", examples=[["соль"]])
    total_cost: float = Field(description="Стоимость всех продуктов, ₽", examples=[45.21])
    left_cost: float = Field(description="Стоимость того, что ещё не куплено, ₽", examples=[10.11])
    unknown_prices: list[str] = Field(
        description="Продукты без цены: в суммы не входят", examples=[["чечевица"]]
    )


# ---------- Меню на неделю ----------


class MenuIn(BaseModel):
    """Тело запроса POST /api/menu."""

    model_config = ConfigDict(extra="forbid")

    servings: int = Field(ge=1, le=10, description="На сколько человек", examples=[2])
    week: date | None = Field(
        default=None,
        description="Понедельник текущей или следующей недели; не указан — текущая",
        examples=["2026-12-21"],
    )


class MenuRecipe(BaseModel):
    id: int | None = Field(description="null — рецепт удалили (в прошлых неделях)", examples=[1])
    title: str = Field(examples=["Омлет"])
    cost: float = Field(description="Стоимость блюда на всех, ₽", examples=[45.26])
    calories_per_serving: int = Field(examples=[220])
    unknown_prices: list[str] = Field(
        default=[], description="Продукты без цены: стоимость блюда посчитана без них"
    )
    fits_profile: bool | None = Field(
        description="false — настройки или рецепт поменялись, блюдо стоит заменить;"
        " null — прошлая неделя, её не меняют"
    )


class MenuDish(BaseModel):
    meal: str = Field(description="завтрак, обед, ужин или перекус 1…3", examples=["завтрак"])
    recipe: MenuRecipe | None = Field(description="null — подходящего рецепта нет")
    cooked: bool = Field(description="Отмечено «Готово»: блюдо записано в траты", examples=[False])
    can_cook: bool = Field(
        description="Можно отметить «Готово»: блюдо есть, ещё не отмечено и день уже наступил",
        examples=[True],
    )


class MenuDay(BaseModel):
    day: int = Field(description="От 1 (понедельник) до 7", examples=[1])
    date: datetime.date = Field(examples=["2026-12-21"])  # не date: имя поля закрыло бы тип
    dishes: list[MenuDish]
    cost: float = Field(description="Стоимость всех блюд за день, ₽", examples=[280.5])
    calories_per_person: int = Field(examples=[900])
    calories_check: Literal["ниже", "в рамках", "выше"] | None = Field(
        description="Где калории дня относительно рамок из профиля; null — рамки не заданы",
        examples=["в рамках"],
    )


class Menu(BaseModel):
    """Меню на неделю."""

    week: date = Field(description="Понедельник недели", examples=["2026-12-21"])
    editable: bool = Field(
        description="true — текущая или следующая неделя, меню можно менять; false — прошлая"
    )
    servings: int = Field(description="На сколько человек", examples=[2])
    days: list[MenuDay]
    total_cost: float = Field(description="Стоимость всего меню, ₽", examples=[1990.4])
    week_budget: int | None = Field(
        description="Бюджет на неделю, ₽; null — не задан", examples=[3000]
    )
    left: int | None = Field(description="Останется; меньше нуля — не хватает", examples=[1010])
    unknown_prices: list[str] = Field(
        description="Продукты без цены во всём меню: total_cost и left посчитаны без них",
        examples=[["чечевица"]],
    )
    unknown_price_dishes: int = Field(
        description="Сколько блюд в меню с неполной стоимостью", examples=[3]
    )
    calories_min: int | None = Field(description="Калорий на день не меньше; null — не задано", examples=[1500])
    calories_max: int | None = Field(description="Калорий на день не больше; null — не задано", examples=[1800])


class MenuSummary(BaseModel):
    """Неделя в истории меню."""

    week: date = Field(description="Понедельник недели", examples=["2026-12-21"])
    editable: bool = Field(description="true — текущая или следующая неделя")
    servings: int = Field(description="На сколько человек", examples=[2])
    total_cost: float = Field(description="Стоимость плана, ₽", examples=[1990.4])
    week_budget: int | None = Field(description="Бюджет на неделю, ₽; null — не задан", examples=[3000])
    left: int | None = Field(description="Останется; меньше нуля — не хватает", examples=[1010])


class MenuList(BaseModel):
    total: int = Field(examples=[1])
    items: list[MenuSummary]


# ---------- Свои цены ----------


class OwnPriceIn(BaseModel):
    """Тело PUT /api/me/prices/{product}."""

    model_config = ConfigDict(extra="forbid")

    price: float = Field(gt=0, le=100_000, description="₽ за unit", examples=[120])
    unit: Literal["кг", "л", "шт"] = Field(examples=["кг"])
    piece_weight_g: float | None = Field(
        default=None, gt=0, le=10_000,
        description="Сколько весит штука, г; только если unit — шт", examples=[None],
    )


class OwnPrice(BaseModel):
    product: str = Field(examples=["чечевица"])
    section: str = Field(examples=["Крупы и макароны"])
    price: float = Field(description="₽ за unit", examples=[120])
    unit: Literal["кг", "л", "шт"]
    piece_weight_g: float | None = Field(examples=[None])
    price_date: date
    source: Literal["введена", "покупка"] = Field(
        description="введена — вручную, покупка — из последней покупки", examples=["введена"]
    )


class OwnPriceList(BaseModel):
    """Ответ GET /api/me/prices."""

    total: int = Field(examples=[1])
    items: list[OwnPrice]


class UnknownPriceProduct(BaseModel):
    product: str = Field(examples=["чечевица"])
    section: str = Field(examples=["Крупы и макароны"])
    unit: Literal["кг", "л", "шт"] = Field(
        description="За что удобнее ввести цену: так продукт указан в рецептах", examples=["кг"]
    )


class UnknownPriceList(BaseModel):
    """Ответ GET /api/me/prices/unknown."""

    total: int = Field(examples=[20])
    items: list[UnknownPriceProduct]


# ---------- Свои товары ----------

OwnProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class OwnProductUpdate(BaseModel):
    """Тело PUT /api/me/products/{product}."""

    model_config = ConfigDict(extra="forbid")

    section: str = Field(description="Раздел из GET /api/product-sections", examples=["Другое"])
    kcal_per_100g: float | None = Field(
        default=None, ge=0, le=900, description="Для калорий своих рецептов; можно не указывать", examples=[120]
    )
    protein_per_100g: float | None = Field(default=None, ge=0, le=100, description="Белки, г", examples=[5])
    fat_per_100g: float | None = Field(default=None, ge=0, le=100, description="Жиры, г", examples=[4])
    carbs_per_100g: float | None = Field(default=None, ge=0, le=100, description="Углеводы, г", examples=[16])
    piece_weight_g: float | None = Field(
        default=None, gt=0, le=10_000, description="Вес штуки или упаковки", examples=[400]
    )

    def facts(self):
        """Калории, БЖУ и вес — как их ждёт app/own_products.py."""
        return self.model_dump(exclude={"section", "product"})


class OwnProductIn(OwnProductUpdate):
    """Тело POST /api/me/products."""

    product: OwnProductName = Field(description="Регистр не важен", examples=["корм для кота"])


class OwnProduct(BaseModel):
    product: str = Field(examples=["корм для кота"])
    section: str = Field(examples=["Другое"])
    kcal_per_100g: float | None = Field(description="null — не указано", examples=[120])
    protein_per_100g: float | None = Field(description="null — не указано", examples=[5])
    fat_per_100g: float | None = Field(description="null — не указано", examples=[4])
    carbs_per_100g: float | None = Field(description="null — не указано", examples=[16])
    piece_weight_g: float | None = Field(description="null — не указано", examples=[400])


class OwnProductList(BaseModel):
    """Ответ GET /api/me/products."""

    total: int = Field(examples=[1])
    items: list[OwnProduct]


# ---------- Фактические покупки ----------


class PurchaseIn(BaseModel):
    """Тело POST /api/purchases и PUT /api/purchases/{id}."""

    model_config = ConfigDict(extra="forbid")

    bought_on: date | None = Field(
        default=None, description="Дата покупки; не указана — сегодня. Будущая — 422",
        examples=["2026-12-25"],
    )
    product: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)] = Field(
        description="Продукт; можно и не из рецептов. Регистр не важен", examples=["картофель"]
    )
    amount: float = Field(gt=0, le=100_000, description="Сколько купили", examples=[2])
    unit: Literal["г", "кг", "мл", "л", "шт"] = Field(examples=["кг"])
    paid: float = Field(gt=0, le=1_000_000, description="Сколько заплатили за всё, ₽", examples=[130])


class Purchase(BaseModel):
    id: int = Field(examples=[1])
    bought_on: date = Field(examples=["2026-12-25"])
    product: str = Field(examples=["картофель"])
    section: str = Field(examples=["Овощи и грибы"])
    amount: float = Field(examples=[2])
    unit: Literal["г", "кг", "мл", "л", "шт"]
    paid: float = Field(description="₽ за всю покупку", examples=[130])
    unit_price: float = Field(description="Цена за price_unit, ₽", examples=[65])
    price_unit: Literal["кг", "л", "шт"] = Field(examples=["кг"])
    common_price: float | None = Field(
        description="Цена Росстата за price_unit; null — её нет или не перевести в эту единицу",
        examples=[60],
    )
    difference_percent: int | None = Field(
        description="На сколько процентов дороже общей цены; меньше нуля — дешевле", examples=[8]
    )


class PurchaseList(BaseModel):
    """Ответ GET /api/purchases."""

    total: int = Field(examples=[1])
    items: list[Purchase]


# ---------- Аналитика бюджета (ТЗ 4.13) ----------

class AnalyticsPeriod(BaseModel):
    """Одна неделя или один месяц. Суммы — в целых рублях."""

    start: date = Field(description="Первый день: понедельник или 1-е число", examples=["2026-12-21"])
    end: date = Field(description="Последний день", examples=["2026-12-27"])
    label: str = Field(description="Короткая подпись для графика", examples=["21.12"])
    title: str = Field(description="Название для таблицы", examples=["21–27 декабря"])
    current: bool = Field(description="Период ещё идёт", examples=[True])
    plan: int = Field(description="Стоимость меню на эти дни", examples=[1450])
    cooked: int = Field(description="Приготовлено (кнопка «Приготовила»)", examples=[980])
    bought: int = Field(description="Куплено (Мои покупки)", examples=[1630])
    budget: int | None = Field(
        description="Бюджет; у прошлой недели — тот, с которым составляли её меню. null — не задан",
        examples=[1500],
    )
    fact: int | None = Field(description="С чем сравниваем бюджет: куплено, а без покупок — приготовлено", examples=[1630])
    fact_source: Literal["куплено", "приготовлено"] | None = Field(examples=["куплено"])
    deviation: int | None = Field(description="fact − budget; больше нуля — бюджет превышен", examples=[130])
    deviation_percent: int | None = Field(description="Отклонение в процентах от бюджета", examples=[9])


class AnalyticsHint(BaseModel):
    kind: Literal["бюджет мал", "бюджет велик", "дороже обычного", "калорий много", "калорий мало"]
    text: str = Field(examples=["Последний месяц вы тратите в среднем на 250 ₽ в неделю больше бюджета. Увеличьте бюджет или выбирайте блюда подешевле."])


class PricierProduct(BaseModel):
    product: str = Field(examples=["картофель"])
    unit_price: float = Field(description="Цена в покупке за price_unit", examples=[65])
    common_price: float = Field(description="Цена Росстата в той же единице", examples=[52.02])
    price_unit: Literal["кг", "л", "шт"] = Field(examples=["кг"])
    difference_percent: int = Field(examples=[25])


class TopProduct(BaseModel):
    product: str = Field(examples=["говядина"])
    paid: int = Field(description="Потрачено за период, ₽", examples=[1200])
    purchases: int = Field(description="Сколько раз покупали", examples=[2])
    share_percent: int = Field(description="Доля от всех покупок за период", examples=[31])


class CalorieDays(BaseModel):
    """Дни меню относительно рамок калорий из профиля."""

    goal: Literal["худею", "держу вес", "набираю"] | None = Field(examples=["худею"])
    calories_min: int | None = Field(examples=[1500])
    calories_max: int | None = Field(examples=[1900])
    days: int = Field(description="Дней с меню", examples=[14])
    in_range: int = Field(examples=[11])
    below: int = Field(examples=[1])
    above: int = Field(examples=[2])


class Analytics(BaseModel):
    """Ответ GET /api/analytics."""

    period: Literal["неделя", "месяц"]
    first_day: date = Field(examples=["2026-10-05"])
    last_day: date = Field(examples=["2026-12-27"])
    budget_set: bool = Field(description="Задан ли бюджет в профиле", examples=[True])
    periods: list[AnalyticsPeriod] = Field(description="Старые сначала; последний — текущий")
    hints: list[AnalyticsHint]
    pricier_products: list[PricierProduct] = Field(
        description="Покупки дороже обычной цены больше чем на 15 %, до 5 продуктов"
    )
    top_products: list[TopProduct] = Field(description="До 10 продуктов, на которые ушло больше всего денег")
    calories: CalorieDays | None = Field(description="null — рамки калорий не заданы")


# ---------- Динамика цен (ТЗ 4.14) ----------

class PricePoint(BaseModel):
    date: datetime.date = Field(examples=["2026-12-14"])
    price: float = Field(description="Рублей за unit", examples=[52.02])


class OwnPriceShort(BaseModel):
    price: float = Field(examples=[150])
    unit: Literal["кг", "л", "шт"] = Field(examples=["кг"])
    price_date: datetime.date = Field(examples=["2026-12-25"])
    source: Literal["введена", "покупка"] = Field(examples=["введена"])


class ProductPrices(BaseModel):
    """Ответ GET /api/products/{product}/prices."""

    product: str = Field(examples=["картофель"])
    section: str = Field(examples=["Овощи и грибы"])
    source: Literal["Росстат", "неизвестна"] = Field(examples=["Росстат"])
    price: float | None = Field(description="Цена сейчас; null — у Росстата цены нет", examples=[52.02])
    unit: Literal["кг", "л", "шт"] | None = Field(
        description="За что цены в prices и my_purchases", examples=["кг"]
    )
    price_date: datetime.date | None = Field(examples=["2026-12-14"])
    change_month_percent: float | None = Field(examples=[3.3])
    change_year_percent: float | None = Field(examples=[21.7])
    history_from: datetime.date | None = Field(description="С какой даты есть история", examples=["2022-01-10"])
    period: Literal["год", "всё"] = Field(examples=["год"])
    prices: list[PricePoint] = Field(description="Цена Росстата по неделям за period, старые сначала")
    own_price: OwnPriceShort | None = Field(description="Своя цена; только с токеном и для продукта без цены Росстата")
    my_purchases: list[PricePoint] = Field(
        description="Мои покупки этого продукта, цена переведена в unit; только с токеном"
    )
    purchases_skipped: int = Field(
        description="Сколько покупок не перевести в unit (купили штуками, а вес штуки неизвестен)",
        examples=[0],
    )
