"""Точка входу FastAPI: заголовки безпеки, обробка помилок, роутери і сторінки сайту."""

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .routers import activities, admin, auth, catalog, friends, messages, notifications, people, profile, requests
from .security import same_origin

STATIC_DIR = Path(__file__).parent / "static"

# Content-Security-Policy: браузер виконує лише наші скрипти й завантажує картинки
# лише з нашого сайту та сервера тайлів карти OpenStreetMap.
CSP = (
    "default-src 'self'; "
    "img-src 'self' data: https://tile.openstreetmap.org; "
    "style-src 'self'; script-src 'self'; connect-src 'self'; "
    "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)

app = FastAPI(title="LinkUp API", description="Пошук людей для спільних активностей у Львові")


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    # Запити, що змінюють дані, приймаємо лише з нашого сайту (захист від CSRF).
    changes_data = request.method in ("POST", "PUT", "PATCH", "DELETE")
    if changes_data and request.url.path.startswith("/api/") and not same_origin(request):
        return JSONResponse({"detail": "Запит з чужого сайту відхилено"}, status_code=403)

    response = await call_next(request)
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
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


for module in (auth, profile, people, activities, requests, friends, messages, notifications, admin, catalog):
    app.include_router(module.router)


@app.get("/api/health", tags=["Службові"])
def health():
    return {"status": "ok"}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/{page:path}", include_in_schema=False)
def spa_page(page: str):
    """Будь-яка адреса сайту віддає index.html; потрібну сторінку малює JavaScript."""
    if page.startswith("api/"):
        return JSONResponse({"detail": "Не знайдено"}, status_code=404)
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})
