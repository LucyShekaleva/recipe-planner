"""Хранение паролей в базе."""

from contextlib import closing

from app import db


def test_passwords_are_not_stored_in_plain_text(client):
    client.get("/api/recipes")  # первый запрос создаёт базу с пользователями

    with closing(db.connect()) as connection:
        rows = connection.execute("SELECT username, password_hash FROM users").fetchall()

    passwords = {user["username"]: user["password"] for user in db.SEED_USERS}
    for row in rows:
        assert passwords[row["username"]] not in row["password_hash"]
        assert row["password_hash"].startswith("pbkdf2_sha256$")
