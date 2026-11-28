"""Заповнює чисту БД демонстраційними категоріями, інтересами й активностями."""
from datetime import datetime, timedelta
from sqlalchemy import select
from app.database import Base, engine, SessionLocal
from app.models import Category, Interest, User, Activity
from app.main import hash_password

Base.metadata.create_all(engine)
db=SessionLocal()
try:
    categories=["Спорт","Кіно","Навчання","Прогулянки","Настільні ігри","Подорожі","Музика"]
    interests=["Біг","Футбол","Кіно","Програмування","Подорожі","Настільні ігри","Музика","Фотографія"]
    for name in categories:
        if not db.scalar(select(Category).where(Category.name==name)): db.add(Category(name=name))
    for name in interests:
        if not db.scalar(select(Interest).where(Interest.name==name)): db.add(Interest(name=name))
    db.flush()
    if not db.scalar(select(User).where(User.email=="demo@linkup.local")):
        demo=User(name="Олена",email="demo@linkup.local",password_hash=hash_password("demo12345"),city="Львів",bio="Люблю активні вихідні й нові знайомства.")
        demo.interests=list(db.scalars(select(Interest).where(Interest.name.in_(["Кіно","Прогулянки","Фотографія"]))))
        db.add(demo); db.flush()
        samples=[("Вечірня прогулянка центром","Прогулянка й кава в хорошій компанії.","Прогулянки","площа Ринок",2),
                 ("Настільні ігри в суботу","Збираємо компанію на кілька партій.","Настільні ігри","Книгарня-кав'ярня",4),
                 ("Перегляд нового фільму","Шукаю компанію для походу в кіно.","Кіно","Forum Lviv",3)]
        for index,(title,description,category,location,days) in enumerate(samples):
            db.add(Activity(host_id=demo.id,category_id=db.scalar(select(Category.id).where(Category.name==category)),title=title,description=description,city="Львів",location=location,starts_at=datetime.now()+timedelta(days=days,hours=18),max_participants=5-index))
    db.commit()
    print("Seed готовий. Демо: demo@linkup.local / demo12345")
finally: db.close()
