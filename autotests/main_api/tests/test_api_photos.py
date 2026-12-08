"""Фото рецепта: POST, GET, DELETE /api/recipes/{id}/photo."""

from contextlib import closing

import pytest
from PIL import Image

from app import db
from autotests.common.data.recipes import ADMIN_RECIPE_ID
from autotests.common.generators.images import describe, make_image, pad_to_size
from autotests.main_api import api_schemas
from autotests.web_ui.pages import RecipePage

MAX_BYTES = 2 * 1024 * 1024


def upload(client, recipe_id, data, headers, filename="photo.jpg", content_type="image/jpeg"):
    """Отправляет файл как форма multipart/form-data — так браузер загружает файлы."""
    return client.post(
        f"/api/recipes/{recipe_id}/photo",
        files={"file": (filename, data, content_type)},
        headers=headers,
    )


@pytest.fixture
def recipe_url(user_recipe):
    return f"/api/recipes/{user_recipe['id']}"


# ---------- Загрузка ----------


def test_upload_jpeg_returns_201_with_photo_info(client, user_headers, user_recipe):
    image = make_image("JPEG", width=80, height=60)

    response = upload(client, user_recipe["id"], image, user_headers)

    assert response.status_code == 201
    info = api_schemas.PhotoInfo.model_validate(response.json())
    assert info.recipe_id == user_recipe["id"]
    assert info.content_type == "image/jpeg"
    assert (info.width, info.height) == (80, 60)
    # size_bytes — размер уже пересохранённого файла, который отдаёт сервер
    downloaded = client.get(info.url).content
    assert info.size_bytes == len(downloaded)
    assert response.headers["location"] == info.url == f"/api/recipes/{user_recipe['id']}/photo"


def test_upload_png(client, user_headers, user_recipe):
    response = upload(
        client, user_recipe["id"], make_image("PNG", 10, 20), user_headers,
        filename="photo.png", content_type="image/png",
    )

    assert response.status_code == 201
    assert response.json()["content_type"] == "image/png"


def test_uploaded_photo_can_be_downloaded(client, user_headers, recipe_url, user_recipe):
    upload(client, user_recipe["id"], make_image("JPEG", 80, 60), user_headers)

    response = client.get(f"{recipe_url}/photo")

    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    # Байт в байт файл не совпадёт: сервер пересохраняет картинку начисто.
    # Поэтому проверяем, что это та же картинка: формат и размер в пикселях.
    assert describe(response.content) == ("JPEG", 80, 60)


def test_recipe_shows_photo_url_after_upload(client, user_headers, recipe_url, user_recipe):
    assert client.get(recipe_url).json()["photo_url"] is None

    upload(client, user_recipe["id"], make_image(), user_headers)

    assert client.get(recipe_url).json()["photo_url"] == f"{recipe_url}/photo"


def test_recipe_page_shows_photo(client, user_headers, user_recipe):
    page_url = f"/recipes/{user_recipe['id']}"
    assert RecipePage(client.get(page_url)).photo is None

    upload(client, user_recipe["id"], make_image(), user_headers)

    photo = RecipePage(client.get(page_url)).photo
    assert photo == {"src": f"/api/recipes/{user_recipe['id']}/photo", "alt": "Гречка с грибами"}
    # Картинка по адресу из страницы правда открывается
    assert client.get(photo["src"]).status_code == 200


def test_second_upload_replaces_photo(client, user_headers, recipe_url, user_recipe):
    upload(client, user_recipe["id"], make_image("JPEG", 10, 10), user_headers)

    response = upload(client, user_recipe["id"], make_image("PNG", 30, 20), user_headers,
                      content_type="image/png")

    assert response.status_code == 201
    assert describe(client.get(f"{recipe_url}/photo").content) == ("PNG", 30, 20)


def test_format_is_detected_by_content_not_by_name(client, user_headers, user_recipe):
    # Настоящий PNG, но назван photo.jpg и заявлен как image/jpeg
    response = upload(client, user_recipe["id"], make_image("PNG"), user_headers,
                      filename="photo.jpg", content_type="image/jpeg")

    assert response.status_code == 201
    assert response.json()["content_type"] == "image/png"


def test_admin_can_upload_photo_to_any_recipe(client, admin_headers, user_recipe):
    response = upload(client, user_recipe["id"], make_image(), admin_headers)

    assert response.status_code == 201


# ---------- Размер: граница 2 МБ ----------


def test_photo_of_exactly_2_mb_is_accepted(client, user_headers, user_recipe):
    image = pad_to_size(make_image("JPEG"), MAX_BYTES)

    response = upload(client, user_recipe["id"], image, user_headers)

    assert response.status_code == 201  # граница проверяется по размеру присланного файла


def test_photo_over_2_mb_returns_413(client, user_headers, recipe_url, user_recipe):
    image = pad_to_size(make_image("JPEG"), MAX_BYTES + 1)  # на 1 байт больше

    response = upload(client, user_recipe["id"], image, user_headers)

    assert response.status_code == 413
    assert api_schemas.Error.model_validate(response.json()).detail == "Файл больше 2 МБ"
    assert client.get(f"{recipe_url}/photo").status_code == 404  # ничего не сохранилось


# ---------- Не та картинка ----------


@pytest.mark.parametrize(
    "data, filename, content_type",
    [
        pytest.param(b"just text", "photo.jpg", "image/jpeg", id="текст под видом jpg"),
        pytest.param(make_image("GIF"), "photo.gif", "image/gif", id="GIF"),
        pytest.param(make_image("BMP"), "photo.bmp", "image/bmp", id="BMP"),
        pytest.param(b"%PDF-1.4 fake", "menu.pdf", "application/pdf", id="PDF"),
        pytest.param(make_image("JPEG")[:20], "photo.jpg", "image/jpeg", id="обрезанный JPEG"),
    ],
)
def test_not_jpeg_or_png_returns_415(client, user_headers, recipe_url, user_recipe,
                                     data, filename, content_type):
    response = upload(client, user_recipe["id"], data, user_headers, filename, content_type)

    assert response.status_code == 415
    assert api_schemas.Error.model_validate(response.json()).detail == "Нужна картинка JPEG или PNG"
    assert client.get(f"{recipe_url}/photo").status_code == 404


def test_empty_file_returns_422(client, user_headers, user_recipe):
    response = upload(client, user_recipe["id"], b"", user_headers)

    assert response.status_code == 422
    assert response.json()["detail"] == "Файл пустой"


@pytest.mark.parametrize("width, height", [(5001, 10), (10, 5001)])
def test_too_large_dimensions_return_422(client, user_headers, user_recipe, width, height):
    image = make_image("PNG", width, height)

    response = upload(client, user_recipe["id"], image, user_headers, content_type="image/png")

    assert response.status_code == 422


def test_decompression_bomb_returns_422_not_500(client, user_headers, user_recipe, monkeypatch):
    # Настоящая «бомба» — 20 000 × 20 000 пикселей — долго создаётся в тесте.
    # Поэтому снижаем порог Pillow: для него и 100 × 100 станет «бомбой».
    monkeypatch.setattr(Image, "MAX_IMAGE_PIXELS", 1_000)

    response = upload(client, user_recipe["id"], make_image("PNG", 100, 100), user_headers,
                      content_type="image/png")

    assert response.status_code == 422


def test_upload_without_file_returns_422(client, user_headers, user_recipe):
    response = client.post(f"/api/recipes/{user_recipe['id']}/photo", headers=user_headers)

    assert response.status_code == 422


# ---------- Права и несуществующее ----------


def test_upload_without_token_returns_401(client, user_recipe):
    assert upload(client, user_recipe["id"], make_image(), headers={}).status_code == 401


def test_user_cannot_upload_photo_to_someone_elses_recipe(client, user_headers):
    response = upload(client, ADMIN_RECIPE_ID, make_image(), user_headers)

    assert response.status_code == 403


def test_upload_to_unknown_recipe_returns_404(client, admin_headers):
    assert upload(client, 999, make_image(), admin_headers).status_code == 404


def test_get_photo_of_recipe_without_photo_returns_404(client, recipe_url):
    response = client.get(f"{recipe_url}/photo")

    assert response.status_code == 404
    assert response.json() == {"detail": "У рецепта нет фото"}


def test_get_photo_of_unknown_recipe_returns_404(client):
    response = client.get("/api/recipes/999/photo")

    assert response.status_code == 404
    assert response.json() == {"detail": "Рецепт не найден"}


# ---------- Удаление ----------


def test_author_can_delete_photo(client, user_headers, recipe_url, user_recipe):
    upload(client, user_recipe["id"], make_image(), user_headers)

    response = client.delete(f"{recipe_url}/photo", headers=user_headers)

    assert response.status_code == 204
    assert client.get(f"{recipe_url}/photo").status_code == 404
    assert client.get(recipe_url).json()["photo_url"] is None
    assert client.get(recipe_url).status_code == 200  # сам рецепт на месте


def test_delete_photo_twice_returns_404(client, user_headers, recipe_url, user_recipe):
    upload(client, user_recipe["id"], make_image(), user_headers)
    client.delete(f"{recipe_url}/photo", headers=user_headers)

    assert client.delete(f"{recipe_url}/photo", headers=user_headers).status_code == 404


def test_user_cannot_delete_photo_of_someone_elses_recipe(client, admin_headers, user_headers):
    upload(client, ADMIN_RECIPE_ID, make_image(), admin_headers)

    response = client.delete(f"/api/recipes/{ADMIN_RECIPE_ID}/photo", headers=user_headers)

    assert response.status_code == 403
    assert client.get(f"/api/recipes/{ADMIN_RECIPE_ID}/photo").status_code == 200


def test_delete_photo_without_token_returns_401(client, recipe_url):
    assert client.delete(f"{recipe_url}/photo").status_code == 401


def test_deleting_recipe_deletes_its_photo(client, user_headers, recipe_url, user_recipe):
    upload(client, user_recipe["id"], make_image(), user_headers)

    client.delete(recipe_url, headers=user_headers)

    with closing(db.connect()) as connection:
        left = connection.execute(
            "SELECT COUNT(*) FROM photos WHERE recipe_id = ?", (user_recipe["id"],)
        ).fetchone()[0]
    assert left == 0
