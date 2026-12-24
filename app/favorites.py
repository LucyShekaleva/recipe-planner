"""Избранное: у каждого пользователя свой список рецептов."""

from contextlib import closing

from app import db
from app.recipes import get_recipe


def add(user_id, recipe_id):
    """Добавляет рецепт в избранное. Уже есть — ничего не делает (идемпотентно)."""
    with closing(db.connect()) as connection, connection:
        # OR IGNORE: если такая пара уже есть, UNIQUE не даст вставить вторую,
        # и база молча пропустит вставку вместо ошибки.
        connection.execute(
            "INSERT OR IGNORE INTO favorites (user_id, recipe_id) VALUES (?, ?)",
            (user_id, recipe_id),
        )


def remove(user_id, recipe_id):
    """Убирает рецепт из избранного. Не было — ничего не делает (идемпотентно)."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "DELETE FROM favorites WHERE user_id = ? AND recipe_id = ?",
            (user_id, recipe_id),
        )


def recipe_ids(user_id):
    """Номера избранных рецептов — чтобы отметить их сердечком."""
    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT recipe_id FROM favorites WHERE user_id = ?", (user_id,))
        return {row["recipe_id"] for row in rows}


def list_recipes(user_id):
    """Избранные рецепты пользователя, последние добавленные — первыми."""
    with closing(db.connect()) as connection:
        rows = connection.execute(
            "SELECT recipe_id FROM favorites WHERE user_id = ? ORDER BY id DESC",
            (user_id,),
        ).fetchall()
    return [get_recipe(row["recipe_id"]) for row in rows]
