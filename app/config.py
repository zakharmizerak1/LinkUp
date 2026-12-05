"""Налаштування застосунку зі змінних середовища."""

import os
from datetime import timedelta
from pathlib import Path

# Рядок підключення до PostgreSQL, напр. postgresql+psycopg://linkup_app:пароль@db:5432/linkup_study
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Каталог, де зберігаються аватари. У Docker це окремий том.
MEDIA_DIR = Path(os.environ.get("LINKUP_MEDIA_DIR", "media"))

# Cookie з прапорцем Secure передається лише через HTTPS. Локально (http://127.0.0.1) його вимикаємо.
COOKIE_SECURE = os.environ.get("LINKUP_COOKIE_SECURE", "0") == "1"

SESSION_COOKIE = "linkup_session"
SESSION_LIFETIME = timedelta(hours=12)

# Обмеження перебору паролів: не більше 5 невдалих спроб за 15 хвилин для пари email + IP.
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW = timedelta(minutes=15)

# Аватар: найбільший розмір файлу і зображення.
AVATAR_MAX_BYTES = 5 * 1024 * 1024
AVATAR_MAX_PIXELS = 4000 * 4000
AVATAR_SIZE = 512
