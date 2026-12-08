"""Фото рецептов: проверка файла и хранение в базе."""

import io
from contextlib import closing

from PIL import Image, UnidentifiedImageError

from app import db

MAX_PHOTO_BYTES = 2 * 1024 * 1024  # 2 МБ
MAX_PHOTO_SIDE = 5000  # пикселей по каждой стороне

# Формат, который определил Pillow -> тип для ответа
ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png"}


class PhotoError(Exception):
    """Файл не подходит. status — какой код ответа вернуть."""

    def __init__(self, status, detail):
        super().__init__(detail)
        self.status = status
        self.detail = detail


def prepare_photo(data):
    """Проверяет файл и пересохраняет его начисто.

    Возвращает (чистые байты, content_type, width, height).

    1. Смотрим на содержимое, а не на имя файла и не на тип, который прислал клиент:
       текстовый файл, переименованный в photo.jpg, картинкой не станет.
    2. Пересохраняем картинку заново из одних пикселей. Всё, что было спрятано
       в файле помимо картинки, пропадает: скрипты в комментариях, EXIF с моделью
       телефона и GPS-координатами места съёмки.
    """
    if len(data) == 0:
        raise PhotoError(422, "Файл пустой")
    if len(data) > MAX_PHOTO_BYTES:
        raise PhotoError(413, "Файл больше 2 МБ")
    try:
        with Image.open(io.BytesIO(data)) as image:
            image_format, (width, height) = image.format, image.size
            if image_format not in ALLOWED_FORMATS:
                raise PhotoError(415, "Нужна картинка JPEG или PNG")
            if width > MAX_PHOTO_SIDE or height > MAX_PHOTO_SIDE:
                raise PhotoError(422, f"Картинка больше {MAX_PHOTO_SIDE}×{MAX_PHOTO_SIDE} пикселей")
            image.load()  # читаем все пиксели: битый или обрезанный файл упадёт здесь
            clean = _resave(image, image_format)
    except Image.DecompressionBombError:
        # Маленький файл, а пикселей сотни миллионов: распаковка съела бы всю память
        raise PhotoError(422, f"Картинка больше {MAX_PHOTO_SIDE}×{MAX_PHOTO_SIDE} пикселей")
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise PhotoError(415, "Нужна картинка JPEG или PNG")
    return clean, ALLOWED_FORMATS[image_format], width, height


def _resave(image, image_format):
    """Новый файл из одних пикселей, без метаданных исходного."""
    image.info.clear()  # иначе Pillow перенесёт комментарий и профиль из исходника
    buffer = io.BytesIO()
    if image_format == "JPEG":
        image.save(buffer, format="JPEG", quality=90)  # exif не передаём — его не будет
    else:
        image.save(buffer, format="PNG")
    return buffer.getvalue()


def save_photo(recipe_id, data, content_type, width, height):
    """Сохраняет фото; если у рецепта уже было фото — заменяет."""
    with closing(db.connect()) as connection, connection:
        connection.execute(
            "INSERT OR REPLACE INTO photos (recipe_id, content_type, width, height, data)"
            " VALUES (?, ?, ?, ?, ?)",
            (recipe_id, content_type, width, height, data),
        )


def get_photo(recipe_id):
    """Строка таблицы photos или None, если фото нет."""
    with closing(db.connect()) as connection:
        return connection.execute(
            "SELECT * FROM photos WHERE recipe_id = ?", (recipe_id,)
        ).fetchone()


def has_photo(recipe_id):
    """Есть ли фото — без чтения самих байтов картинки."""
    with closing(db.connect()) as connection:
        return connection.execute(
            "SELECT 1 FROM photos WHERE recipe_id = ?", (recipe_id,)
        ).fetchone() is not None


def delete_photo(recipe_id):
    with closing(db.connect()) as connection, connection:
        connection.execute("DELETE FROM photos WHERE recipe_id = ?", (recipe_id,))


def photo_info(recipe_id, row):
    """Описание фото для JSON-ответа."""
    return {
        "recipe_id": recipe_id,
        "url": photo_url(recipe_id),
        "content_type": row["content_type"],
        "size_bytes": len(row["data"]),
        "width": row["width"],
        "height": row["height"],
    }


def photo_url(recipe_id):
    return f"/api/recipes/{recipe_id}/photo"
