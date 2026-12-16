"""Избранное: GET /api/favorites, PUT и DELETE /api/favorites/{recipe_id}.

PUT и DELETE идемпотентны: повтор одинакового запроса ничего не меняет
и отвечает тем же 204.
"""

import pytest

from autotests.common.data.recipes import new_recipe
from autotests.main_api import api_schemas


def favorite_titles(client, headers):
    response = client.get("/api/favorites", headers=headers)
    assert response.status_code == 200
    body = api_schemas.RecipeList.model_validate(response.json())
    assert body.total == len(body.items)
    return [recipe.title for recipe in body.items]


# ---------- Список ----------


def test_favorites_are_empty_at_start(client, user_headers):
    assert favorite_titles(client, user_headers) == []


def test_added_recipe_appears_in_favorites(client, user_headers):
    response = client.put("/api/favorites/2", headers=user_headers)

    assert response.status_code == 204
    assert response.content == b""
    assert favorite_titles(client, user_headers) == ["Сырники"]


def test_latest_added_recipe_is_first(client, user_headers):
    for recipe_id in (1, 3, 2):  # Омлет, Картофель, Сырники
        client.put(f"/api/favorites/{recipe_id}", headers=user_headers)

    assert favorite_titles(client, user_headers) == ["Сырники", "Запечённый картофель", "Омлет"]


def test_can_add_someone_elses_recipe(client, user_headers):
    # Рецепт 1 создал admin — в избранное его может добавить кто угодно
    assert client.put("/api/favorites/1", headers=user_headers).status_code == 204


def test_favorites_are_personal(client, user_headers, admin_headers):
    client.put("/api/favorites/1", headers=user_headers)

    assert favorite_titles(client, admin_headers) == []  # admin не видит избранное user


# ---------- Идемпотентность ----------


def test_adding_twice_keeps_one_copy(client, user_headers):
    first = client.put("/api/favorites/1", headers=user_headers)
    second = client.put("/api/favorites/1", headers=user_headers)

    assert first.status_code == second.status_code == 204
    assert favorite_titles(client, user_headers) == ["Омлет"]  # не два омлета


def test_readding_does_not_move_recipe_to_top(client, user_headers):
    client.put("/api/favorites/1", headers=user_headers)
    client.put("/api/favorites/2", headers=user_headers)

    client.put("/api/favorites/1", headers=user_headers)  # повтор — ничего не меняет

    assert favorite_titles(client, user_headers) == ["Сырники", "Омлет"]


def test_removed_recipe_disappears_from_favorites(client, user_headers):
    client.put("/api/favorites/1", headers=user_headers)
    client.put("/api/favorites/2", headers=user_headers)

    response = client.delete("/api/favorites/1", headers=user_headers)

    assert response.status_code == 204
    assert favorite_titles(client, user_headers) == ["Сырники"]


def test_removing_twice_returns_204_both_times(client, user_headers):
    client.put("/api/favorites/1", headers=user_headers)

    first = client.delete("/api/favorites/1", headers=user_headers)
    second = client.delete("/api/favorites/1", headers=user_headers)

    # В отличие от удаления рецепта (там повтор даёт 404)
    assert first.status_code == second.status_code == 204


def test_removing_recipe_that_was_not_in_favorites_returns_204(client, user_headers):
    assert client.delete("/api/favorites/3", headers=user_headers).status_code == 204


def test_removing_does_not_touch_other_users_favorites(client, user_headers, admin_headers):
    client.put("/api/favorites/1", headers=user_headers)
    client.put("/api/favorites/1", headers=admin_headers)

    client.delete("/api/favorites/1", headers=admin_headers)

    assert favorite_titles(client, user_headers) == ["Омлет"]


# ---------- Связь с рецептами ----------


def test_deleted_recipe_disappears_from_favorites(client, user_headers, user_recipe):
    client.put(f"/api/favorites/{user_recipe['id']}", headers=user_headers)

    client.delete(f"/api/recipes/{user_recipe['id']}", headers=user_headers)

    assert favorite_titles(client, user_headers) == []


def test_favorites_show_updated_recipe(client, user_headers, user_recipe):
    client.put(f"/api/favorites/{user_recipe['id']}", headers=user_headers)
    client.put(f"/api/recipes/{user_recipe['id']}", json=new_recipe(title="Гречка 2.0"),
               headers=user_headers)

    assert favorite_titles(client, user_headers) == ["Гречка 2.0"]


# ---------- Ошибки ----------


@pytest.mark.parametrize("method", ["put", "delete"])
def test_unknown_recipe_returns_404(client, user_headers, method):
    response = getattr(client, method)("/api/favorites/999", headers=user_headers)

    assert response.status_code == 404
    assert response.json() == {"detail": "Рецепт не найден"}


@pytest.mark.parametrize(
    "method, url",
    [("get", "/api/favorites"), ("put", "/api/favorites/1"), ("delete", "/api/favorites/1")],
)
def test_favorites_require_login(client, method, url):
    response = getattr(client, method)(url)

    assert response.status_code == 401


def test_recipe_id_must_be_a_number(client, user_headers):
    assert client.put("/api/favorites/abc", headers=user_headers).status_code == 422


def test_post_is_not_allowed(client, user_headers):
    # Добавление — это PUT: повторять его безопасно. POST здесь не предусмотрен.
    assert client.post("/api/favorites/1", headers=user_headers).status_code == 405
