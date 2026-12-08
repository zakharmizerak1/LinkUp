"""Точка входу FastAPI: заголовки безпеки, обробка помилок, роутери і сторінки сайту."""

import logging
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import config
from .db import get_db
from .routers import activities, admin, auth, catalog, friends, messages, notifications, people, profile, requests
from .security import client_ip, same_origin

log = logging.getLogger("linkup")

config.check_public_config()

STATIC_DIR = Path(__file__).resolve().parent.parent / "frontend"  # HTML, JS, CSS; URL лишається /static/

# Content-Security-Policy: браузер виконує лише наші скрипти й завантажує картинки
# лише з нашого сайту та сервера тайлів карти OpenStreetMap.
CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://tile.openstreetmap.org; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)

# Swagger і схема OpenAPI на хостингу вимкнені (LINKUP_API_DOCS=0): опис API є в docs/API.md.
docs = {} if config.API_DOCS else {"docs_url": None, "redoc_url": None, "openapi_url": None}
app = FastAPI(title="LinkUp API", description="Пошук людей для спільних активностей у Львові", **docs)

# Простий лічильник запитів у пам'яті: на один процес застосунку цього досить.
# Ключ — (IP, вид обмеження), значення — моменти останніх запитів.
recent_requests: dict[tuple[str, str], deque] = defaultdict(deque)


def over_limit(ip: str, kind: str, limit: int, window_seconds: int) -> bool:
    moments = recent_requests[(ip, kind)]
    current = time.monotonic()
    while moments and moments[0] <= current - window_seconds:
        moments.popleft()
    if len(moments) >= limit:
        return True
    moments.append(current)
    return False


def body_too_large(request: Request) -> bool:
    """Тіло запиту, більше за дозволене, відхиляємо ще до читання (аватар має окремий ліміт)."""
    limit = config.MAX_UPLOAD_BYTES if request.url.path == "/api/me/avatar" else config.MAX_BODY_BYTES
    length = request.headers.get("content-length")
    if length is not None:
        return not length.isdigit() or int(length) > limit
    # Без Content-Length (передача частинами) приймаємо лише аватар: його розмір рахується під час читання.
    return request.headers.get("transfer-encoding") is not None and limit != config.MAX_UPLOAD_BYTES


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # Запити, що змінюють дані, приймаємо лише з нашого сайту (захист від CSRF).
    changes_data = request.method in ("POST", "PUT", "PATCH", "DELETE")
    if changes_data and request.url.path.startswith("/api/"):
        if not same_origin(request):
            return JSONResponse({"detail": "Запит з чужого сайту відхилено"}, status_code=403)
        if body_too_large(request):
            return JSONResponse({"detail": "Запит завеликий"}, status_code=413)
        ip = client_ip(request)
        registering = request.url.path == "/api/auth/register"
        if over_limit(ip, "write", config.WRITE_REQUESTS_PER_MINUTE, 60) or (registering and (
            over_limit(ip, "register", config.REGISTRATIONS_PER_HOUR, 3600)
            or over_limit("*", "register", config.REGISTRATIONS_PER_HOUR_TOTAL, 3600)
        )):
            return JSONResponse({"detail": "Забагато запитів. Спробуй трохи пізніше."}, status_code=429)

    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    if config.COOKIE_SECURE:  # сайт працює лише через HTTPS: браузер запам'ятає це на рік
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.url.path.startswith("/api/"):
        response.headers.setdefault("Cache-Control", "no-store")
    elif request.url.path.startswith("/static/"):
        # Модулі JS не мають версії в назві: браузер щоразу перевіряє файл (ETag, відповідь 304),
        # тож після оновлення сайту не залишиться старого коду.
        response.headers.setdefault("Cache-Control", "no-cache")
    return response


VALIDATION_MESSAGES = {
    "missing": "Обов'язкове поле",
    "string_too_short": "Занадто коротко",
    "string_too_long": "Занадто довго",
    "string_pattern_mismatch": "Неправильний формат",
    "greater_than_equal": "Замале значення",
    "less_than_equal": "Завелике значення",
    "too_long": "Забагато елементів",
    "extra_forbidden": "Невідоме поле",
}


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    """Помилки валідації: одне зрозуміле повідомлення українською на кожне поле форми."""
    fields = {}
    for issue in error.errors():
        field = str(issue["loc"][-1]) if len(issue["loc"]) > 1 else "_request"
        if issue["type"] == "value_error":  # повідомлення з наших валідаторів у schemas.py
            message = issue["msg"].removeprefix("Value error, ")
        else:
            message = VALIDATION_MESSAGES.get(issue["type"], "Некоректне значення")
        fields.setdefault(field, message)
    return JSONResponse({"detail": "Перевір поля форми", "fields": fields}, status_code=422)


@app.exception_handler(Exception)
async def unexpected_error(request: Request, error: Exception):
    """Внутрішня помилка: у журнал — тип і адреса, користувачу — загальне повідомлення без подробиць."""
    log.error("Помилка %s у %s %s", type(error).__name__, request.method, request.url.path, exc_info=error)
    return JSONResponse({"detail": "Сталася помилка на сервері. Спробуй ще раз."}, status_code=500)


for module in (auth, profile, people, activities, requests, friends, messages, notifications, admin, catalog):
    app.include_router(module.router)


@app.get("/api/health", tags=["Службові"])
def health(db: Session = Depends(get_db)):
    """Перевірка для Docker і хостингу: застосунок працює і бачить базу даних."""
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# Додається останнім, тому перевіряє запит першим: чужі імена хоста (Host-header атаки) не проходять.
app.add_middleware(TrustedHostMiddleware, allowed_hosts=config.ALLOWED_HOSTS)


@app.get("/{page:path}", include_in_schema=False)
def spa_page(page: str):
    """Будь-яка адреса сайту віддає index.html; потрібну сторінку малює JavaScript."""
    if page.startswith("api/"):
        return JSONResponse({"detail": "Не знайдено"}, status_code=404)
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
