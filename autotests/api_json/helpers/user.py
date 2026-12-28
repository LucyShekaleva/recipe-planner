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


def update_user_data(username, new_password, current_password):
    """
    Собирает json-тело запроса на обновление пароля или логина пользователя

    :param username: логин пользователя, 3-30 символов
    :param current_password: пароль пользователя, 8-128 символов
    :param new_password: пароль пользователя, 8-128 символов
    :return: словарь с ключами username, new_password и current_password
    """
    data = {}
    if username is not None:
        data['username'] = username
    if new_password is not None:
        data['new_password'] = new_password
    if current_password is not None:
        data['current_password'] = current_password

    return data
