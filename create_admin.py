"""Інтерактивно створює адміністратора або безпечно підвищує існуючий акаунт."""
from getpass import getpass
from sqlalchemy import select
from app.database import engine, prepare_sqlite, SessionLocal
from app.main import hash_password
from app.database import utc_now
from app.models import User

if engine.dialect.name == "sqlite":
    prepare_sqlite()
email=input("Email адміністратора: ").strip().lower()
password=getpass("Пароль (мінімум 12 символів): ")
if len(password)<12:
    raise SystemExit("Пароль закороткий. Потрібно щонайменше 12 символів.")
name=input("Ім’я адміністратора: ").strip() or "Адміністратор"
db=SessionLocal()
try:
    user=db.scalar(select(User).where(User.email==email))
    if user:
        user.role="admin";user.password_hash=hash_password(password);user.token_version+=1
        user.email_verified_at=user.email_verified_at or utc_now()  # адресу вводить оператор сервера
        print("Існуючий акаунт оновлено. Старі токени цього акаунта відкликано.")
    else:
        db.add(User(name=name,email=email,password_hash=hash_password(password),role="admin",email_verified_at=utc_now()))
        print("Адміністратора створено.")
    db.commit()
finally:
    db.close()
