FROM python:3.14.3-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements-lock.txt ./
RUN python -m pip install --no-cache-dir -r requirements-lock.txt

COPY app ./app
COPY migrations ./migrations
COPY docker/migrate.py ./docker/migrate.py
COPY tests ./tests
COPY alembic.ini seed.py create_admin.py ./

# Каталог фото поза кодом: новий іменований том успадковує власника 10001.
RUN mkdir -p /data/media && chown 10001:10001 /data/media

USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
