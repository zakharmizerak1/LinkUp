"""Історія пошуку (FR-022): останні 20 пошуків людей і 20 пошуків планів, лише для власника.

Приватність
    За замовчуванням вимкнено (`user_profiles.search_history_enabled = false`). Поки вимкнено, запис
    не зберігається; вимкнення одразу видаляє всю історію. Критерії проходять білий список: точних
    координат (lat/lon), сторінок, токенів чи довільних ключів у БД немає. Радіусний пошук зберігає лише
    радіус, а не центр.

Цілісність
    Критерії канонізуються (сортовані ключі, нормалізовані значення) і зберігаються як JSON-рядок.
    UNIQUE (user_id, kind, criteria) робить повторний пошук оновленням часу, а не дублікатом.
    Вставка й обрізання до 20 записів виконуються в одній транзакції під блокуванням рядка власника,
    тож паралельні запити не залишають понад 20 записів.
"""
from __future__ import annotations

import json
import re
from datetime import date, time
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from . import security
from .api_errors import ApiError
from .database import get_db, utc_isoformat, utc_now
from .models import search_history, user_profiles
from .social import _lock_users

LIMIT = 20
Kind = Literal["people", "activities"]
Id = Annotated[int, Field(gt=0, le=2147483647)]

_TEXT = re.compile(r"^[^\x00-\x1f\x7f]{1,100}$")


def _text(value: Any) -> str | None:
    value = str(value).strip()
    return value if _TEXT.fullmatch(value) else None


def _int(low: int, high: int):
    def parse(value: Any) -> int | None:
        try:
            number = int(str(value))
        except ValueError:
            return None
        return number if low <= number <= high else None
    return parse


def _ids(value: Any) -> list[int] | None:
    values = value if isinstance(value, list) else [value]
    parsed = sorted({v for v in (_int(1, 2147483647)(item) for item in values[:20]) if v is not None})
    return parsed or None


def _date(value: Any) -> str | None:
    try:
        return date.fromisoformat(str(value)).isoformat()
    except ValueError:
        return None


def _time(value: Any) -> str | None:
    try:
        return time.fromisoformat(str(value)).strftime("%H:%M")
    except ValueError:
        return None


def _budget(value: Any) -> str | None:
    try:
        number = round(float(str(value)), 2)
    except ValueError:
        return None
    return f"{number:g}" if 0 <= number <= 9_999_999_999 else None


def _choice(*allowed: str):
    return lambda value: str(value) if str(value) in allowed else None


# Білий список: ключ → нормалізатор. Координати центру (lat, lon) свідомо відсутні.
FIELDS = {
    "activities": {
        "q": _text, "city": _text, "category_id": _int(1, 2147483647), "from": _date, "to": _date,
        "spots": _choice("1"), "sort": _choice("budget"), "radius_km": _int(1, 100),
        "district_id": _int(1, 2147483647), "max_budget": _budget,
    },
    "people": {
        "q": _text, "age_min": _int(0, 150), "age_max": _int(0, 150), "district_id": _int(1, 2147483647),
        "group_size": _int(2, 100), "at_time": _time, "budget": _budget, "min_match": _int(1, 100),
        "activity_format": _choice("online", "offline", "mixed"),
        "interest_ids": _ids, "goal_ids": _ids, "category_ids": _ids,
    },
}


def canonical(kind: str, params: dict[str, Any]) -> dict[str, Any]:
    clean = {}
    for key, normalize in FIELDS[kind].items():
        raw = params.get(key)
        if raw in (None, "", []):
            continue
        value = normalize(raw)
        if value is not None:
            clean[key] = value
    return clean


class RecordIn(BaseModel):
    kind: Kind
    params: dict[str, Any] = Field(max_length=30)


class SettingsIn(BaseModel):
    enabled: bool


def _enabled(db: Session, user_id: int) -> bool:
    return bool(db.scalar(select(user_profiles.c.search_history_enabled).where(user_profiles.c.user_id == user_id)))


def _item(row) -> dict:
    return {"id": row["id"], "kind": row["kind"], "params": json.loads(row["criteria"]),
            "created_at": utc_isoformat(row["created_at"])}


def history_router(authenticated) -> APIRouter:
    router = APIRouter(prefix="/api/me/search-history", tags=["search-history"])
    auth = Depends(authenticated)
    database = Depends(get_db)

    @router.get("")
    def list_history(kind: Kind | None = Query(default=None), user=auth, db: Session = database):
        h = search_history.c
        stmt = select(search_history).where(h.user_id == user.id)
        if kind:
            stmt = stmt.where(h.kind == kind)
        rows = db.execute(stmt.order_by(h.created_at.desc(), h.id.desc()).limit(2 * LIMIT)).mappings().all()
        return {"enabled": _enabled(db, user.id), "limit": LIMIT, "items": [_item(r) for r in rows]}

    @router.post("", status_code=201)
    def record(data: RecordIn, user=auth, db: Session = database):
        security.enforce(db, "search_history_minute", str(user.id))
        criteria = canonical(data.kind, data.params)
        if not criteria or not _enabled(db, user.id):
            return Response(status_code=204)
        text = json.dumps(criteria, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        h = search_history.c
        _lock_users(db, user.id)  # серіалізує записи одного власника: межа 20 тримається й за паралелі
        insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
        now = utc_now()
        row_id = db.execute(
            insert(search_history).values(user_id=user.id, kind=data.kind, criteria=text, created_at=now)
            .on_conflict_do_update(index_elements=["user_id", "kind", "criteria"], set_={"created_at": now})
            .returning(h.id)
        ).scalar_one()
        keep = (select(h.id).where(h.user_id == user.id, h.kind == data.kind)
                .order_by(h.created_at.desc(), h.id.desc()).limit(LIMIT))
        db.execute(delete(search_history).where(h.user_id == user.id, h.kind == data.kind, h.id.not_in(keep)))
        db.commit()
        return _item(db.execute(select(search_history).where(h.id == row_id)).mappings().one())

    @router.delete("/{entry_id}", status_code=204)
    def delete_entry(entry_id: Id, user=auth, db: Session = database):
        h = search_history.c
        if db.execute(delete(search_history).where(h.id == entry_id, h.user_id == user.id)).rowcount == 0:
            db.rollback()
            raise ApiError(404, "not_found", "Запис історії не знайдено")
        db.commit()
        return Response(status_code=204)

    @router.delete("", status_code=204)
    def clear(kind: Kind | None = Query(default=None), user=auth, db: Session = database):
        h = search_history.c
        condition = h.user_id == user.id
        if kind:
            condition = condition & (h.kind == kind)
        db.execute(delete(search_history).where(condition))
        db.commit()
        return Response(status_code=204)

    @router.put("/settings")
    def settings(data: SettingsIn, user=auth, db: Session = database):
        _lock_users(db, user.id)
        p = user_profiles.c
        if db.execute(update(user_profiles).where(p.user_id == user.id)
                      .values(search_history_enabled=data.enabled)).rowcount == 0:
            db.execute(user_profiles.insert().values(user_id=user.id, search_history_enabled=data.enabled))
        if not data.enabled:
            db.execute(delete(search_history).where(search_history.c.user_id == user.id))
        db.commit()
        return {"enabled": data.enabled}

    return router
