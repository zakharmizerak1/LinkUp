"""Заповнює чисту БД демонстраційними категоріями, інтересами й активностями."""
from argparse import ArgumentParser
from datetime import timedelta
from sqlalchemy import select
from app.database import engine, prepare_sqlite, SessionLocal, utc_now
from app.models import DISTRICT_CENTERS, Activity, Category, Conversation, Interest, User, districts, goals
from app.main import hash_password

parser = ArgumentParser()
parser.add_argument("--catalog-only", action="store_true", help="Add catalog data without demo accounts.")
args = parser.parse_args()
if engine.dialect.name == "sqlite":
    prepare_sqlite()
elif not args.catalog_only:
    parser.error("Use --catalog-only with PostgreSQL.")
db=SessionLocal()
try:
    categories=["Спорт","Кіно","Навчання","Прогулянки","Настільні ігри","Подорожі","Музика"]
    interests=["Біг","Футбол","Кіно","Програмування","Подорожі","Настільні ігри","Музика","Фотографія"]
    for name in categories:
        if not db.scalar(select(Category).where(Category.name==name)): db.add(Category(name=name))
    for name in interests:
        if not db.scalar(select(Interest).where(Interest.name==name)): db.add(Interest(name=name))
    existing_goals = set(db.scalars(select(goals.c.name)))
    for name in ("Знайти друзів", "Знайти компанію для активностей", "Познайомитися з людьми зі спільними інтересами"):
        if name not in existing_goals:
            db.execute(goals.insert().values(name=name))
    existing_districts = set(db.scalars(select(districts.c.name)))
    for name in ("Галицький", "Залізничний", "Личаківський", "Сихівський", "Франківський", "Шевченківський"):
        if name not in existing_districts:
            db.execute(districts.insert().values(name=name, center_lat=DISTRICT_CENTERS[name][0], center_lon=DISTRICT_CENTERS[name][1]))
    db.flush()
    if not args.catalog_only and not db.scalar(select(User).where(User.email=="demo@linkup.local")):
        demo=User(name="Олена",email="demo@linkup.local",password_hash=hash_password("demo12345"),city="Львів",email_verified_at=utc_now(),bio="Люблю активні вихідні й нові знайомства.")
        demo.interests=list(db.scalars(select(Interest).where(Interest.name.in_(["Кіно","Прогулянки","Фотографія"]))))
        db.add(demo); db.flush()
        samples=[("Вечірня прогулянка центром","Прогулянка й кава в хорошій компанії.","Прогулянки","площа Ринок",2),
                 ("Настільні ігри в суботу","Збираємо компанію на кілька партій.","Настільні ігри","Книгарня-кав'ярня",4),
                 ("Перегляд нового фільму","Шукаю компанію для походу в кіно.","Кіно","Forum Lviv",3)]
        for index,(title,description,category,location,days) in enumerate(samples):
            activity = Activity(host_id=demo.id,category_id=db.scalar(select(Category.id).where(Category.name==category)),title=title,description=description,city="Львів",location=location,starts_at=utc_now()+timedelta(days=days,hours=18),max_participants=5-index)
            db.add(activity)
            activity.conversation = Conversation()
    db.commit()
    if not args.catalog_only: print("Seed готовий. Демо: demo@linkup.local / demo12345")
finally: db.close()
