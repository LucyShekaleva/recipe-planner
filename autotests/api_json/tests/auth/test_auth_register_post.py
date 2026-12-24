from faker import Faker
from jsonschema import validate

from autotests.api_json.clients.user_client import UserClient
from autotests.api_json.schemes.user import register_user_schema


# Регистрация нового пользователя
def test_auth_register_post():
    # Генерируем username и password для нового пользователя
    fake = Faker()
    new_username = fake.user_name()
    new_password = fake.password(length=100)

    # Создаем экземпляр класса UserClient
    user = UserClient()

    # Регистрируем нового пользователя через POST /api/auth/register
    response = user.register_user(new_username, new_password)

    # Проверяем, что ответ вернул статус-код 2XX
    assert response.is_success, f"Запрос вернул статус-код {response.status_code}, ожидали: 2XX"

    # Проверяем, что логин пользователя соответствует сгенерированному:
    actual_username = response.json()["username"]
    assert actual_username == new_username, f"Логин пользователя не соответствует сгенерированному. Ожидали: {new_username}, получили: {actual_username}"

    # Валидируем ответ от бэка согласно json-схеме
    validate(instance=response.json(), schema=register_user_schema)
