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
from psycopg.conninfo import conninfo_to_dict
from sqlalchemy import select

from backend.db import SessionLocal
from backend.models import User
from backend.security import end_all_sessions, hash_password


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


APP_ROLE = "linkup_app"


def sync_app_role(conn: psycopg.Connection, app_password: str) -> None:
    """Створює роль linkup_app або оновлює її пароль і заново видає права з grants.sql.

    Таблиць і записів не змінює: лише атрибут LOGIN, пароль ролі та права доступу.
    Нових атрибутів (SUPERUSER, CREATEDB, CREATEROLE) роль не отримує.
    """
    role_exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (APP_ROLE,)).fetchone()
    if role_exists:
        command = "ALTER ROLE {} WITH LOGIN PASSWORD {}"
    else:
        command = "CREATE ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE PASSWORD {}"
    try:
        conn.execute(sql.SQL(command).format(sql.Identifier(APP_ROLE), sql.Literal(app_password)))
    except psycopg.errors.InsufficientPrivilege:
        # Виняток усередині with скасовує всю транзакцію: база лишається без змін.
        sys.exit("init-db: користувач БД не може створити чи змінити роль linkup_app (немає права CREATEROLE). Нічого не змінено.")
    conn.execute((Path(__file__).parent / "db" / "grants.sql").read_text(encoding="utf-8"))


def check_app_access(owner_url: str, app_password: str) -> None:
    """Перевіряє, що linkup_app входить з LINKUP_DB_APP_PASSWORD і не має зайвих привілеїв."""
    try:
        with psycopg.connect(owner_url, user=APP_ROLE, password=app_password, connect_timeout=10) as conn:
            superuser, createrole, createdb, bypassrls = conn.execute(
                "SELECT rolsuper, rolcreaterole, rolcreatedb, rolbypassrls FROM pg_roles WHERE rolname = current_user"
            ).fetchone()
            can_read = conn.execute("SELECT has_table_privilege('users', 'SELECT')").fetchone()[0]
    except psycopg.OperationalError:
        sys.exit("init-db: linkup_app не може увійти з паролем LINKUP_DB_APP_PASSWORD")
    if superuser or createrole or createdb or bypassrls:
        sys.exit("init-db: роль linkup_app має зайві привілеї (SUPERUSER, CREATEROLE, CREATEDB або BYPASSRLS)")
    if not can_read:
        sys.exit("init-db: роль linkup_app не має прав на таблиці")

    # Застосунок підключається за DATABASE_URL: користувач і пароль мають збігатися з перевіреними.
    app_url = os.environ.get("DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    if app_url:
        params = conninfo_to_dict(app_url)
        if params.get("user") == APP_ROLE and params.get("password") != app_password:
            sys.exit("init-db: пароль у DATABASE_URL не збігається з LINKUP_DB_APP_PASSWORD")


def init_db() -> None:
    """Готує БД на хостингу. Повторний запуск не очищає й не наповнює таблиці вдруге.

    Підключається як власник схеми (LINKUP_OWNER_DATABASE_URL). Якщо змінну не задано, нічого
    не робить: після розгортання її варто видалити, щоб застосунок не мав пароля власника.
    Перший раз в одній транзакції виконує schema.sql, views.sql і seed.sql, замінює відомий
    пароль демо-людей на LINKUP_DEMO_PASSWORD, створює адміністратора, роль linkup_app і її права.
    Якщо схема вже є, а LINKUP_DB_APP_PASSWORD задано, лише відновлює роль linkup_app: її пароль
    і права з grants.sql. Наприкінці перевіряє, що linkup_app входить з цим паролем.
    """
    owner_url = os.environ.get("LINKUP_OWNER_DATABASE_URL", "").replace("postgresql+psycopg://", "postgresql://")
    if not owner_url:
        print("init-db: LINKUP_OWNER_DATABASE_URL не задано — пропускаю")
        return
    db_dir = Path(__file__).parent / "db"
    with psycopg.connect(owner_url) as conn:
        if conn.execute("SELECT to_regclass('public.users')").fetchone()[0] is not None:
            if not os.environ.get("LINKUP_DB_APP_PASSWORD"):
                print("init-db: схема вже існує — дані не змінюю")
                return
            app_password = required("LINKUP_DB_APP_PASSWORD", 16)
            sync_app_role(conn, app_password)
            message = "init-db: схема вже існує — дані не змінюю; пароль і права linkup_app синхронізовано"
        else:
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
            sync_app_role(conn, app_password)
            message = "init-db: схему, демо-дані, адміністратора й роль linkup_app створено"
    check_app_access(owner_url, app_password)
    print(message)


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
