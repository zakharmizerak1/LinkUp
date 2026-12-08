# Образ для локального Docker Compose і для Render (Docker, тариф Free).
FROM python:3.14.3-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LINKUP_MEDIA_DIR=/data/media
WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY backend ./backend
COPY frontend ./frontend
COPY manage.py ./
# SQL-файли потрібні команді `manage.py init-db` для нової бази на хостингу.
COPY db/schema.sql db/views.sql db/seed.sql db/grants.sql ./db/

# Каталог для аватарів. На Render Free диска немає: файли зникають після перезапуску.
RUN mkdir -p /data/media && chown 10001:10001 /data/media

# Застосунок працює не від root.
USER 10001:10001
EXPOSE 8000
# Перевірка звертається до 127.0.0.1, але із заголовком Host першої адреси з LINKUP_ALLOWED_HOSTS:
# TrustedHostMiddleware відповідає 400 на будь-який інший Host. Локально (ALLOWED_HOSTS="*") Host — 127.0.0.1.
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD ["python", "-c", "import os, urllib.request as u; hosts = [h.strip() for h in os.environ.get('LINKUP_ALLOWED_HOSTS', '').split(',') if h.strip() and '*' not in h]; u.urlopen(u.Request(f\"http://127.0.0.1:{os.environ.get('PORT', '8000')}/api/health\", headers={'Host': hosts[0] if hosts else '127.0.0.1'}), timeout=2)"]
# Спершу init-db: без LINKUP_OWNER_DATABASE_URL він нічого не робить, а на вже створеній схемі
# не змінює даних. Якщо ініціалізація не вдалася, сервер не стартує.
# Порт задає хостинг змінною PORT (Render — 10000); локально — 8000.
CMD ["sh", "-c", "python manage.py init-db && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header"]
