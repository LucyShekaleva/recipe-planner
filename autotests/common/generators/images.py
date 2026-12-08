"""Картинки для тестов — создаются в памяти, файлы на диске не нужны."""

import io

from PIL import Image


def make_image(image_format="JPEG", width=80, height=60, color=(200, 120, 40)):
    """Байты картинки нужного формата и размера: make_image("PNG", 10, 10)."""
    buffer = io.BytesIO()
    mode = "RGB" if image_format in ("JPEG", "BMP") else "RGBA"
    Image.new(mode, (width, height), color).save(buffer, format=image_format)
    return buffer.getvalue()


def pad_to_size(data, size):
    """Дописывает в конец JPEG «мусор» до нужного размера в байтах.

    Программы просмотра JPEG игнорируют байты после конца картинки,
    поэтому файл остаётся настоящей картинкой — удобно для проверки границы 2 МБ.
    """
    assert len(data) <= size
    return data + b"\0" * (size - len(data))


def describe(data):
    """Что за картинка в байтах: ("JPEG", ширина, высота). Заодно проверяет, что открывается."""
    with Image.open(io.BytesIO(data)) as image:
        image.load()
        return image.format, image.width, image.height


SCRIPT = b"<script>alert(1)</script>"


def make_jpeg_with_script():
    """Настоящий JPEG, в комментарий которого спрятан скрипт (файл-«полиглот»)."""
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), (90, 160, 90)).save(buffer, format="JPEG", comment=SCRIPT)
    return buffer.getvalue()


def make_jpeg_with_gps(phone="SecretPhone 15"):
    """JPEG с EXIF, как с телефона: модель телефона и GPS-координаты места съёмки."""
    exif = Image.Exif()
    exif[0x010F] = phone  # Make — производитель/модель
    gps = exif.get_ifd(0x8825)  # GPSInfo
    gps[1] = "N"
    gps[2] = (55.0, 45.0, 21.0)  # широта: 55°45'21" — центр Москвы
    gps[3] = "E"
    gps[4] = (37.0, 37.0, 4.0)
    buffer = io.BytesIO()
    Image.new("RGB", (20, 20), (90, 90, 160)).save(buffer, format="JPEG", exif=exif.tobytes())
    return buffer.getvalue()


def read_exif(data):
    """EXIF картинки словарём {номер тега: значение}; пустой, если EXIF нет."""
    with Image.open(io.BytesIO(data)) as image:
        exif = image.getexif()
        return {**dict(exif), **({"gps": dict(exif.get_ifd(0x8825))} if exif.get_ifd(0x8825) else {})}
