from faker import Faker

from autotests.api_json.clients.user_client import UserClient


# Регистрируемся новым пользователем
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
    assert response.is_success

    # Проверяем, что имя пользователя соответствует сгенерированному:
    actual_username = response.json()["username"]
    assert actual_username == new_username
