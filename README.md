# LinkUp

**Вебзастосунок для пошуку компанії на спільні справи у Львові** — настолки, біг, кіно, прогулянки. Людина створює план («субота, 18:00, настолки, 4 місця») або подає заявку на чужий, шукає людей за віком, районом і спільними інтересами, дружить і листується.

Курсова робота з дисципліни «Бази даних» (тема: «Вебзастосунок для пошуку користувачів для спільних активностей за заданими критеріями»). Головне в проєкті — реляційна база PostgreSQL; вебчастина показує, як вона працює в реальному застосунку.

**Демоверсія:** https://linkup-2xl2.onrender.com (Render, безкоштовний тариф: після простою сайт прокидається близько хвилини; [інструкція](docs/DEPLOYMENT.md)). Дані в ній синтетичні, реєстрація — за кодом запрошення.

![Головна сторінка](docs/screenshots/home-light.webp)

| Каталог планів на карті | Сторінка плану (темна тема) |
| --- | --- |
| ![Карта планів](docs/screenshots/explore-map-light.webp) | ![План](docs/screenshots/activity-dark.webp) |

![Профіль людини з відсотком збігу інтересів](docs/screenshots/profile-light.webp)

| Пошук людей (телефон) | Повідомлення (телефон, темна тема) |
| --- | --- |
| ![Люди](docs/screenshots/people-mobile.webp) | ![Повідомлення](docs/screenshots/messages-mobile-dark.webp) |

## Можливості

- Реєстрація й вхід; профіль з районом, інтересами й аватаром (іншим показується вік, а не дата народження).
- Плани: створення й редагування, точка зустрічі на карті, пошук за назвою, категорією, районом і датою, карта Leaflet/OpenStreetMap.
- Заявки на участь: організатор приймає чи відхиляє; останнє місце не можна віддати двічі (`SELECT … FOR UPDATE`). Точне місце бачать лише організатор і прийняті учасники.
- Пошук людей з відсотком збігу інтересів (коефіцієнт Жаккара в SQL-представленні).
- Друзі, особисті повідомлення між друзями, сповіщення (створює тригер у БД).
- Адмінпанель: статистика, блокування, плани, категорії та інтереси.
- Світла й темна теми, адаптивний інтерфейс від 320 px, доступність з клавіатури.

Вимоги FR-01–FR-15 і перевірка кожної — [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Технології

PostgreSQL 17 · Python 3.14 · FastAPI · SQLAlchemy 2 · psycopg 3 · Argon2id · Pillow · HTML/CSS/JavaScript (ES-модулі, без збирача) · Leaflet 1.9 · Docker Compose · pytest · Playwright (браузерні перевірки).

## База даних

12 таблиць у 3НФ, 4 представлення, 1 тригер, обмеження цілісності (`PRIMARY KEY`, `FOREIGN KEY` з `CASCADE`/`RESTRICT`/`SET NULL`, `UNIQUE`, `CHECK`), індекси під пошук, транзакції з блокуванням рядків і advisory-блокуваннями. Вебзастосунок працює під окремою роллю `linkup_app` з мінімальними правами.

```mermaid
erDiagram
    districts |o--o{ users : "живе в"
    districts ||--o{ activities : "проходить у"
    categories ||--o{ activities : "категорія"
    users ||--o{ activities : "організовує"
    users ||--o{ user_interests : ""
    interests ||--o{ user_interests : ""
    users ||--o{ join_requests : "подає"
    activities ||--o{ join_requests : "отримує"
    users ||--o{ friendships : "дружить"
    users ||--o{ messages : "пише"
    users ||--o{ notifications : "отримує"
    activities |o--o{ notifications : "про план"
    users ||--o{ sessions : "входить"
```

Спрощена схема (без `login_attempts` і подвійних зв'язків `friendships`, `messages`, `notifications.actor_id`); повна ER-діаграма з атрибутами, ключами й поясненнями — [docs/DATABASE.md](docs/DATABASE.md). Транзакції — [docs/TRANSACTIONS.md](docs/TRANSACTIONS.md), SQL-демонстрація в DBeaver — [docs/DBEAVER_DEMO.md](docs/DBEAVER_DEMO.md) і [`db/demo.sql`](db/demo.sql).

## Структура

```
db/            schema.sql (таблиці, обмеження, індекси, тригер) · views.sql · seed.sql (синтетичні дані)
               grants.sql (права linkup_app) · app_role.sh · demo.sql (запити для DBeaver)
app/           main.py (заголовки безпеки, ліміти) · config.py · db.py · models.py · schemas.py · security.py
app/routers/   auth · profile · people · activities · requests · friends · messages · notifications · admin · catalog
app/static/    index.html · app.js · js/{api.js, core, components, pages} · css · vendor/leaflet · fonts
tests/         pytest на PostgreSQL · tests/frontend (node --test)
docs/          DATABASE · TRANSACTIONS · DBEAVER_DEMO · API · SECURITY · TESTING · REQUIREMENTS · DECISIONS · DEPLOYMENT
manage.py      create-admin · reset-password · init-db
Dockerfile     образ для Docker Compose і Render
```

## Локальний запуск

Потрібен Docker Desktop.

```sh
cp .env.example .env          # і впиши два довгі випадкові паролі
docker compose up --build -d --wait
start http://127.0.0.1:8780   # macOS: open, Linux: xdg-open
```

Під час першого запуску PostgreSQL сам виконує `db/schema.sql`, `db/views.sql`, `db/seed.sql`, `db/app_role.sh` і `db/grants.sql`. Демо-люди (синтетичні): `olena`, `taras`, `iryna`, `maksym`, `sofia`, `andrii`, `marta`, `yurii` — адреса `<ім'я>@demo.linkup`, пароль `demo-pass-2026` (**лише локально**; на хостингу його замінює `init-db`).

Адміністратора створює команда (пароль запитується двічі й не потрапляє в історію терміналу):

```sh
docker compose exec app python manage.py create-admin admin@demo.linkup "Адміністратор" 1995-01-15
docker compose exec app python manage.py reset-password olena@demo.linkup   # новий пароль і завершення всіх сесій
```

Зупинка — `docker compose down` (дані залишаються в томі). Почати з чистої бази — `docker compose down -v` і знову `up`.

**DBeaver:** Host `127.0.0.1`, Port `5433`, Database `linkup_study`, User `linkup_owner`, Password — `POSTGRES_PASSWORD` з `.env`.

## Тести

```sh
python -m venv .venv && .venv/Scripts/pip install -r requirements-dev.txt
LINKUP_TEST_SERVER="postgresql://linkup_owner:<POSTGRES_PASSWORD>@127.0.0.1:5433" .venv/Scripts/python -m pytest -q tests
node --test tests/frontend
```

98 тестів pytest на справжньому PostgreSQL (окрема база `linkup_test`, застосунок під роллю `linkup_app`) і 16 тестів JavaScript. Докладніше — [docs/TESTING.md](docs/TESTING.md).

## Документація

- [Посібник для захисту](STUDENT_GUIDE.md) — що показати й як пояснити базу даних.
- [База даних](docs/DATABASE.md) · [Транзакції](docs/TRANSACTIONS.md) · [Демонстрація в DBeaver](docs/DBEAVER_DEMO.md)
- [API](docs/API.md) · [Безпека](docs/SECURITY.md) · [Тестування](docs/TESTING.md) · [Вимоги](docs/REQUIREMENTS.md) · [Рішення](docs/DECISIONS.md)
- [Розгортання на Render](docs/DEPLOYMENT.md) · [Дизайн-система](docs/design/DESIGN_SYSTEM.md) · [Історія змін](docs/CHANGELOG.md)

## Ліцензії та атрибуція

- Код LinkUp — автор проєкту. Ліцензію для повторного використання коду автор не визначав; без неї всі права належать автору.
- [Leaflet](https://leafletjs.com) 1.9.4 — BSD 2-Clause (`app/static/vendor/leaflet-1.9.4/LICENSE`).
- Шрифти Unbounded і Commissioner — SIL Open Font License 1.1 (`app/static/fonts/OFL-*.txt`).
- Іконки [Lucide](https://lucide.dev) — ISC (`app/static/LICENSE-lucide.txt`).
- Фото Стрийського парку — Galvm, Wikimedia Commons, CC BY-SA 4.0 (`app/static/img/photos/CREDITS.txt`).
- Картографічні дані © учасники [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL); тайли — сервери OpenStreetMap.
- **Інструменти.** Код і документацію створено разом з AI-асистентами Claude Code (Anthropic) та Codex (OpenAI) за рішеннями й вимогами автора; автор перевіряв роботу й запускав тести.

Повна версія з анкетою, відгуками, скаргами й груповими чатами збережена в тегах `v0.9.0-functional` і `v0.9.1-urban-design`.
