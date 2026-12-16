"""Проверки безопасности: инъекции, опасные файлы, утечка данных из фото.

Это не полноценный аудит безопасности, а базовые проверки, которые
тестировщик делает для любой формы с текстом и любой загрузки файлов.
"""

import pytest

from autotests.common.data.recipes import new_recipe
from autotests.common.generators.images import (
    SCRIPT,
    describe,
    make_image,
    make_jpeg_with_gps,
    make_jpeg_with_script,
    read_exif,
)
from autotests.web_ui.pages import HomePage, RecipePage


def upload(client, recipe_id, data, headers, filename="photo.jpg", content_type="image/jpeg"):
    return client.post(
        f"/api/recipes/{recipe_id}/photo",
        files={"file": (filename, data, content_type)},
        headers=headers,
    )


# ---------- SQL-инъекция ----------


@pytest.mark.parametrize(
    "title",
    [
        "Борщ'; DROP TABLE recipes; --",
        "Борщ' OR '1'='1",
        'Борщ"); DELETE FROM users; --',
    ],
)
def test_sql_injection_in_title_is_stored_as_plain_text(client, user_headers, title):
    response = client.post("/api/recipes", json=new_recipe(title=title), headers=user_headers)

    assert response.status_code == 201
    assert response.json()["title"] == title  # сохранилось как обычный текст
    # Таблицы целы: рецепты на месте, вход работает
    assert client.get("/api/recipes").json()["total"] == 4
    assert client.get("/api/me", headers=user_headers).status_code == 200


# ---------- XSS: чужой код в тексте страницы ----------

XSS_TITLE = '<script>alert(1)</script><img src=x onerror="alert(2)">" onerror="alert(3)'


@pytest.fixture
def xss_recipe(client, user_headers):
    """Рецепт с «вредным» названием и фото — название попадает и в текст, и в alt картинки."""
    recipe = client.post(
        "/api/recipes", json=new_recipe(title=XSS_TITLE), headers=user_headers
    ).json()
    upload(client, recipe["id"], make_image(), user_headers)
    return recipe


def test_xss_title_is_shown_as_text_on_recipe_page(client, xss_recipe):
    page = RecipePage(client.get(f"/recipes/{xss_recipe['id']}"))

    assert page.heading == XSS_TITLE  # пользователь видит название буквально, как текст
    assert page.soup.find_all("script") == []  # и ни одного настоящего <script>
    # У картинок нет обработчиков событий: кавычка из названия не «вырвалась» из alt
    for image in page.soup.find_all("img"):
        assert not [name for name in image.attrs if name.startswith("on")], image.attrs
    assert page.photo["alt"] == XSS_TITLE


def test_xss_title_is_shown_as_text_on_home_page(client, xss_recipe):
    page = HomePage(client.get("/"))

    assert XSS_TITLE in page.card_titles
    assert page.soup.find_all("script") == []
    assert page.soup.select("img[onerror]") == []


# ---------- Опасные файлы ----------


@pytest.mark.parametrize(
    "filename",
    [
        "photo.php",
        "photo.jpg.exe",
        "../../app/main.py",
        "photo'; DROP TABLE photos;--.jpg",
        "<script>alert(1)</script>.jpg",
    ],
)
def test_dangerous_filename_is_ignored(client, user_headers, user_recipe, filename):
    """Имя файла сервер не использует: если внутри настоящая картинка — она принимается,
    а имя нигде не сохраняется и не возвращается."""
    response = upload(client, user_recipe["id"], make_image(), user_headers, filename=filename)

    assert response.status_code == 201
    assert filename not in response.text


@pytest.mark.parametrize(
    "data, filename, content_type",
    [
        pytest.param(
            b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
            "photo.svg", "image/svg+xml", id="SVG со скриптом",
        ),
        pytest.param(
            b"<html><body><script>alert(1)</script></body></html>",
            "photo.jpg", "image/jpeg", id="HTML под видом jpg",
        ),
        pytest.param(b"<?php system($_GET['cmd']); ?>", "photo.jpg", "image/jpeg", id="PHP под видом jpg"),
    ],
)
def test_script_disguised_as_image_returns_415(client, user_headers, user_recipe,
                                               data, filename, content_type):
    response = upload(client, user_recipe["id"], data, user_headers, filename, content_type)

    assert response.status_code == 415


def test_script_hidden_inside_real_jpeg_is_removed(client, user_headers, user_recipe):
    polyglot = make_jpeg_with_script()
    assert SCRIPT in polyglot  # проверяем сам тест: скрипт правда спрятан в файл

    response = upload(client, user_recipe["id"], polyglot, user_headers)

    assert response.status_code == 201  # это настоящая картинка — принимаем
    stored = client.get(f"/api/recipes/{user_recipe['id']}/photo").content
    assert SCRIPT not in stored  # но отдаём уже без спрятанного
    assert describe(stored) == ("JPEG", 20, 20)  # а сама картинка цела


def test_exif_with_gps_is_removed(client, user_headers, user_recipe):
    photo = make_jpeg_with_gps(phone="SecretPhone 15")
    assert "gps" in read_exif(photo)  # проверяем сам тест: координаты правда есть

    upload(client, user_recipe["id"], photo, user_headers)

    stored = client.get(f"/api/recipes/{user_recipe['id']}/photo").content
    assert read_exif(stored) == {}  # ни координат, ни модели телефона
    assert b"SecretPhone" not in stored


# ---------- Заголовки и неожиданные ответы ----------


@pytest.mark.parametrize("url", ["/", "/recipes/1", "/api/recipes", "/api/recipes/999"])
def test_every_response_has_nosniff_header(client, url):
    response = client.get(url)

    assert response.headers["x-content-type-options"] == "nosniff"


def test_photo_response_has_nosniff_header(client, user_headers, user_recipe):
    upload(client, user_recipe["id"], make_image(), user_headers)

    response = client.get(f"/api/recipes/{user_recipe['id']}/photo")

    assert response.headers["x-content-type-options"] == "nosniff"


def test_very_long_filename_returns_400_json(client, user_headers, user_recipe):
    # Отвечает не наш код, а библиотека разбора загрузки (python-multipart):
    # имя файла длиннее ~4 тысяч символов она считает неверной формой.
    response = upload(client, user_recipe["id"], make_image(), user_headers,
                      filename="a" * 5000 + ".jpg")

    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid multipart data."}
