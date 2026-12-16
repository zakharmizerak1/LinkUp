# LinkUp

<p align="center">
  <img src="docs/assets/banner.webp" alt="LinkUp – компанія на спільні справи у Львові" width="100%">
</p>

<p align="center">
  <a href="https://linkup-2x12.onrender.com"><b>Відкрити демоверсію →</b></a>
  &nbsp;·&nbsp; <a href="docs/DATABASE.md">База даних</a>
  &nbsp;·&nbsp; <a href="docs/DEPLOYMENT.md">Розгортання</a>
</p>

**LinkUp** – вебзастосунок для пошуку компанії на спільні справи у Львові: настолки, біг, кіно, прогулянки. Людина створює план («субота, 18:00, настолки, 4 місця») або подає заявку на чужий, шукає людей за віком, районом і спільними інтересами, дружить і листується.

Курсова робота з дисципліни «Бази даних» на тему «Вебзастосунок для пошуку користувачів для спільних активностей за заданими критеріями». Головне в проєкті – реляційна база PostgreSQL. Вебчастина показує, як ця база працює в реальному застосунку.

Демоверсія: https://linkup-2x12.onrender.com. Дані в ній синтетичні, реєстрація можлива лише з кодом запрошення.

![Головна сторінка](docs/screenshots/home-light.webp)

## Автор і загальна інформація

- **Автор** – Мізерак Захар Володимирович, група ФеП-21.
- **Керівник** – Мисюк Роман Володимирович, кандидат технічних наук, доцент.
- **Львівський національний університет імені Івана Франка**, факультет електроніки та комп’ютерних технологій, кафедра системного проектування.
- **F2 Інженерія програмного забезпечення**, 2 курс, 3 семестр, Львів, 2026.
- Тип проєкту – односторінковий вебзастосунок із REST API. Мови – Python, JavaScript, SQL і PL/pgSQL.
- Гілка `release/public-demo`. Документацію перевірено 16.12.2026.

## Функціонал

- Реєстрація та вхід; профіль з районом, інтересами й аватаром. Іншим людям показується вік, а не дата народження.
- Плани: створення й редагування, точка зустрічі на карті, пошук за назвою, категорією, районом і датою, карта Leaflet/OpenStreetMap.
- Заявки на участь: організатор приймає або відхиляє. Останнє місце не можна віддати двічі (`SELECT … FOR UPDATE`). Точне місце бачать лише організатор і прийняті учасники.
- Пошук людей з відсотком збігу інтересів (коефіцієнт Жаккара в SQL-представленні).
- Друзі, особисті повідомлення між друзями, сповіщення (їх створює тригер у базі).
- Адмінпанель: статистика, блокування людей, плани, категорії та інтереси.
- Світла й темна теми, адаптивний інтерфейс від 320 px, керування з клавіатури.

Вимоги FR-01–FR-15 і перевірка кожної – у [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md).

## Технології

| Шар | Що використано |
| --- | --- |
| База даних | PostgreSQL 17 |
| Сервер | Python 3.14, FastAPI, SQLAlchemy 2, psycopg 3, Argon2id, Pillow |
| Інтерфейс | HTML, CSS, JavaScript (ES-модулі без збирача), Leaflet 1.9 |
| Запуск | Docker Compose локально, Render (Docker) для демоверсії |
| Тести | pytest на справжньому PostgreSQL, `node --test`, Playwright для перевірки в браузері |

## Архітектура

```mermaid
flowchart LR
    B["Браузер<br/>HTML · CSS · JS-модулі"] -- "JSON через /api" --> F["FastAPI<br/>маршрути, перевірка даних, сесії"]
    F -- "SQLAlchemy, роль linkup_app" --> P[("PostgreSQL<br/>таблиці, представлення, тригер")]
    B -. "тайли карти" .-> O["OpenStreetMap"]
```

Сервер віддає статичний інтерфейс і JSON API з одного процесу. Локально застосунок працює під роллю `linkup_app`, яка має лише потрібні права (`db/grants.sql`) і не може змінювати схему.

## База даних

12 таблиць у третій нормальній формі, 4 представлення, 1 тригер. Обмеження цілісності: `PRIMARY KEY`, `FOREIGN KEY` з `CASCADE`, `RESTRICT` і `SET NULL`, `UNIQUE`, `CHECK`. Є індекси під пошук, транзакції з блокуванням рядків і advisory-блокування.

| Об'єкт | Призначення |
| --- | --- |
| `users`, `districts`, `interests`, `user_interests` | люди, райони, інтереси (зв'язок M:N) |
| `activities`, `categories`, `join_requests` | плани, категорії, заявки на участь |
| `friendships`, `messages`, `notifications` | дружба, повідомлення, сповіщення |
| `sessions`, `login_attempts` | сесії входу й невдалі спроби для ліміту |
| `v_activity_capacity`, `v_user_match`, `v_interest_counts`, `v_admin_stats` | вільні місця, збіг інтересів, популярність інтересів, статистика |
| тригер `join_requests_notify` | сповіщення про нову заявку й рішення організатора |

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

Тут показано спрощену схему: без `login_attempts` і без других зв'язків `friendships`, `messages` і `notifications.actor_id`. Повна ER-діаграма з атрибутами – у [docs/DATABASE.md](docs/DATABASE.md) і [зображенні](docs/screenshots/er-diagram.webp). Транзакції описано в [docs/TRANSACTIONS.md](docs/TRANSACTIONS.md), SQL-демонстрацію в DBeaver – у [docs/DBEAVER_DEMO.md](docs/DBEAVER_DEMO.md) і [`db/demo.sql`](db/demo.sql).

## Скриншоти

| Каталог планів на карті | Сторінка плану, темна тема |
| --- | --- |
| ![Карта планів](docs/screenshots/explore-map-light.webp) | ![Сторінка плану](docs/screenshots/activity-dark.webp) |

| Профіль людини зі збігом інтересів | Пошук людей, телефон | Повідомлення, телефон |
| --- | --- | --- |
| ![Профіль](docs/screenshots/profile-light.webp) | ![Люди](docs/screenshots/people-mobile.webp) | ![Повідомлення](docs/screenshots/messages-mobile-dark.webp) |

## Структура файлів

```
LinkUp/
├── backend/            сервер на FastAPI (Python-пакет)
│   ├── main.py         застосунок: заголовки безпеки, ліміти запитів, роздача frontend
│   ├── config.py       налаштування зі змінних середовища
│   ├── db.py           підключення до PostgreSQL (SQLAlchemy)
│   ├── models.py       ORM-моделі таблиць
│   ├── schemas.py      перевірка вхідних даних API (Pydantic)
│   ├── security.py     паролі, сесії, CSRF, ліміти входу
│   └── routers/        маршрути API: auth, profile, people, activities, requests,
│                       friends, messages, notifications, admin, catalog
├── frontend/           односторінковий інтерфейс, сервер віддає його за адресою /static/
│   ├── index.html      єдина HTML-сторінка
│   ├── app.js          точка входу: таблиця маршрутів сторінок
│   ├── theme-init.js   тема до першого малювання сторінки
│   ├── js/             api.js, core/ (роутер, DOM, формати), components/, pages/
│   ├── css/            токени, базові стилі, компоненти, розкладка
│   ├── fonts/  img/    шрифти й фото з ліцензіями
│   └── vendor/         Leaflet 1.9.4
├── db/                 SQL: schema, views, seed, grants, роль застосунку, демонстраційні запити
├── tests/
│   ├── backend/        pytest на справжньому PostgreSQL
│   └── frontend/       тести JavaScript (node --test)
├── docs/               документація, діаграми, скриншоти, посібник для захисту
├── .vscode/            налаштування VS Code для проєкту
├── manage.py           службові команди: init-db, create-admin, reset-password
├── Dockerfile          образ для Docker Compose і Render
├── compose.yaml        локальний запуск: PostgreSQL і застосунок
└── requirements*.txt   залежності Python (робочі й для тестів)
```

`backend/` і `frontend/` розділено за мовою й місцем виконання: Python працює на сервері, HTML, CSS і JavaScript – у браузері. Адреси статичних файлів не змінилися (`/static/...`), тож інтерфейс і API працюють як раніше.

## Запуск з нуля

Потрібен Docker Desktop із Compose v2. Запустіть Docker Desktop і дочекайтеся готовності рушія. Для клонування потрібні Git і доступ до репозиторію. Якщо маєте ZIP, розпакуйте його, перейдіть у теку з `compose.yaml` і почніть із `docker compose version`.

```sh
git clone -b release/public-demo https://github.com/zakharmizerak1/LinkUp.git
cd LinkUp
docker compose version
cp -n .env.example .env
```

### Конфігурація середовища

У новому `.env` задайте різні довгі випадкові значення з латинських літер і цифр для `POSTGRES_PASSWORD` (власник БД) та `LINKUP_DB_APP_PASSWORD` (сервер застосунку). Не публікуйте цей файл. Порти `LINKUP_PORT` і `LINKUP_DB_PORT` за замовчуванням дорівнюють 8780 і 5433. Змінні хостингу для локального запуску не потрібні.

```sh
docker compose up --build -d --wait
docker compose ps
curl -fsS http://127.0.0.1:8780/api/health
```

Образ застосунку містить залежності з `requirements.txt`. Для порожнього тому PostgreSQL виконує `db/schema.sql`, `db/views.sql`, `db/seed.sql`, `db/app_role.sh` і `db/grants.sql` саме в такому порядку. Повторний запуск зберігає наявні дані. У DBeaver виберіть PostgreSQL, вузол `127.0.0.1`, порт `5433`, базу `linkup_study`, користувача `linkup_owner` і пароль власника з вашого файлу.

Відкрийте [сайт](http://127.0.0.1:8780) або [Swagger UI](http://127.0.0.1:8780/docs). Зареєструйте локальний профіль. За потреби замініть приклад пошти, імені й дати народження власними локальними значеннями та створіть адміністратора. Команда запитує пароль двічі.

```sh
docker compose exec app python manage.py create-admin admin@linkup.local Адмін 1990-01-01
```

Для зупинки зі збереженням даних виконайте `docker compose stop`.

## Приклади REST API

За кодом обробників обидва запити без cookie повертають HTTP 200. Нижче наведено тіла відповідей.

```http
GET /api/health
```
```json
{"status":"ok"}
```
```http
GET /api/auth/session
```
```json
{"user":null,"csrf_token":null}
```

Перший запит виконує `SELECT 1`. Другий перевіряє сесію. Для змін від імені користувача клієнт передає cookie сесії та заголовок `X-CSRF-Token`. [Маршрути й права доступу](docs/API.md).

## Інструкція користувача

1. У «Планах» виберіть район і дату. Перевірте кількість місць на сторінці активності.
2. Після входу додайте інтереси до профілю. У розділі «Люди» задайте діапазон віку й порівняйте відсотки збігу.
3. Створіть майбутній план на двох. Організатор уже займає одне місце. В іншому профілі подайте заявку. Поверніться до профілю організатора, відкрийте заявки до плану й прийміть її.
4. Перевірте, що вільних місць не лишилося, а прийнятий учасник бачить адресу й сповіщення. Для листування спершу підтвердьте дружбу.

## Тестування

Для тестів окремо встановіть Python 3.14 і Node.js 22 або новіший. Команди для macOS наведено нижче. Лише для архіву здачі з маркером `__LINKUP_LOCAL_FIXTURE__` спершу підготуйте одноразову копію з тестовими даними за першим підрозділом [docs/TESTING.md](docs/TESTING.md). Перш ніж запускати pytest, налаштуйте **окремий тимчасовий PostgreSQL 17** за [інструкцією](docs/TESTING.md). Тести повторно створюють бази `linkup_test` і `linkup_init_test` та тимчасово змінюють роль на тестовому сервері.

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
node --test tests/frontend/*.test.mjs
# Лише після налаштування LINKUP_TEST_SERVER для окремого сервера
.venv/bin/python -m pytest -q tests/backend
```

Для коміту `0cda498` раніше підтверджено 101 успішний серверний тест і 16 клієнтських. 16.12.2026 повторно пройдено 16 клієнтських тестів.

## Типові проблеми та рішення

| Ознака | Дія |
| --- | --- |
| Compose вимагає змінну | Перевірте обидва поля паролів у локальному `.env` поруч із compose.yaml. |
| Порт зайнятий | Змініть відповідний порт у `.env`, повторіть запуск і скоригуйте адресу. |
| Сервіс не готовий | Перевірте `docker compose ps`, потім `docker compose logs --tail 30 db app`. Не публікуйте журнали з приватними даними. |
| Після редагування .env немає доступу | Для наявного тому потрібні початкові параметри. Зміна файла не оновлює ролі PostgreSQL. |

## Використані джерела

[PostgreSQL 17](https://www.postgresql.org/docs/17/) · [FastAPI](https://fastapi.tiangolo.com/) · [SQLAlchemy](https://docs.sqlalchemy.org/en/21/) · [Docker](https://docs.docker.com/reference/dockerfile/) · [Leaflet](https://leafletjs.com/)

## Обмеження демоверсії

Демоверсія працює на безкоштовному тарифі Render:

- після 15 хвилин без відвідувачів сервер засинає, і перше відкриття триває близько хвилини;
- завантажені аватари зберігаються без постійного диска й зникають після перезапуску або нового розгортання;
- за попередніми даними, строк дії безкоштовної бази спливає 6 січня 2027 року, після цього її треба перенести на платний тариф або відновити з резервної копії;
- реєстрація лише з кодом запрошення, підтвердження email немає.

Подробиці – у [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) і [docs/SECURITY.md](docs/SECURITY.md).

## Документація

- [Посібник для захисту](docs/STUDENT_GUIDE.md): що показати й як пояснити базу даних.
- [База даних](docs/DATABASE.md) · [Транзакції](docs/TRANSACTIONS.md) · [Демонстрація в DBeaver](docs/DBEAVER_DEMO.md)
- [API](docs/API.md) · [Безпека](docs/SECURITY.md) · [Тестування](docs/TESTING.md) · [Вимоги](docs/REQUIREMENTS.md) · [Рішення](docs/DECISIONS.md)
- [Розгортання на Render](docs/DEPLOYMENT.md) · [Дизайн-система](docs/design/DESIGN_SYSTEM.md) · [Історія змін](docs/CHANGELOG.md)

## Ліцензії та атрибуція

- Код LinkUp – автор проєкту. Ліцензію для повторного використання коду автор не визначав, тому всі права належать йому.
- [Leaflet](https://leafletjs.com) 1.9.4 – BSD 2-Clause (`frontend/vendor/leaflet-1.9.4/LICENSE`).
- Шрифти Unbounded і Commissioner – SIL Open Font License 1.1 (`frontend/fonts/OFL-*.txt`).
- Іконки [Lucide](https://lucide.dev) – ISC (`frontend/LICENSE-lucide.txt`).
- Фото Стрийського парку – Galvm, Wikimedia Commons, CC BY-SA 4.0 (`frontend/img/photos/CREDITS.txt`).
- Картографічні дані © учасники [OpenStreetMap](https://www.openstreetmap.org/copyright) (ODbL); тайли – сервери OpenStreetMap.
- **Інструменти.** Код і документацію створено разом з AI-асистентами Claude Code (Anthropic) та Codex (OpenAI) за рішеннями й вимогами автора. Автор перевіряв роботу й запускав тести.
