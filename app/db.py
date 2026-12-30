"""Работа с базой данных SQLite.

База — один файл data/recipes.db. Если файла нет, он создаётся сам:
сначала таблицы (SCHEMA), потом начальные рецепты из data/recipes.json.
Чтобы пересоздать базу с нуля, достаточно удалить этот файл.
"""

import os
import json
import sqlite3
from datetime import date
from functools import lru_cache
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
DB_FILE = Path(os.environ.get("RECIPES_DB", DATA_DIR / "recipes.db"))
SEED_FILE = DATA_DIR / "recipes.json"  # начальные данные
PRICES_FILE = DATA_DIR / "prices.json"  # цены продуктов
HISTORY_FILE = DATA_DIR / "price_history.json"  # история цен Росстата по неделям

# Продукт есть в рецепте, а цены в файле нет — цена неизвестна (ТЗ 3.2):
# пользователь может указать свою, она в таблице user_prices.
FREE_PRODUCTS = {"вода"}
# Единица в рецепте -> за что цена
PRICE_UNITS = {"г": "кг", "мл": "л", "шт": "шт"}

# Списки внутри рецепта (техника, способы готовки, режимы питания, приёмы пищи)
# хранятся в отдельных таблицах: поле рецепта → таблица.
LIST_TABLES = {
    "equipment": "recipe_equipment",
    "cooking_methods": "recipe_cooking_methods",
    "diets": "recipe_diets",
    "meals": "recipe_meals",
}

# NUMERIC у amount: целое число (3) вернётся как 3, дробное (2.5) — как 2.5.
# ON DELETE CASCADE: удалили рецепт — его ингредиенты, шаги и списки удалятся сами.
SCHEMA = """
-- AUTOINCREMENT: номер удалённого рецепта никогда не достанется новому.
-- Иначе старая ссылка /recipes/4 вдруг открыла бы совсем другой рецепт.
CREATE TABLE IF NOT EXISTS recipes (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id             INTEGER NOT NULL REFERENCES users(id),  -- кто создал
    title                TEXT    NOT NULL UNIQUE,
    servings             INTEGER NOT NULL,
    ready_in_minutes     INTEGER NOT NULL,
    calories_per_serving INTEGER NOT NULL,
    sugar_per_serving_g  INTEGER NOT NULL,
    calories_per_100g    INTEGER NOT NULL,
    -- какие из трёх полей выше посчитал сайт, через запятую; пусто — всё указал автор
    calculated_fields    TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS ingredients (
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    name      TEXT    NOT NULL,
    amount    NUMERIC NOT NULL,
    unit      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS steps (
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    text      TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY,
    username      TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,  -- не сам пароль, а его хеш (см. app/auth.py)
    -- Роли больше не используются: у всех 'user'. Колонку уберём вместе с миграциями.
    role          TEXT NOT NULL CHECK (role IN ('admin', 'user'))
);

-- Фото рецепта: одно на рецепт. BLOB — «как есть», байты файла.
CREATE TABLE IF NOT EXISTS photos (
    recipe_id    INTEGER PRIMARY KEY REFERENCES recipes(id) ON DELETE CASCADE,
    content_type TEXT    NOT NULL,  -- image/jpeg или image/png
    width        INTEGER NOT NULL,
    height       INTEGER NOT NULL,
    data         BLOB    NOT NULL
);

-- Избранное: какой пользователь какой рецепт отметил.
-- UNIQUE — одна пара «пользователь + рецепт» только один раз.
-- id растёт с каждой отметкой — по нему сортируем «последние сверху».
CREATE TABLE IF NOT EXISTS favorites (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    UNIQUE (user_id, recipe_id)
);

-- Какие рецепты из data/recipes.json уже добавлялись в эту базу.
CREATE TABLE IF NOT EXISTS seeded_recipes (
    title TEXT PRIMARY KEY
);

-- Приготовленные блюда. Название и стоимость — копия на день готовки.
-- Рецепт удалили — запись о тратах остаётся, только без ссылки (SET NULL).
CREATE TABLE IF NOT EXISTS cooked_dishes (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
    title     TEXT    NOT NULL,
    servings  INTEGER NOT NULL,
    cost      NUMERIC NOT NULL,  -- рублей за всё блюдо
    cooked_on TEXT    NOT NULL   -- дата: 2026-12-17
);

-- Продукты, которые у пользователя есть всегда.
CREATE TABLE IF NOT EXISTS profile_products (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product TEXT    NOT NULL,  -- маленькими буквами, как в prices
    PRIMARY KEY (user_id, product)
);

-- Список покупок: какие рецепты выбраны и на сколько порций.
CREATE TABLE IF NOT EXISTS shopping_recipes (
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    servings  INTEGER NOT NULL,
    PRIMARY KEY (user_id, recipe_id)
);

-- Что из списка покупок уже куплено.
CREATE TABLE IF NOT EXISTS shopping_bought (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product TEXT    NOT NULL,  -- маленькими буквами, как в prices
    PRIMARY KEY (user_id, product)
);

-- Меню по неделям. Прошлые недели не удаляются: это план, с ним сравниваются траты.
CREATE TABLE IF NOT EXISTS week_menus (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    week        TEXT    NOT NULL,  -- понедельник недели: 2026-12-21
    servings    INTEGER NOT NULL,  -- на сколько человек
    week_budget INTEGER,           -- бюджет на неделю при последнем изменении меню; NULL — не задан
    PRIMARY KEY (user_id, week)
);

-- Блюдо запоминается целиком: название, калории и стоимость на день, когда его
-- поставили в меню. Рецепт потом поменяют или удалят — план прошлой недели останется.
CREATE TABLE IF NOT EXISTS week_menu_dishes (
    user_id              INTEGER NOT NULL,
    week                 TEXT    NOT NULL,
    day                  INTEGER NOT NULL,  -- от 1 (понедельник) до 7
    meal                 TEXT    NOT NULL,  -- завтрак, обед, ужин, перекус 1…3
    recipe_id            INTEGER REFERENCES recipes(id) ON DELETE SET NULL,
    title                TEXT    NOT NULL,
    calories_per_serving INTEGER NOT NULL,
    cost                 NUMERIC,           -- рублей за блюдо на всех; NULL — меню из старой версии
    -- кнопка «Готово»: запись в тратах; удалили её там — блюдо снова не приготовлено
    cooked_dish_id       INTEGER REFERENCES cooked_dishes(id) ON DELETE SET NULL,
    PRIMARY KEY (user_id, week, day, meal),
    FOREIGN KEY (user_id, week) REFERENCES week_menus(user_id, week) ON DELETE CASCADE
);

-- Цены продуктов. piece_weight_g — сколько весит штука, если продукт продаётся
-- штуками, а в рецепте он в граммах (картофель, морковь).
CREATE TABLE IF NOT EXISTS prices (
    product        TEXT PRIMARY KEY,  -- маленькими буквами
    price          NUMERIC NOT NULL CHECK (price >= 0),  -- рублей за unit
    unit           TEXT    NOT NULL CHECK (unit IN ('кг', 'л', 'шт')),
    piece_weight_g NUMERIC CHECK (piece_weight_g > 0),
    price_date     TEXT    NOT NULL,
    source         TEXT    NOT NULL
);

-- История общих цен (ТЗ 3.3): цена Росстата на каждую неделю. Текущая — последняя по дате,
-- она же в prices. Заполняется из data/price_history.json; покупок пользователей здесь нет.
CREATE TABLE IF NOT EXISTS price_history (
    product    TEXT    NOT NULL,  -- маленькими буквами, как в prices
    price_date TEXT    NOT NULL,  -- 2026-12-14
    price      NUMERIC NOT NULL CHECK (price >= 0),  -- рублей за unit из prices
    PRIMARY KEY (product, price_date)
);

-- Свои цены пользователя для продуктов, у которых общей цены нет (ТЗ 4.12).
-- source: «введена» — вручную, «покупка» — из последней покупки.
CREATE TABLE IF NOT EXISTS user_prices (
    user_id        INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product        TEXT    NOT NULL,  -- маленькими буквами, как в prices
    price          NUMERIC NOT NULL CHECK (price > 0),  -- рублей за unit
    unit           TEXT    NOT NULL CHECK (unit IN ('кг', 'л', 'шт')),
    piece_weight_g NUMERIC CHECK (piece_weight_g > 0),
    price_date     TEXT    NOT NULL,
    source         TEXT    NOT NULL CHECK (source IN ('введена', 'покупка')),
    PRIMARY KEY (user_id, product)
);

-- Свои товары (ТЗ 4.12): чего нет в списке продуктов. Цена — в user_prices.
CREATE TABLE IF NOT EXISTS user_products (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    product TEXT    NOT NULL,  -- маленькими буквами, как в prices
    section TEXT    NOT NULL,  -- раздел магазина из data/product_sections.json или «Другое»
    kcal_per_100g  NUMERIC CHECK (kcal_per_100g >= 0),  -- NULL — не указано
    piece_weight_g NUMERIC CHECK (piece_weight_g > 0),   -- вес штуки или упаковки
    protein_per_100g NUMERIC,  -- граммы; NULL — не указано
    fat_per_100g     NUMERIC,
    carbs_per_100g   NUMERIC,
    PRIMARY KEY (user_id, product)
);

-- Фактические покупки (ТЗ 4.12): что купили, сколько и сколько заплатили.
CREATE TABLE IF NOT EXISTS purchases (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    bought_on TEXT    NOT NULL,  -- дата: 2026-12-25
    product   TEXT    NOT NULL,  -- маленькими буквами; может быть и не из рецептов
    amount    NUMERIC NOT NULL CHECK (amount > 0),
    unit      TEXT    NOT NULL CHECK (unit IN ('г', 'кг', 'мл', 'л', 'шт')),
    paid      NUMERIC NOT NULL CHECK (paid > 0)  -- рублей за всю покупку
);

-- Настройки профиля. Строка появляется, когда пользователь впервые их сохранит.
CREATE TABLE IF NOT EXISTS profiles (
    user_id       INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    diet          TEXT NOT NULL,
    budget_amount INTEGER,          -- рублей; NULL — бюджет не задан
    budget_period TEXT NOT NULL     -- день, неделя или месяц
);

-- Цель и рамки калорий на день. Нет строки — ничего не задано.
-- Любое поле может быть пустым: например, задано только «от».
CREATE TABLE IF NOT EXISTS calorie_targets (
    user_id      INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    goal         TEXT CHECK (goal IN ('худею', 'держу вес', 'набираю')),
    calories_min INTEGER,
    calories_max INTEGER,
    CHECK (calories_min IS NULL OR calories_max IS NULL OR calories_min <= calories_max)
);

CREATE TABLE IF NOT EXISTS profile_allergies (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    value   TEXT    NOT NULL,
    PRIMARY KEY (user_id, value)
);

-- Выданные токены. Вышел (logout) — строка удаляется, токен больше не работает.
CREATE TABLE IF NOT EXISTS tokens (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
""" + "".join(
    f"""
CREATE TABLE IF NOT EXISTS {table} (
    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
    position  INTEGER NOT NULL,
    value     TEXT    NOT NULL
);
"""
    for table in LIST_TABLES.values()
)


def connect():
    """Открывает базу; при первом открытии создаёт таблицы и заполняет их."""
    # check_same_thread=False: FastAPI может обработать запрос в другом потоке.
    connection = sqlite3.connect(DB_FILE, check_same_thread=False)
    connection.row_factory = sqlite3.Row  # строки можно читать по имени: row["title"]
    connection.execute("PRAGMA foreign_keys = ON")  # без этого CASCADE не работает
    connection.executescript(SCHEMA)
    migrate_calorie_goals(connection)
    migrate_menus(connection)
    migrate_menu_cooked(connection)
    migrate_calculated_fields(connection)
    migrate_own_products(connection)
    # Сначала пользователи: у каждого рецепта должен быть хозяин.
    if connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        seed_users(connection)
    sync_recipes(connection)
    sync_meals(connection)
    sync_prices(connection)
    if DB_FILE not in _history_synced:
        sync_price_history(connection)
        sync_calculated_fields(connection)
        _history_synced.add(DB_FILE)
    return connection


_history_synced = set()  # в какие базы история уже перенесена за этот запуск сервера


def sync_calculated_fields(connection):
    """Готовые рецепты в старых базах: калории и сахар теперь считает сайт (ТЗ 4.15).

    Если автор поменял калории рецепта на свои, оставляем его число.
    """
    with connection:
        connection.executemany(
            "UPDATE recipes SET calculated_fields = ? WHERE title = ? AND calculated_fields = ''"
            " AND calories_per_serving = ? AND sugar_per_serving_g = ?"
            " AND title IN (SELECT title FROM seeded_recipes)",
            [
                (",".join(recipe["calculated_fields"]), recipe["title"],
                 recipe["calories_per_serving"], recipe["sugar_per_serving_g"])
                for recipe in read_json(SEED_FILE) if recipe.get("calculated_fields")
            ],
        )


def sync_price_history(connection):
    """Делает таблицу истории цен такой же, как data/price_history.json.

    Строк тысячи, поэтому сравниваем один раз за запуск: сколько строк и последняя дата.
    """
    products = read_json(HISTORY_FILE)["products"]
    rows = [
        (product, day, price)
        for product, data in products.items()
        for day, price in data["prices"]
    ]
    saved = connection.execute(
        "SELECT COUNT(*), MAX(price_date), ROUND(SUM(price), 3) FROM price_history"
    ).fetchone()
    expected = (len(rows), max((row[1] for row in rows), default=None),
                round(sum(row[2] for row in rows), 3) if rows else None)
    if tuple(saved) != expected:
        with connection:
            connection.execute("DELETE FROM price_history")
            connection.executemany("INSERT INTO price_history VALUES (?, ?, ?)", rows)


def migrate_menu_cooked(connection):
    """В базах до кнопки «Готово» у блюд меню нет колонки cooked_dish_id — добавляем."""
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(week_menu_dishes)")}
    if "cooked_dish_id" not in columns:
        with connection:
            connection.execute(
                "ALTER TABLE week_menu_dishes ADD COLUMN cooked_dish_id INTEGER"
                " REFERENCES cooked_dishes(id) ON DELETE SET NULL"
            )


def migrate_calculated_fields(connection):
    """В старых базах у рецептов нет колонки calculated_fields — добавляем."""
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(recipes)")}
    if "calculated_fields" not in columns:
        with connection:
            connection.execute(
                "ALTER TABLE recipes ADD COLUMN calculated_fields TEXT NOT NULL DEFAULT ''"
            )


def migrate_own_products(connection):
    """В старых базах у своих товаров нет калорий и веса штуки — добавляем колонки."""
    columns = {row["name"] for row in connection.execute("PRAGMA table_info(user_products)")}
    with connection:
        if "kcal_per_100g" not in columns:
            connection.execute(
                "ALTER TABLE user_products ADD COLUMN kcal_per_100g NUMERIC CHECK (kcal_per_100g >= 0)"
            )
        if "piece_weight_g" not in columns:
            connection.execute(
                "ALTER TABLE user_products ADD COLUMN piece_weight_g NUMERIC CHECK (piece_weight_g > 0)"
            )
        for column in ("protein_per_100g", "fat_per_100g", "carbs_per_100g"):
            if column not in columns:
                connection.execute(f"ALTER TABLE user_products ADD COLUMN {column} NUMERIC")


def migrate_calorie_goals(connection):
    """Старая норма калорий (таблица calorie_goals) становится нижней границей рамок."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'calorie_goals'"
    ).fetchone()
    if exists:
        with connection:
            connection.execute(
                "INSERT OR IGNORE INTO calorie_targets (user_id, calories_min)"
                " SELECT user_id, calories FROM calorie_goals"
            )
            connection.execute("DROP TABLE calorie_goals")


def migrate_menus(connection):
    """Меню из старой версии (таблицы menus и menu_dishes) становится меню текущей недели."""
    exists = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'menus'"
    ).fetchone()
    if not exists:
        return
    today = date.today()
    week = date.fromordinal(today.toordinal() - today.weekday()).isoformat()
    with connection:
        connection.execute(
            "INSERT OR IGNORE INTO week_menus (user_id, week, servings)"
            " SELECT user_id, ?, servings FROM menus",
            (week,),
        )
        connection.execute(
            "INSERT OR IGNORE INTO week_menu_dishes"
            " (user_id, week, day, meal, recipe_id, title, calories_per_serving)"
            " SELECT d.user_id, ?, d.day, d.meal, d.recipe_id, r.title, r.calories_per_serving"
            " FROM menu_dishes d JOIN recipes r ON r.id = d.recipe_id",
            (week,),
        )
        connection.execute("DROP TABLE menu_dishes")
        connection.execute("DROP TABLE menus")


def product_key(name):
    """Название продукта для поиска цены: «Молоко » и «молоко» — один продукт."""
    return name.strip().lower()


@lru_cache  # каждый файл читаем один раз за запуск
def read_json(path):
    with open(path, encoding="utf-8") as file:
        return json.load(file)


def sync_prices(connection):
    """Делает таблицу цен такой же, как data/prices.json. Пишет в базу, только если есть что менять.

    Поменяли файл и перезапустили сервер — поменялась и база. Цены, которых в файле
    нет (временные и примерные из прошлых версий), удаляются: такая цена неизвестна.
    """
    saved = {row["product"]: dict(row) for row in connection.execute("SELECT * FROM prices")}
    from_file = read_json(PRICES_FILE)
    to_save = [price for price in from_file if saved.get(price["product"]) != price]
    to_delete = set(saved) - {price["product"] for price in from_file}
    if to_save or to_delete:
        with connection:
            connection.executemany(
                "DELETE FROM prices WHERE product = ?", [(product,) for product in to_delete]
            )
            connection.executemany(
                "INSERT OR REPLACE INTO prices"
                " (product, price, unit, piece_weight_g, price_date, source)"
                " VALUES (:product, :price, :unit, :piece_weight_g, :price_date, :source)",
                to_save,
            )


# Учебные пользователи. Пароли открыто лежат здесь и в docs/api.md —
# для песочницы это нормально, для настоящего сервиса так делать нельзя.
SEED_USERS = [
    {"username": "admin", "password": "admin123"},  # автор готовых рецептов, первый в базе
    {"username": "user", "password": "user123"},
]


def seed_users(connection):
    """Создаёт учебных пользователей. В базу пишется хеш пароля, не сам пароль."""
    from app.auth import hash_password  # здесь, а не наверху: auth сам импортирует db

    with connection:
        for user in SEED_USERS:
            connection.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'user')",
                (user["username"], hash_password(user["password"])),
            )


def new_file_recipes(connection):
    """Рецепты из data/recipes.json, которых в этой базе ещё не было."""
    seeded = {row["title"] for row in connection.execute("SELECT title FROM seeded_recipes")}
    return [recipe for recipe in read_json(SEED_FILE) if recipe["title"] not in seeded]


def sync_recipes(connection):
    """Переносит в базу новые рецепты из data/recipes.json. Автор — admin.

    Каждый рецепт из файла добавляется один раз: удалённый или переименованный
    на сайте обратно не вернётся. Рецепты пользователей не трогаем.
    """
    if not new_file_recipes(connection):
        return
    # IMMEDIATE: если два запроса пришли одновременно, второй подождёт первого
    # и увидит, что добавлять уже нечего.
    connection.execute("BEGIN IMMEDIATE")
    with connection:  # всё в одной транзакции: либо всё запишется, либо ничего
        # admin создаётся первым. Ищем по номеру, а не по логину: логин можно сменить.
        admin_id = connection.execute("SELECT id FROM users ORDER BY id").fetchone()["id"]
        titles = {
            row["title"].casefold() for row in connection.execute("SELECT title FROM recipes")
        }
        for recipe in new_file_recipes(connection):
            connection.execute(
                "INSERT INTO seeded_recipes (title) VALUES (?)", (recipe["title"],)
            )
            if recipe["title"].casefold() in titles:
                continue  # рецепт с таким названием уже есть
            cursor = connection.execute(
                "INSERT INTO recipes (owner_id, title, servings, ready_in_minutes,"
                " calories_per_serving, sugar_per_serving_g, calories_per_100g, calculated_fields)"
                " VALUES (:owner_id, :title, :servings, :ready_in_minutes,"
                " :calories_per_serving, :sugar_per_serving_g, :calories_per_100g, :calculated_fields)",
                {**recipe, "owner_id": admin_id,
                 "calculated_fields": ",".join(recipe.get("calculated_fields", []))},
            )
            insert_recipe_parts(connection, cursor.lastrowid, recipe)


def sync_meals(connection):
    """Один раз дописывает приёмы пищи рецептам, которые уже были в базе до их появления."""
    def needed():
        return (
            connection.execute("SELECT 1 FROM recipe_meals LIMIT 1").fetchone() is None
            and any(recipe.get("meals") for recipe in read_json(SEED_FILE))
        )

    if not needed():
        return
    connection.execute("BEGIN IMMEDIATE")  # два запроса сразу — второй подождёт
    with connection:
        if not needed():
            return
        ids = {
            row["title"]: row["id"] for row in connection.execute("SELECT id, title FROM recipes")
        }
        connection.executemany(
            "INSERT INTO recipe_meals (recipe_id, position, value) VALUES (?, ?, ?)",
            [
                (ids[recipe["title"]], position, meal)
                for recipe in read_json(SEED_FILE) if recipe["title"] in ids
                for position, meal in enumerate(recipe.get("meals", []))
            ],
        )


def insert_recipe_parts(connection, recipe_id, recipe):
    """Записывает ингредиенты, шаги и списки рецепта в их таблицы."""
    for position, ingredient in enumerate(recipe["ingredients"]):
        connection.execute(
            "INSERT INTO ingredients (recipe_id, position, name, amount, unit)"
            " VALUES (?, ?, ?, ?, ?)",
            (recipe_id, position, ingredient["name"],
             ingredient["amount"], ingredient["unit"]),
        )
    for position, text in enumerate(recipe["steps"]):
        connection.execute(
            "INSERT INTO steps (recipe_id, position, text) VALUES (?, ?, ?)",
            (recipe_id, position, text),
        )
    for field, table in LIST_TABLES.items():
        for position, value in enumerate(recipe.get(field, [])):
            connection.execute(
                f"INSERT INTO {table} (recipe_id, position, value) VALUES (?, ?, ?)",
                (recipe_id, position, value),
            )


def delete_recipe_parts(connection, recipe_id):
    """Удаляет ингредиенты, шаги и списки рецепта (перед перезаписью в PUT)."""
    for table in ["ingredients", "steps", *LIST_TABLES.values()]:
        connection.execute(f"DELETE FROM {table} WHERE recipe_id = ?", (recipe_id,))
