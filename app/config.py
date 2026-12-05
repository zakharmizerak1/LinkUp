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
LOGIN_MAX_FAILURES_PER_EMAIL = 20  # з будь-яких IP: захист від перебору через підроблені адреси

# ---------------------------------------------------------------- Публічне розгортання
# Локально всі ці змінні можна не задавати. Значення для хостингу — у docs/DEPLOYMENT.md.

# Адреса сайту, напр. https://linkup.up.railway.app. Запити, що змінюють дані, приймаються лише з неї.
# Якщо порожньо — порівнюємо з адресою, на яку прийшов запит (локальний запуск).
PUBLIC_ORIGIN = os.environ.get("LINKUP_PUBLIC_ORIGIN", "").rstrip("/")

# Дозволені імена хоста через кому. «*» — будь-яке (лише для локального запуску).
ALLOWED_HOSTS = [h.strip() for h in os.environ.get("LINKUP_ALLOWED_HOSTS", "*").split(",") if h.strip()]

# 1 — застосунок працює за reverse proxy хостингу: IP клієнта береться з X-Real-IP / X-Forwarded-For.
# Вмикати лише тоді, коли проксі сам задає ці заголовки (перевірка — docs/DEPLOYMENT.md, крок 8).
# Локально 0: заголовок може підробити будь-хто.
TRUST_PROXY = os.environ.get("LINKUP_TRUST_PROXY", "0") == "1"

# Swagger (/docs) і /openapi.json: локально увімкнено, на хостингу вимикається (0).
API_DOCS = os.environ.get("LINKUP_API_DOCS", "1") == "1"

# Код запрошення для реєстрації. Якщо задано, зареєструватися можна лише з ним (демонстраційний режим).
INVITE_CODE = os.environ.get("LINKUP_INVITE_CODE", "")

# Найбільший розмір тіла запиту: звичайні форми — 64 КБ, аватар (сирі байти файлу) — 5 МБ із невеликим запасом.
MAX_BODY_BYTES = 64 * 1024
MAX_UPLOAD_BYTES = AVATAR_MAX_BYTES + 64 * 1024

# Загальне обмеження частоти: запитів, що змінюють дані, з однієї IP-адреси за хвилину,
# і реєстрацій з однієї IP-адреси за годину.
WRITE_REQUESTS_PER_MINUTE = int(os.environ.get("LINKUP_WRITE_LIMIT", "60"))
REGISTRATIONS_PER_HOUR = int(os.environ.get("LINKUP_REGISTER_LIMIT", "5"))
# Загальна межа реєстрацій за годину з усіх адрес: діє, навіть якщо IP вдалося підробити.
REGISTRATIONS_PER_HOUR_TOTAL = int(os.environ.get("LINKUP_REGISTER_LIMIT_TOTAL", "30"))
