# LinkUp — навчальна версія

Курсова робота з дисципліни «Бази даних»: вебзастосунок для пошуку людей для спільних активностей у Львові за заданими критеріями (категорія, район, дата, вік, спільні інтереси).

**Стек:** PostgreSQL 17 · Python 3.14 · FastAPI · SQLAlchemy 2 · psycopg 3 · HTML/CSS/JavaScript без збирача · Leaflet/OpenStreetMap · Docker Compose (2 сервіси).

> Версія призначена для локальної демонстрації. Вона не готова до публічного використання без окремої перевірки безпеки (немає підтвердження email і HTTPS).

## Запуск за 3 команди

Потрібен Docker Desktop.

```sh
cp .env.example .env          # і впиши два довгі випадкові паролі
docker compose up --build -d --wait
start http://127.0.0.1:8780   # macOS: open, Linux: xdg-open
```

Під час першого запуску PostgreSQL сам виконує `db/schema.sql`, `db/views.sql`, `db/seed.sql`, `db/app_role.sh` і `db/grants.sql`. Демо-користувачі (синтетичні): `olena`, `taras`, `iryna`, `maksym`, `sofia`, `andrii`, `marta`, `yurii` — адреса `<ім'я>@demo.linkup`, пароль `demo-pass-2026`.

Адміністратора створює команда (пароль запитується двічі й не потрапляє в історію терміналу):

```sh
docker compose exec app python manage.py create-admin admin@demo.linkup "Адміністратор" 1995-01-15
docker compose exec app python manage.py reset-password olena@demo.linkup   # новий пароль і завершення всіх сесій
```

Зупинка — `docker compose down` (дані залишаються в томі `linkup-study_pgdata`). Почати з чистої бази — `docker compose down -v` і знову `up`.

## Підключення DBeaver

| Поле | Значення |
| --- | --- |
| Host / Port | `127.0.0.1` / `5433` |
| Database | `linkup_study` |
| User | `linkup_owner` (власник схеми) |
| Password | `POSTGRES_PASSWORD` з `.env` |

Готові запити для демонстрації — [`db/demo.sql`](db/demo.sql), порядок показу — [docs/DBEAVER_DEMO.md](docs/DBEAVER_DEMO.md). Скрипт не змінює даних: запис лише всередині `BEGIN … ROLLBACK`. Вебзастосунок підключається окремою роллю `linkup_app` з мінімальними правами ([`db/grants.sql`](db/grants.sql)): лише потрібні дії з даними, без зміни схеми.

## Структура

```
db/            schema.sql (12 таблиць, тригер) · views.sql (4 VIEW) · seed.sql · demo.sql · app_role.sh · grants.sql
app/           main.py · config.py · db.py · models.py · schemas.py · security.py
app/routers/   auth · profile · people · activities · requests · friends · messages · notifications · admin · catalog
app/static/    index.html · app.js · js/{api.js, core, components, pages} · css · vendor/leaflet
tests/         pytest на PostgreSQL · tests/frontend (node --test)
docs/          DATABASE · TRANSACTIONS · API · SECURITY · TESTING · REQUIREMENTS · DECISIONS
manage.py      create-admin, reset-password
```

## Тести

```sh
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
LINKUP_TEST_SERVER="postgresql://linkup_owner:<POSTGRES_PASSWORD>@127.0.0.1:5433" .venv/Scripts/python -m pytest -q tests
node --test tests/frontend
```

Тести створюють окрему базу `linkup_test`, запускають застосунок під роллю `linkup_app` і не чіпають `linkup_study`. Докладніше — [docs/TESTING.md](docs/TESTING.md).

## Документація

- [Пояснення для студента](STUDENT_GUIDE.md) — що показати й що сказати на захисті.
- [База даних](docs/DATABASE.md) — ER-діаграма, ключі, зв'язки, 3НФ, обмеження, індекси, представлення, тригер.
- [Транзакції](docs/TRANSACTIONS.md) — атомарне прийняття останнього місця, ліміт входу, прийняття дружби.
- [Демонстрація в DBeaver](docs/DBEAVER_DEMO.md) — покроково: підключення, ER-діаграма, JOIN, GROUP BY, тригер, транзакція, EXPLAIN.
- [API](docs/API.md) · [Безпека](docs/SECURITY.md) · [Тестування](docs/TESTING.md) · [Вимоги](docs/REQUIREMENTS.md) · [Рішення Р1–Р12](docs/DECISIONS.md)

Повна версія з анкетою, відгуками, скаргами й груповими чатами збережена в тегах `v0.9.0-functional` і `v0.9.1-urban-design`.
