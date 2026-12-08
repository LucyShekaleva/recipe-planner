"""Создание, изменение и удаление рецептов: POST, PUT, DELETE /api/recipes.

Права: менять и удалять рецепт может его автор или админ.
Начальные рецепты (1–3) принадлежат admin.
"""

from contextlib import closing

import pytest

from app import db
from autotests.main_api import api_schemas
from autotests.web_ui.pages import HomePage

ADMIN_RECIPE_ID = 1  # Омлет, автор admin


def new_recipe(**changes):
    """Правильное тело запроса. changes — что поменять: new_recipe(servings=0)."""
    recipe = {
        "title": "Гречка с грибами",
        "servings": 3,
        "ready_in_minutes": 30,
        "calories_per_serving": 310,
        "sugar_per_serving_g": 2,
        "calories_per_100g": 120,
        "ingredients": [
            {"name": "гречка", "amount": 200, "unit": "г"},
            {"name": "шампиньоны", "amount": 300, "unit": "г"},
            {"name": "масло растительное", "amount": 20, "unit": "мл"},
        ],
        "steps": ["Сварить гречку.", "Обжарить грибы и смешать с гречкой."],
        "equipment": ["плита"],
        "cooking_methods": ["жарка"],
        "diets": ["вегетарианское", "веган"],
    }
    recipe.update(changes)
    return recipe


@pytest.fixture
def user_recipe(client, user_headers):
    """Рецепт, созданный пользователем user. Возвращает тело ответа."""
    response = client.post("/api/recipes", json=new_recipe(), headers=user_headers)
    assert response.status_code == 201, response.text
    return response.json()


def recipes_count(client):
    return client.get("/api/recipes").json()["total"]


# ---------- POST /api/recipes ----------


def test_create_recipe_returns_201_with_recipe(client, user_headers):
    response = client.post("/api/recipes", json=new_recipe(), headers=user_headers)

    assert response.status_code == 201
    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.title == "Гречка с грибами"
    assert body.author == "user"  # автор — тот, кто вошёл
    assert body.servings == body.source_servings == 3
    assert [item.model_dump() for item in body.ingredients] == new_recipe()["ingredients"]
    assert body.steps == new_recipe()["steps"]
    assert body.diets == ["вегетарианское", "веган"]


def test_created_recipe_is_available_by_location(client, user_headers):
    response = client.post("/api/recipes", json=new_recipe(), headers=user_headers)

    location = response.headers["location"]
    assert location == f"/api/recipes/{response.json()['id']}"
    # POST отвечает рецептом на его родное число порций (3),
    # а GET по умолчанию показывает 2 порции (ТЗ) — поэтому просим 3 явно
    assert client.get(location, params={"servings": 3}).json() == response.json()


def test_created_recipe_appears_in_list_and_on_site(client, user_headers):
    client.post("/api/recipes", json=new_recipe(), headers=user_headers)

    assert recipes_count(client) == 4
    # Проверка «через другую дверь»: создали через API — видно на HTML-странице
    assert "Гречка с грибами" in HomePage(client.get("/")).card_titles


def test_create_trims_spaces_in_title(client, user_headers):
    response = client.post(
        "/api/recipes", json=new_recipe(title="   Гречка   "), headers=user_headers
    )

    assert response.json()["title"] == "Гречка"


def test_create_without_token_returns_401_and_creates_nothing(client):
    response = client.post("/api/recipes", json=new_recipe())

    assert response.status_code == 401
    assert recipes_count(client) == 3


@pytest.mark.parametrize("title", ["Омлет", "ОМЛЕТ", "омлет", "  Омлет  "])
def test_create_with_existing_title_returns_409(client, user_headers, title):
    response = client.post("/api/recipes", json=new_recipe(title=title), headers=user_headers)

    assert response.status_code == 409
    body = api_schemas.Error.model_validate(response.json())
    assert body.detail == "Рецепт с таким названием уже есть"
    assert recipes_count(client) == 3


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"title": ""}, id="пустое название"),
        pytest.param({"title": "   "}, id="название из пробелов"),
        pytest.param({"title": "а" * 101}, id="название длиннее 100"),
        pytest.param({"servings": 0}, id="0 порций"),
        pytest.param({"servings": 21}, id="21 порция"),
        pytest.param({"servings": 2.5}, id="дробные порции"),
        pytest.param({"ready_in_minutes": 0}, id="0 минут"),
        pytest.param({"sugar_per_serving_g": -1}, id="отрицательный сахар"),
        pytest.param({"ingredients": []}, id="нет ингредиентов"),
        pytest.param({"ingredients": [{"name": "соль", "amount": 0, "unit": "г"}]}, id="0 г"),
        pytest.param({"ingredients": [{"name": "соль", "amount": -5, "unit": "г"}]}, id="минус 5 г"),
        pytest.param({"ingredients": [{"name": "мука", "amount": 1, "unit": "кг"}]}, id="кг вместо г"),
        pytest.param({"ingredients": [{"name": "", "amount": 1, "unit": "г"}]}, id="ингредиент без имени"),
        pytest.param({"steps": []}, id="нет шагов"),
        pytest.param({"steps": [""]}, id="пустой шаг"),
        pytest.param({"equipment": ["утюг"]}, id="неизвестная техника"),
        pytest.param({"diets": ["кето"]}, id="неизвестный режим питания"),
        pytest.param({"cooking_methods": ["варка"]}, id="неизвестный способ готовки"),
        pytest.param({"owner_id": 1}, id="лишнее поле owner_id"),
        pytest.param({"id": 100}, id="лишнее поле id"),
    ],
)
def test_create_with_invalid_body_returns_422(client, user_headers, changes):
    response = client.post("/api/recipes", json=new_recipe(**changes), headers=user_headers)

    assert response.status_code == 422
    api_schemas.ValidationError.model_validate(response.json())
    assert recipes_count(client) == 3


@pytest.mark.parametrize("missing", ["title", "servings", "ingredients", "steps"])
def test_create_without_required_field_returns_422(client, user_headers, missing):
    body = new_recipe()
    del body[missing]

    response = client.post("/api/recipes", json=body, headers=user_headers)

    assert response.status_code == 422


def test_created_recipe_amounts_are_rounded_to_hundredths(client, user_recipe):
    # Гречка 200 г на 3 порции -> на 1 порцию 66,666... г -> 66.67
    body = client.get(f"/api/recipes/{user_recipe['id']}", params={"servings": 1}).json()

    amounts = {item["name"]: item["amount"] for item in body["ingredients"]}
    assert amounts == {"гречка": 66.67, "шампиньоны": 100, "масло растительное": 6.67}


def test_deleted_recipe_id_is_never_reused(client, user_headers, user_recipe):
    client.delete(f"/api/recipes/{user_recipe['id']}", headers=user_headers)

    response = client.post("/api/recipes", json=new_recipe(), headers=user_headers)

    assert response.json()["id"] > user_recipe["id"]


# ---------- PUT /api/recipes/{id} ----------


def test_author_can_update_own_recipe(client, user_headers, user_recipe):
    changed = new_recipe(
        title="Гречка по-купечески",
        ready_in_minutes=45,
        ingredients=[{"name": "гречка", "amount": 250, "unit": "г"}],
    )

    response = client.put(
        f"/api/recipes/{user_recipe['id']}", json=changed, headers=user_headers
    )

    assert response.status_code == 200
    body = api_schemas.RecipeDetail.model_validate(response.json())
    assert body.id == user_recipe["id"]  # тот же рецепт, а не новый
    assert body.title == "Гречка по-купечески"
    assert body.ready_in_minutes == 45
    # PUT заменяет целиком: старые ингредиенты не остались рядом с новыми
    assert [item.name for item in body.ingredients] == ["гречка"]
    # Изменения сохранились, а не только вернулись в ответе
    saved = client.get(f"/api/recipes/{user_recipe['id']}", params={"servings": 3})
    assert saved.json() == response.json()


def test_update_can_keep_same_title(client, user_headers, user_recipe):
    response = client.put(
        f"/api/recipes/{user_recipe['id']}",
        json=new_recipe(ready_in_minutes=40),
        headers=user_headers,
    )

    assert response.status_code == 200


def test_admin_can_update_any_recipe(client, admin_headers, user_recipe):
    response = client.put(
        f"/api/recipes/{user_recipe['id']}",
        json=new_recipe(ready_in_minutes=99),
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["author"] == "user"  # автор не меняется


def test_user_cannot_update_someone_elses_recipe(client, user_headers):
    before = client.get(f"/api/recipes/{ADMIN_RECIPE_ID}").json()

    response = client.put(
        f"/api/recipes/{ADMIN_RECIPE_ID}", json=new_recipe(), headers=user_headers
    )

    assert response.status_code == 403
    body = api_schemas.Error.model_validate(response.json())
    assert body.detail == "Можно менять только свои рецепты"
    assert client.get(f"/api/recipes/{ADMIN_RECIPE_ID}").json() == before


def test_update_to_title_of_other_recipe_returns_409(client, user_headers, user_recipe):
    response = client.put(
        f"/api/recipes/{user_recipe['id']}",
        json=new_recipe(title="Сырники"),
        headers=user_headers,
    )

    assert response.status_code == 409


def test_update_unknown_recipe_returns_404(client, admin_headers):
    response = client.put("/api/recipes/999", json=new_recipe(), headers=admin_headers)

    assert response.status_code == 404


def test_update_without_token_returns_401(client, user_recipe):
    response = client.put(f"/api/recipes/{user_recipe['id']}", json=new_recipe())

    assert response.status_code == 401


def test_update_with_invalid_body_returns_422(client, user_headers, user_recipe):
    response = client.put(
        f"/api/recipes/{user_recipe['id']}",
        json=new_recipe(servings=0),
        headers=user_headers,
    )

    assert response.status_code == 422


# ---------- DELETE /api/recipes/{id} ----------


def test_author_can_delete_own_recipe(client, user_headers, user_recipe):
    url = f"/api/recipes/{user_recipe['id']}"

    response = client.delete(url, headers=user_headers)

    assert response.status_code == 204
    assert response.content == b""
    assert client.get(url).status_code == 404
    assert recipes_count(client) == 3


def test_delete_twice_returns_404(client, user_headers, user_recipe):
    url = f"/api/recipes/{user_recipe['id']}"
    client.delete(url, headers=user_headers)

    assert client.delete(url, headers=user_headers).status_code == 404


def test_delete_removes_ingredients_and_steps_from_database(client, user_headers, user_recipe):
    client.delete(f"/api/recipes/{user_recipe['id']}", headers=user_headers)

    # Заглядываем прямо в базу: не осталось ли «осиротевших» строк
    with closing(db.connect()) as connection:
        for table in ["ingredients", "steps", *db.LIST_TABLES.values()]:
            left = connection.execute(
                f"SELECT COUNT(*) FROM {table} WHERE recipe_id = ?", (user_recipe["id"],)
            ).fetchone()[0]
            assert left == 0, table


def test_user_cannot_delete_someone_elses_recipe(client, user_headers):
    response = client.delete(f"/api/recipes/{ADMIN_RECIPE_ID}", headers=user_headers)

    assert response.status_code == 403
    assert client.get(f"/api/recipes/{ADMIN_RECIPE_ID}").status_code == 200


def test_admin_can_delete_any_recipe(client, admin_headers, user_recipe):
    response = client.delete(f"/api/recipes/{user_recipe['id']}", headers=admin_headers)

    assert response.status_code == 204


def test_delete_without_token_returns_401(client, user_recipe):
    response = client.delete(f"/api/recipes/{user_recipe['id']}")

    assert response.status_code == 401
    assert client.get(f"/api/recipes/{user_recipe['id']}").status_code == 200


# ---------- Порядок проверок (docs/api.md) ----------


def test_token_is_checked_before_body(client):
    # Кривое тело и нет токена -> 401: сначала «кто ты», потом «что прислал»
    assert client.post("/api/recipes", json={}).status_code == 401


def test_body_is_checked_before_recipe_exists(client, user_headers):
    # Кривое тело для несуществующего рецепта -> 422, а не 404
    assert client.put("/api/recipes/999", json={}, headers=user_headers).status_code == 422
