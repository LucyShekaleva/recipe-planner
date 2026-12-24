from faker import Faker
from jsonschema import validate

from autotests.api_json.clients.user_client import UserClient
from autotests.api_json.schemes.user import register_user_schema


# Регистрация нового пользователя
def test_auth_register_post():
    # Генерируем username и password для нового пользователя
    fake = Faker()
    new_username = fake.first_name()
    new_password = fake.password(length=100)

    # Создаем экземпляр класса UserClient
    user = UserClient()

    # Регистрируем нового пользователя через POST /api/auth/register
    response = user.register_user(new_username, new_password)

    # Проверяем, что ответ вернул статус-код 200
    assert response.is_success, "статус не 2XX"

    # Проверяем, что имя пользователя соответствует сгенерированному:
    actual_username = response.json()["username"]
    assert actual_username == new_username, ""

    # Валидируем ответ согласно json-схеме
    validate(instance=response.json(), schema=register_user_schema)
