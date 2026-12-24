import httpx

from autotests.api_json.clients.base_client import BaseClient
from autotests.api_json.helpers.user import register_user_data


class UserClient(BaseClient):
    """
    Клиент для пользователя
    """

    def get_me(self) -> httpx.Response:
        """
        Получение информации о своем аккаунте

        :return: объект Response с данными ответа.
        """
        return self.get("/api/me")

    def register_user(self, username: str, password: str) -> httpx.Response:
        """
        Регистрация нового пользователя (токен не нужен).

        :param username: логин, 3–30 символов: латинские буквы, цифры и _.
        :param password: пароль, 8–128 символов.
        :return: объект Response с данными созданного пользователя.
        """
        json_data = register_user_data(username, password)
        return self.post("/api/auth/register", json=json_data)
