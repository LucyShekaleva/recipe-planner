import httpx

from autotests.api_json.clients.base_client import BaseClient


class UserClient(BaseClient):
    """
    Клиент для пользователя
    """

    def get_me(self) -> httpx.Response:
        """
        GET /api/me: данные текущего пользователя.

        :return: объект Response с данными ответа.
        """
        return self.get("/api/me")

    def register_user(self, username: str, password: str) -> httpx.Response:
        """
        POST /api/auth/register: регистрация нового пользователя (токен не нужен).

        :param username: логин, 3–30 символов: латинские буквы, цифры и _.
        :param password: пароль, 8–128 символов.
        :return: объект Response с данными созданного пользователя.
        """
        return self.post("/api/auth/register", json={"username": username, "password": password})
