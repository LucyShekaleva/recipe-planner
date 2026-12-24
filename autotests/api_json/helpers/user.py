def register_user_data(username, password):
    """
    Собирает json-тело запроса на регистрацию нового пользователя

    :param username: логин пользователя, 3-30 символов
    :param password: пароль пользователя, 8-128 символов
    :return: словарь с ключами username и password
    """
    data = {
        'username': username,
        'password': password,
    }
    return data
