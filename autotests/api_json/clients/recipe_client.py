import httpx

from autotests.api_json.clients.base_client import BaseClient
from autotests.api_json.helpers.recipes import recipes_params


class RecipeClient(BaseClient):
    """
    Раздел рецепты
    """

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
