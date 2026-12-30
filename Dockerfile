# Берём готовый образ с Python 3.13 (slim - облегчённый)
  FROM python:3.13-slim

  # Папка внутри контейнера, где будет лежать проект
  WORKDIR /code

  # Сначала копируем список библиотек и устанавливаем их
  COPY requirements.txt .
  RUN pip install --no-cache-dir -r requirements.txt

  # Потом копируем код сайта и данные
  COPY app ./app
  COPY data ./data

  # Отдельная папка для базы
  RUN mkdir db
  ENV RECIPES_DB=/code/db/recipes.db

  # Что запустить при старте контейнера
  CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
