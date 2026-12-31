def recipes_params(**filters):
    """
    Собирает параметры запроса на получение списка рецептов
    Незаполненные фильтры (None)не попадают в запрос

    :param filters:фильтры рецептов, например max_cost=100, meal="обед"
    :return: словарь только с заполненными фильтрами
    """
    params = {}
    for name, value in filters.items():
        if value is not None:
            params[name] = value
    return params