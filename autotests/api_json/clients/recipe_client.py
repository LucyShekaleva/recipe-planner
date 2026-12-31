import httpx

from autotests.api_json.clients.base_client import BaseClient
from autotests.api_json.helpers.recipes import recipes_params
from autotests.api_json.enums import Meal, Diet, Equipment, Allergy, Sort


class RecipeClient(BaseClient):
    """
    Клиент для ручек рецептов
    """

    def get_recipes(
            self,
            equipment: list[Equipment] | None = None,
            max_cost: int | None = None,
            max_minutes: int | None = None,
            max_calories: int | None = None,
            meal: Meal | None = None,
            diet: Diet | None = None,
            allergies: list[Allergy] | None = None,
            have: list[str] | None = None,
            sort: Sort | None = None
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

    def get_recipe(
            self,
            recipe_id: int,
            servings: int | None = None
    ) -> httpx.Response:
        """
        Получение одного рецепта по его id

        :param recipe_id: передаем id рецепта
        :param servings: на сколько порций пересчитать, если не указано - на 2

        :return: объект Response с данными ответа
        """
        params = recipes_params(servings=servings)

        return self.get(f"/api/recipes/{recipe_id}", params=params)
