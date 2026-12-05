"""Службові команди для адміністратора сервера.

    python manage.py create-admin ПОШТА ІМ'Я ДАТА_НАРОДЖЕННЯ   # напр. admin@linkup.local Адмін 1990-01-01
    python manage.py reset-password ПОШТА

Пароль вводиться з клавіатури й не показується на екрані. У БД зберігається лише хеш Argon2id.
Без підтвердження email це єдиний спосіб відновити доступ до облікового запису.
"""

import sys
from datetime import date
from getpass import getpass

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


if __name__ == "__main__":
    command, *args = sys.argv[1:] or ["help"]
    if command == "create-admin" and len(args) == 3:
        create_admin(*args)
    elif command == "reset-password" and len(args) == 1:
        reset_password(*args)
    else:
        print(__doc__)
