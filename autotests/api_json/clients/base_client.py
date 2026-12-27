import httpx

BASE_URL = "http://127.0.0.1:8000"


class BaseClient:
    """Базовый клиент: обёртка над httpx.Client, подставляет токен авторизации."""

    def __init__(self, base_url: str = BASE_URL, token: str | None = None) -> None:
        """
        :param base_url: базовый адрес API, относительно которого строятся url запросов; по умолчанию BASE_URL.
        :param token: Bearer-токен; если задан, добавляется в заголовок Authorization.
        """
        self.http = httpx.Client(base_url=base_url, timeout=10)
        self.token = token

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет запрос с произвольным HTTP-методом.

        Если у клиента есть токен, добавляет заголовок Authorization: Bearer <token>.
        Заголовок, переданный в headers явно, не перезаписывается.

        :param method: HTTP-метод (GET, POST, PATCH и т.д.).
        :param url: адрес эндпоинта (относительно base_url клиента httpx).
        :param kwargs: любые параметры httpx. Client.request (params, json, headers, ...).
        :return: объект Response с данными ответа.
        """
        headers = dict(kwargs.pop("headers", None) or {})
        if self.token:
            headers.setdefault("Authorization", f"Bearer {self.token}")
        return self.http.request(method, url, headers=headers, **kwargs)

    def get(self, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет GET-запрос.

        :param url: адрес эндпоинта.
        :param kwargs: параметры httpx (например, params={"servings": 3}).
        :return: объект Response с данными ответа.
        """
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет POST-запрос.

        :param url: адрес эндпоинта.
        :param kwargs: параметры httpx (например, json={"username": "u"}, data=..., headers=...).
        :return: объект Response с данными ответа.
        """
        return self.request("POST", url, **kwargs)

    def put(self, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет PUT-запрос

        :param url: адрес эндпоинта,
        :param kwargs: параметры httpx (например, params={"recipe_id": 1}, data=..., headers=...)
        :return: объект Response с данными ответа
        """
        return self.request("PUT", url, **kwargs)

    def delete(self, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет DELETE-запрос

        :param url: адрес эндпоинта,
        :param kwargs: параметры httpx (например, params={"recipe_id": 1}, data=..., headers=...)
        :return: объект Response с данными ответа
        """
        return self.request("DELETE", url, **kwargs)

    def patch(self, url: str, **kwargs) -> httpx.Response:
        """
        Выполняет PATCH-запрос, пока используем только для смены логина/пароля юзера

        :param url: адрес эндпоинта,
        :param kwargs: параметры httpx (например, json={"username": "u", "new_password": "u1", "current_password": "old_u1"}, data=..., headers=...)
        :return: объект Response с данными ответа
        """
        return self.request("PATCH", url, **kwargs)
