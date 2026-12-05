# Передача роботи Claude Code

## Навчальна версія (гілка feature/academic-simplification)

- **Стек:** FastAPI, SQLAlchemy 2, psycopg 3, PostgreSQL 17, HTML/CSS/JavaScript без збирача. Docker Compose-проєкт `linkup-study` з двома сервісами (`db`, `app`).
- **Схема:** `db/schema.sql` (12 таблиць, тригер), `db/views.sql` (4 представлення), `db/seed.sql` (синтетичні дані), `db/app_role.sh` (роль `linkup_app` з обмеженими правами). Файли виконуються під час першої ініціалізації тому БД.
- **Backend:** `app/routers/*` — по одному файлу на розділ API; `app/security.py` — паролі (Argon2id), сесії (HttpOnly cookie, у БД лише SHA-256 токена), CSRF, ліміт входу.
- **Frontend:** `app/static/app.js` (маршрути), `js/api.js` (єдиний клієнт), `js/pages/*`, `js/components/*`, `js/core/*`.
- **Тести:** `tests/*.py` на окремій тестовій БД `linkup_test`, `tests/frontend/*.mjs` (`node --test tests/frontend`). Результати — [TESTING.md](TESTING.md).
- **Документація:** [DATABASE](DATABASE.md), [TRANSACTIONS](TRANSACTIONS.md), [API](API.md), [SECURITY](SECURITY.md), [STUDENT_GUIDE](../STUDENT_GUIDE.md).

## Межі відповідальності

Claude Code реалізував навчальну версію за погодженням власника (повідомлення «LINKUP — ACADEMIC SIMPLIFICATION: IMPLEMENTATION APPROVED», 05.12.2026): дозволені файли — увесь репозиторій на цій гілці; зміна контрактів API і схеми — за рішеннями Р1–Р12; власник схеми — Claude Code у межах `db/*.sql`. Merge, push і deployment виконуються лише за окремим рішенням власника; публічне розгортання потребує окремої перевірки безпеки.

## Критерії приймання

- Усі тести pytest на PostgreSQL і node-тести проходять.
- Основні сценарії працюють у браузері на мобільній і настільній ширині в обох темах без помилок консолі та порушень CSP.
- Стек `linkup-claude`, його БД і томи не змінені.
