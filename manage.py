"""Службові команди для адміністратора сервера.

    python manage.py create-admin ПОШТА ІМ'Я ДАТА_НАРОДЖЕННЯ   # напр. admin@linkup.local Адмін 1990-01-01
    python manage.py reset-password ПОШТА
    python manage.py init-db        # нова БД на хостингу (див. docs/DEPLOYMENT.md)

Пароль вводиться з клавіатури й не показується на екрані. У БД зберігається лише хеш Argon2id.
Без підтвердження email це єдиний спосіб відновити доступ до облікового запису.
"""

import os
import sys
from datetime import date
from getpass import getpass
from pathlib import Path

import psycopg
from psycopg import sql
from sqlalchemy import select

from app.db import SessionLocal
from app.models import User
from app.security import end_all_sessions, hash_password


def ask_password() -> str:
    if not sys.stdin.isatty():  # пароль переданий через конвеєр, напр. у скрипті
        password = sys.stdin.readline().strip()
    else:
        password = getpass("Новий пароль (щонайменше 12 символів): ")
        if getpass("Повтори пароль: ") != password:
            sys.exit("Паролі не збігаються")
    if len(password) < 12:
        sys.exit("Пароль закороткий")
    return password


def create_admin(email: str, name: str, birth_date: str) -> None:
    with SessionLocal() as db:
        if db.scalar(select(User).where(User.email == email.lower())):
            sys.exit("Користувач з таким email уже існує")
        db.add(User(email=email.lower(), name=name, birth_date=date.fromisoformat(birth_date),
                    password_hash=hash_password(ask_password()), role="admin"))
        db.commit()
    print("Адміністратора створено")


def reset_password(email: str) -> None:
    with SessionLocal() as db:
        user = db.scalar(select(User).where(User.email == email.lower()))
        if user is None:
            sys.exit("Користувача не знайдено")
        user.password_hash = hash_password(ask_password())
        end_all_sessions(db, user.id)  # старі сесії більше не діють
        db.commit()
    print("Пароль змінено, усі сесії користувача завершено")


def required(name: str, min_length: int = 12) -> str:
    value = os.environ.get(name, "")
    if len(value) < min_length:
        sys.exit(f"Задай {name} (щонайменше {min_length} символів)")
    return value


def init_db() -> None:
    """Готує нову БД на хостингу. Повторний запуск нічого не очищає й не наповнює вдруге.

    Підключається як власник схеми (LINKUP_OWNER_DATABASE_URL). Якщо змінну не задано, нічого
    не робить: після першого розгортання її варто видалити, щоб застосунок не мав пароля власника.
    Перший раз в одній транзакції виконує schema.sql, views.sql і seed.sql, замінює відомий
    пароль демо-людей на LINKUP_DEMO_PASSWORD, створює адміністратора, роль linkup_app і її права.
    """
    owner_url = os.environ.get("LINKUP_OWNER_DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    if not owner_url:
        print("init-db: LINKUP_OWNER_DATABASE_URL не задано — пропускаю")
        return
    db_dir = Path(__file__).parent / "db"
    with psycopg.connect(owner_url) as conn:
        if conn.execute("SELECT to_regclass('public.users')").fetchone()[0] is not None:
            print("init-db: схема вже існує — дані не змінюю")
            return
        demo_password = required("LINKUP_DEMO_PASSWORD")
        admin_email = required("LINKUP_ADMIN_EMAIL", 6).lower()
        admin_password = required("LINKUP_ADMIN_PASSWORD")
        app_password = required("LINKUP_DB_APP_PASSWORD", 16)
        for name in ("schema.sql", "views.sql", "seed.sql"):
            conn.execute((db_dir / name).read_text(encoding="utf-8"))
        conn.execute("UPDATE users SET password_hash = %s WHERE email LIKE '%%@demo.linkup'", (hash_password(demo_password),))
        conn.execute(
            "INSERT INTO users (email, password_hash, name, birth_date, role) VALUES (%s, %s, 'Адміністратор', '1990-01-01', 'admin')",
            (admin_email, hash_password(admin_password)),
        )
        role_exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = 'linkup_app'").fetchone()
        command = "ALTER ROLE linkup_app LOGIN PASSWORD {}" if role_exists else "CREATE ROLE linkup_app LOGIN PASSWORD {}"
        try:
            conn.execute(sql.SQL(command).format(sql.Literal(app_password)))
        except psycopg.errors.InsufficientPrivilege:
            # Виняток усередині with скасовує всю транзакцію: база лишається порожньою.
            sys.exit("init-db: користувач БД не може створювати ролі (немає права CREATEROLE). Нічого не змінено.")
        conn.execute((db_dir / "grants.sql").read_text(encoding="utf-8"))
    print("init-db: схему, демо-дані, адміністратора й роль linkup_app створено")


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    if command == "create-admin" and len(args) == 3:
        create_admin(*args)
    elif command == "reset-password" and len(args) == 1:
        reset_password(*args)
    elif command == "init-db" and not args:
        init_db()
    else:
        print(__doc__)
