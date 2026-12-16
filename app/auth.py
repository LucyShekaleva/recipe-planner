"""Пароли и токены.

Пароль в базе не хранится. Хранится хеш — «отпечаток», из которого пароль
не восстановить. При входе считаем хеш введённого пароля и сравниваем отпечатки.

Токен — длинная случайная строка. Выдаётся при входе, дальше клиент
присылает её в каждом запросе в заголовке: Authorization: Bearer <токен>.
"""

import hashlib
import hmac
import secrets
import sqlite3
from contextlib import closing

from app import db

# Сколько раз прогонять хеш. Чем больше, тем дольше подбирать пароль перебором.
PASSWORD_ITERATIONS = 200_000


def hash_password(password):
    """Хеш пароля в виде строки «алгоритм$итерации$соль$хеш».

    Соль — случайные байты, свои у каждого пароля: у двух пользователей
    с одинаковым паролем хеши всё равно будут разные.
    """
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), PASSWORD_ITERATIONS
    )
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt}${digest.hex()}"


def verify_password(password, password_hash):
    """Совпадает ли пароль с сохранённым хешем."""
    _, iterations, salt, expected = password_hash.split("$")
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode(), salt.encode(), int(iterations)
    )
    # compare_digest сравнивает за одинаковое время — по скорости ответа
    # нельзя угадать, сколько символов совпало.
    return hmac.compare_digest(digest.hex(), expected)


def authenticate(username, password):
    """Пользователь, если логин и пароль верные; иначе None."""
    with closing(db.connect()) as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE username = ?", (username,)
        ).fetchone()
    if user is None or not verify_password(password, user["password_hash"]):
        return None
    return user


def register(username, password):
    """Создаёт пользователя с ролью user. Логин занят — None.

    Регистр не важен: если есть user, то User тоже занят. Иначе логины легко спутать.
    """
    password_hash = hash_password(password)
    with closing(db.connect()) as connection:
        taken = connection.execute(
            "SELECT 1 FROM users WHERE lower(username) = lower(?)", (username,)
        ).fetchone()
        if taken:
            return None
        try:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, 'user')",
                    (username, password_hash),
                )
        except sqlite3.IntegrityError:
            # Два одинаковых запроса пришли одновременно: второго остановил UNIQUE в базе
            return None
    return {"id": cursor.lastrowid, "username": username, "role": "user"}


def check_password(user_id, password):
    """Верный ли это пароль пользователя."""
    with closing(db.connect()) as connection:
        row = connection.execute(
            "SELECT password_hash FROM users WHERE id = ?", (user_id,)
        ).fetchone()
    return verify_password(password, row["password_hash"])


def update_user(user_id, username=None, new_password=None, keep_token=None):
    """Меняет логин и/или пароль. Возвращает False, если логин занят.

    При смене пароля гасит все токены пользователя, кроме keep_token: если пароль
    меняют из-за того, что его узнал чужой, чужой вход тоже перестанет работать.
    """
    password_hash = None if new_password is None else hash_password(new_password)
    with closing(db.connect()) as connection:
        if username is not None:
            taken = connection.execute(
                "SELECT 1 FROM users WHERE lower(username) = lower(?) AND id != ?",
                (username, user_id),
            ).fetchone()
            if taken:
                return False
        try:
            with connection:  # всё в одной транзакции: либо поменяется всё, либо ничего
                if username is not None:
                    connection.execute(
                        "UPDATE users SET username = ? WHERE id = ?", (username, user_id)
                    )
                if password_hash is not None:
                    connection.execute(
                        "UPDATE users SET password_hash = ? WHERE id = ?",
                        (password_hash, user_id),
                    )
                    connection.execute(
                        "DELETE FROM tokens WHERE user_id = ? AND token != ?",
                        (user_id, keep_token or ""),
                    )
        except sqlite3.IntegrityError:
            return False  # логин только что занял кто-то другой
    return True


def create_token(user_id):
    """Выдаёт новый токен пользователю."""
    token = secrets.token_urlsafe(32)
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT INTO tokens (token, user_id) VALUES (?, ?)", (token, user_id)
        )
    return token


def get_user_by_token(token):
    """Пользователь, которому выдан токен; None, если токена нет."""
    with closing(db.connect()) as connection:
        return connection.execute(
            "SELECT users.id, users.username, users.role FROM tokens"
            " JOIN users ON users.id = tokens.user_id WHERE tokens.token = ?",
            (token,),
        ).fetchone()


def revoke_token(token):
    """Удаляет токен: после выхода он больше не работает."""
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM tokens WHERE token = ?", (token,))
