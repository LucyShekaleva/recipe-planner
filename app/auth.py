"""Пароли и токены.

Пароль в базе не хранится. Хранится хеш — «отпечаток», из которого пароль
не восстановить. При входе считаем хеш введённого пароля и сравниваем отпечатки.

Токен — длинная случайная строка. Выдаётся при входе, дальше клиент
присылает её в каждом запросе в заголовке: Authorization: Bearer <токен>.
"""

import hashlib
import hmac
import secrets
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
