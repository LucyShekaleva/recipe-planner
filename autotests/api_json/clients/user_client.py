import httpx

from autotests.api_json.clients.base_client import BaseClient
from autotests.api_json.helpers.user import register_user_data, update_user_data
from autotests.api_json.helpers.recipes import recipes_params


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

    def login_user(self, username: str, password: str) -> httpx.Response:
        """
        Авторизация существующего пользователя (токен не нужен)
        :param username: логин, 3–30 символов: латинские буквы, цифры и _
        :param password: пароль, 8–128 символов
        :return: объект Response с данными токена пользователя
        """
        json_data = register_user_data(username, password)
        return self.post("/api/auth/login", json=json_data)

    def update_me(
            self, username: str | None = None,
            new_password: str | None = None,
            current_password: str | None = None
    ) -> httpx.Response:
        """
        Изменение своего пароля или логина

        :param username: логин, 3–30 символов: латинские буквы, цифры и _.
        :param new_password: пароль, 8–128 символов
        :param current_password: старый пароль, 8–128 символов

        :return: объект Response с данными пользователя
        """
        json_data = update_user_data(username, new_password, current_password)
        return self.patch("/api/me", json=json_data)

    def logout_user(self) -> httpx.Response:
        """
        Выход юзера из профиля (нужен токен), отзыв токена, ответ без тела

        :return: объект Response (пустое тело, статус 204)
        """
        return self.post("/api/auth/logout")

    # Раздел рецепты

    def get_recipes(
            self,
            equipment: list[str] | None = None,
            max_cost: int | None = None,
            max_minutes: int | None = None,
            max_calories: int | None = None,
            meal: str | None = None,
            diet: str | None = None,
            allergies: list[str] | None = None,
            have: list[str] | None = None,
            sort: str | None = None
    ) -> httpx.Response:
        """
        Получение списка рецептов

        :param equipment: Фильтр доступная техника, если не указана - фильтра нет
        :param max_cost: Цена число от 1 до 100000
        :param max_minutes: Время в минутах число от 1 до 100000
        :param max_calories: Число калорий от 1 до 100000
        :param meal: Приём пищи, одно значение: завтрак, обед, ужин, перекус
        :param diet: Тип питания, одно значение: базовое, вегетарианское, веган
        :param allergies: Фильтр выбор из значений  молоко, яйца, глютен, орехи, арахис, рыба, морепродукты, соя, кунжут, мёд, цитрусовые
        :param have: Продукты, которые есть. Не хватает больше двух — рецепта нет в списке
        :param sort: Сортировка либо по id либо по стоимости

        :return: объект Response с данными ответа.
        """
        params = recipes_params(
            equipment=equipment,
            max_cost=max_cost,
            max_minutes=max_minutes,
            max_calories=max_calories,
            meal=meal,
            diet=diet,
            allergies=allergies,
            have=have,
            sort=sort
        )
        return self.get("/api/recipes", params=params)
