FROM python:3.14.3-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LINKUP_MEDIA_DIR=/data/media
WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY manage.py docker-entrypoint.sh ./
# SQL-файли потрібні команді `manage.py init-db` для нової БД на хостингу.
COPY db/schema.sql db/views.sql db/seed.sql db/grants.sql ./db/

# Каталог для аватарів. Новий том Docker успадкує цього власника.
RUN mkdir -p /data/media && chown 10001:10001 /data/media && chmod 755 docker-entrypoint.sh

# Застосунок працює не від root (Railway може запустити від root — див. docker-entrypoint.sh).
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --retries=5 \
  CMD ["python", "-c", "import os, urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT', '8000')}/api/health\", timeout=2)"]
ENTRYPOINT ["./docker-entrypoint.sh"]
# Хостинг задає порт змінною PORT; локально — 8000. --proxy-headers не вмикаємо: IP клієнта
# береться в app/security.py лише з тих заголовків, які дописує сам проксі хостингу.
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header"]
