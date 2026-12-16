# Розгортання на Render

> Нижче описано первинне розгортання. Якщо для входу використовується `linkup_web`, а `linkup_app` має атрибут `NOLOGIN`, повторне задання `LINKUP_DB_APP_PASSWORD` під час ініціалізації може повернути `linkup_app` право входу. Див. [перевірку на тимчасовій БД](TESTING.md). Ця інструкція не призначена для повторної ініціалізації чинної бази.

Публічна версія LinkUp — демонстрація курсової роботи, а не відкрита соціальна мережа. У базі лише синтетичні дані, реєстрація можлива тільки з кодом запрошення. Локальний запуск через Docker Compose (README) від цього не змінюється.

Адреса: **https://linkup-2x12.onrender.com**. Регіон сервісів — Frankfurt.

Інструкцію складено за документацією Render станом на 07.12.2026 (Free instances, Health checks, Environment variables, Docker, Deploys, Postgres). Умови безкоштовного тарифу змінюються, тому їх варто звіряти.

## 1. Сервіси

| Сервіс Render | Тип | Тариф |
| --- | --- | --- |
| `LinkUp` | Web Service, Docker, гілка `release/public-demo` | Free |
| `linkup-db` | PostgreSQL 17 | Free |

Обидва сервіси в одному регіоні, тому застосунок підключається до бази за **Internal Database URL** (внутрішня мережа Render).

## 2. Обмеження тарифу Free

| Обмеження | Що це означає для LinkUp |
| --- | --- |
| Сервіс засинає після 15 хвилин без запитів | перше відкриття після простою триває близько хвилини; перед показом викладачу сайт варто відкрити заздалегідь |
| 750 безкоштовних годин на місяць на акаунт | для одного сервісу вистачає на весь місяць |
| Немає диска, shell і pre-deploy command | аватари зберігаються у файловій системі контейнера й **зникають після перезапуску або нового деплою**; базу ініціалізує сам контейнер під час запуску (розділ 4) |
| Render може перезапустити сервіс у будь-який момент | аватари можуть зникнути; дані в PostgreSQL лишаються |
| Безкоштовна база **діє 30 днів** після створення — для `linkup-db` до **6 січня 2027 року** | далі 14 днів, щоб перейти на платний тариф; після цього Render **видаляє базу з усіма даними**. Дату видно на сторінці бази |
| База Free — 1 ГБ, без резервних копій | копії робимо самі через `pg_dump` (розділ 7) |

Вартість: $0, поки використовуються лише тарифи Free.

## 3. Змінні середовища сервісу `LinkUp`

Render → `LinkUp` → Environment. Значення в `<…>` згенеруй сам одразу в буфер обміну, щоб їх не було на екрані й в історії терміналу: `python -c "import secrets; print(secrets.token_urlsafe(24), end='')" | clip` (Windows; на macOS `pbcopy`), потім встав у поле Render. Ніде їх не коміть.

Постійні змінні:

| Змінна | Значення |
| --- | --- |
| `DATABASE_URL` | Internal Database URL бази `linkup-db`, у якому користувача й пароль замінено на `linkup_app` і `<APP_PASSWORD>`: `postgresql://linkup_app:<APP_PASSWORD>@<внутрішній хост>/<назва бази>` |
| `LINKUP_PUBLIC_ORIGIN` | `https://linkup-2x12.onrender.com` |
| `LINKUP_ALLOWED_HOSTS` | `linkup-2x12.onrender.com` |
| `LINKUP_COOKIE_SECURE` | `1` |
| `LINKUP_TRUST_PROXY` | `0` |
| `LINKUP_API_DOCS` | `0` |
| `LINKUP_INVITE_CODE` | `<код запрошення>` |

Лише для першого запуску (після успішної ініціалізації видалити):

| Змінна | Значення |
| --- | --- |
| `LINKUP_OWNER_DATABASE_URL` | Internal Database URL бази `linkup-db` без змін (користувач-власник бази) |
| `LINKUP_DB_APP_PASSWORD` | `<APP_PASSWORD>` — той самий, що в `DATABASE_URL`, щонайменше 16 символів |
| `LINKUP_DEMO_PASSWORD` | спільний пароль восьми демо-людей `…@demo.linkup`, щонайменше 12 символів |
| `LINKUP_ADMIN_EMAIL` | email адміністратора демоверсії |
| `LINKUP_ADMIN_PASSWORD` | пароль адміністратора, щонайменше 12 символів |

`PORT` (10000) і `RENDER=true` Render задає сам. Каталог аватарів `/data/media` задано в `Dockerfile`.

Чому `LINKUP_TRUST_PROXY=0`: документація Render не описує, які заголовки з IP клієнта додає проксі і чи можна їх підробити. Тому застосунок не довіряє `X-Forwarded-For`. Ліміти за IP стають спільними для всіх відвідувачів (суворіші, але їх не обійти), а межі без прив'язки до IP діють як завжди: 20 невдалих входів на email за 15 хвилин, 30 реєстрацій на годину для всього сайту.

**Захист від запуску з неповними налаштуваннями.** Коли `RENDER=true`, застосунок не стартує, доки не задано `LINKUP_PUBLIC_ORIGIN` з `https://`, конкретний `LINKUP_ALLOWED_HOSTS`, `LINKUP_COOKIE_SECURE=1`, `LINKUP_INVITE_CODE` і `LINKUP_API_DOCS=0`. Тому деплой без змінних просто завершиться помилкою, а не відкриє сайт з локальними налаштуваннями.

## 4. Налаштування сервісу й ініціалізація бази

| Параметр (Settings) | Значення |
| --- | --- |
| Runtime | Docker, `Dockerfile` з кореня репозиторію |
| Branch | `release/public-demo` |
| Docker Command | порожнє: використовується `CMD` з `Dockerfile` |
| Health Check Path | `/api/health` |
| Auto-Deploy | On Commit (або Off, якщо оновлювати вручну) |

Команда запуску з `Dockerfile`:

```sh
python manage.py init-db && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-server-header
```

**Ініціалізація відбувається під час запуску контейнера.** `init-db`:

- без `LINKUP_OWNER_DATABASE_URL` нічого не робить;
- якщо таблиця `users` уже є, таблиць і записів не змінює. Коли задано `LINKUP_DB_APP_PASSWORD`, лише відновлює роль `linkup_app`: створює її, якщо немає, задає пароль з `LINKUP_DB_APP_PASSWORD` і заново видає права з `db/grants.sql`. Без цієї змінної пише «схема вже існує — дані не змінюю»;
- інакше в одній транзакції виконує `db/schema.sql`, `db/views.sql`, `db/seed.sql`, замінює пароль із локального набору даних на `LINKUP_DEMO_PASSWORD`, створює адміністратора, роль `linkup_app` з паролем `LINKUP_DB_APP_PASSWORD` і видає їй права з `db/grants.sql`;
- наприкінці входить як `linkup_app` з `LINKUP_DB_APP_PASSWORD`, перевіряє, що роль не має атрибутів SUPERUSER, CREATEROLE, CREATEDB, BYPASSRLS, і що пароль у `DATABASE_URL` той самий;
- якщо ініціалізація чи перевірка не вдалася, сервер не стартує, а база лишається без змін.

Порядок:

1. Задати всі змінні з розділу 3, разом із тимчасовими.
2. Manual Deploy → Deploy latest commit.
3. У журналі (Logs) мають з'явитися рядки `init-db: схему, демо-дані, адміністратора й роль linkup_app створено` і `Uvicorn running on http://0.0.0.0:10000`.
4. Видалити `LINKUP_OWNER_DATABASE_URL`, `LINKUP_DB_APP_PASSWORD`, `LINKUP_DEMO_PASSWORD`, `LINKUP_ADMIN_PASSWORD` і зберегти. Render перезапустить сервіс, у журналі буде `init-db: LINKUP_OWNER_DATABASE_URL не задано — пропускаю`. Відтоді в сервісі немає пароля власника бази.
5. Postgres `linkup-db` → Info → Networking: прибрати дозвіл `0.0.0.0/0`. Зовнішній доступ до бази зникне, внутрішні з'єднання з `LinkUp` працюватимуть далі.

Застосунок працює під роллю `linkup_app`: вона не є суперкористувачем, не створює ролей і має лише права з `db/grants.sql`.

Якщо в журналі `init-db: користувач БД не може створювати ролі (немає права CREATEROLE). Нічого не змінено.` — стандартний користувач бази Render не має права створювати ролі. У документації Render цього не сказано, тому це видно лише під час першого запуску. Тоді роль `linkup_app` створити неможливо, а рішення (працювати під власником бази чи змінити хостинг бази) ухвалює власник проєкту.

## 5. Перевірка після запуску

1. `https://linkup-2x12.onrender.com/api/health` → `{"status":"ok"}` (перевіряє і з'єднання з базою). Цю ж адресу Render перевіряє кожні кілька секунд із заголовком `Host: linkup-2x12.onrender.com`, тому він має бути в `LINKUP_ALLOWED_HOSTS`.
2. `https://linkup-2x12.onrender.com/openapi.json` повертає сторінку сайту, а не JSON.
3. Реєстрація без коду → «Неправильний код запрошення».
4. Вхід демо-людини (`olena@demo.linkup`) з новим паролем; старий пароль із локального набору даних не підходить.
5. У відповіді на вхід cookie має прапорці `HttpOnly; Secure; SameSite=lax`, є заголовок `Strict-Transport-Security`.

## 6. Оновлення й перезапуск

- **Оновлення:** `git push` у `release/public-demo`. При Auto-Deploy = On Commit Render збере й запустить нову версію сам; інакше — Manual Deploy → Deploy latest commit. Щоб коміт не запускав деплой, додай у повідомлення `[skip render]`.
- **Перезапуск:** `LinkUp` → Manual Deploy → Restart service (аватари при цьому зникнуть).
- **Журнали:** `LinkUp` → Logs.
- **Змінити код запрошення:** Environment → `LINKUP_INVITE_CODE` → Save (сервіс перезапуститься).
- **Новий пароль користувача:** shell на Free недоступний, тому команду виконують локально в образі застосунку. З'єднання беруть з файлу змінних поза репозиторієм (розділ 7), а новий пароль `reset-password` читає з клавіатури без показу на екрані:

  ```sh
  docker build -t linkup-ops-app .
  docker run --rm -it --env-file "$SECRETS/render-owner.env" -e DATABASE_URL=postgresql:// \
    -e PGSSLMODE=verify-full -e PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt \
    linkup-ops-app python manage.py reset-password EMAIL
  ```

## 7. Резервне копіювання й відновлення

Безкоштовна база Render не має резервних копій, тож копії робимо самі з локального комп'ютера. Правила:

- **Доступ лише з однієї адреси.** `linkup-db` → Info → Networking: додати правило тільки для своєї IP-адреси (`<IP>/32`), правило `0.0.0.0/0` не додавати. Після копіювання правило видалити.
- **Пароль не в командному рядку.** Звідти він потрапляє в історію оболонки й видний іншим процесам. External Database URL з `linkup-db` → Info розкладаємо на змінні `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD` у файлі поза репозиторієм, доступному лише власнику (далі — `$SECRETS/render-owner.env`), і передаємо в контейнер через `--env-file`. Копії зберігаємо в окремому каталозі поза репозиторієм (`$BACKUPS`).
- **TLS з перевіркою сертифіката й імені хоста:** `PGSSLMODE=verify-full`. Режим `sslmode=require` шифрує з'єднання, але не перевіряє, з ким воно. В образі `postgres:17-bookworm` немає кореневих сертифікатів, тому додаємо їх у локальний образ.

```sh
# одноразово: pg_dump 17 з кореневими сертифікатами
printf 'FROM postgres:17-bookworm\nRUN apt-get update && apt-get install -y --no-install-recommends ca-certificates\n' \
  | docker build -t linkup-pgtools:17 -

# копія у форматі custom
docker run --rm --env-file "$SECRETS/render-owner.env" \
  -e PGSSLMODE=verify-full -e PGSSLROOTCERT=/etc/ssl/certs/ca-certificates.crt \
  -v "$BACKUPS:/backups" linkup-pgtools:17 \
  pg_dump --format=custom --file=/backups/linkup-YYYYMMDD.dump

# перевірка відновлення: окремий тимчасовий PostgreSQL без мережі, дані в пам'яті
docker run -d --name linkup-restore-check --network none --tmpfs /var/lib/postgresql/data \
  -e POSTGRES_HOST_AUTH_METHOD=trust -v "$BACKUPS:/backups:ro" -v "$PWD/db:/repo-db:ro" postgres:17-bookworm
# зачекати, поки `docker exec linkup-restore-check pg_isready -U postgres` скаже accepting connections
docker exec linkup-restore-check createdb -U postgres restorecheck
docker exec linkup-restore-check psql -U postgres -d restorecheck -c "CREATE ROLE linkup_app NOLOGIN"
docker exec linkup-restore-check pg_restore -U postgres -d restorecheck --no-owner --no-privileges --exit-on-error /backups/linkup-YYYYMMDD.dump
docker exec linkup-restore-check psql -U postgres -d restorecheck -f /repo-db/grants.sql   # права linkup_app у дамп не входять
docker rm -f linkup-restore-check
```

Після відновлення варто порівняти кількість рядків у кожній таблиці, представлень, тригерів і зовнішніх ключів з оригіналом.

Відновлення в нову базу Render: файл змінних з External URL нової бази, той самий `verify-full`, `pg_restore --no-owner --no-privileges --exit-on-error`. Потім деплой з тимчасовими `LINKUP_OWNER_DATABASE_URL` і `LINKUP_DB_APP_PASSWORD` (розділ 4): `init-db` побачить наявну схему, створить роль `linkup_app` і видасть їй права.

Процедуру `pg_dump --format=c` → `pg_restore` перевірено локально на PostgreSQL 15 (07.12.2026): відновлено ті самі рядки, 4 представлення й тригер. Копію варто зробити до 6 січня 2027 року: після видалення бази дані не повернути.

## 8. Типові помилки

| Ознака в журналі або браузері | Причина й рішення |
| --- | --- |
| `RuntimeError: Небезпечні налаштування для публічного сайту: …` | не задано змінні з розділу 3; повідомлення перелічує, яких бракує |
| деплой зупиняється на health check | перевірити `LINKUP_ALLOWED_HOSTS` (має бути `linkup-2x12.onrender.com`) і `DATABASE_URL` |
| `/api/health` повертає 500 | немає з'єднання з базою: перевірити внутрішній хост, назву бази й пароль `linkup_app` у `DATABASE_URL` |
| 403 «Запит з чужого сайту відхилено» | `LINKUP_PUBLIC_ORIGIN` не збігається з адресою в браузері (`https://`, без `/` у кінці) |
| `init-db: Задай LINKUP_… (щонайменше N символів)` | бракує тимчасової змінної або вона закоротка |
| `password authentication failed for user "linkup_app"` | пароль ролі в базі не збігається з паролем у `DATABASE_URL`. Задати `LINKUP_OWNER_DATABASE_URL` і `LINKUP_DB_APP_PASSWORD` (той самий пароль, що в `DATABASE_URL`) і перезапустити: `init-db` синхронізує пароль і права ролі, дані не змінюються |
| `init-db: пароль у DATABASE_URL не збігається з LINKUP_DB_APP_PASSWORD` | паролі в цих двох змінних різні; якщо пароль має символи `@ : / ? # % +`, у `DATABASE_URL` їх треба кодувати (`%40` тощо), тому краще генерувати пароль з `token_urlsafe` |
| `init-db: linkup_app не може увійти з паролем LINKUP_DB_APP_PASSWORD` | роль не має права входу або база недоступна; перевірити журнал і внутрішній хост |
| сайт відкривається довго | сервіс прокидається після сну, це близько хвилини |

## 9. Відомі обмеження

- Аватари на Free не переживають перезапуску й нового деплою.
- Безкоштовна база видаляється через 30 + 14 днів після створення, якщо не перейти на платний тариф.
- Ліміти частоти запитів зберігаються в пам'яті одного процесу й обнуляються після перезапуску; на Render вони спільні для всіх відвідувачів (`LINKUP_TRUST_PROXY=0`).
- Чи має стандартний користувач бази Render право створювати ролі, видно лише під час першої ініціалізації (розділ 4).

## 10. Коротко для власника проєкту

- **Відкрити сайт:** https://linkup-2x12.onrender.com з будь-якого пристрою; ноутбук для цього не потрібен. Після простою перше відкриття — близько хвилини.
- **Увійти адміністратором:** email і пароль, задані в `LINKUP_ADMIN_EMAIL` і `LINKUP_ADMIN_PASSWORD`, пункт меню «Адмін».
- **Видати код запрошення:** повідомити значення `LINKUP_INVITE_CODE` особисто, не публікувати.
- **Показати викладачу:** за кілька хвилин до показу відкрити сайт, щоб він прокинувся; дати посилання і код запрошення або пароль демо-акаунтів. Пароль адміністратора нікому не передавати.
- **Оновити, перезапустити, переглянути журнали:** розділ 6.
- **Перевірити стан:** `/api/health` і Render Dashboard → Events / Logs.
- **Контролювати витрати:** Render Dashboard → Billing. Поки обидва сервіси на тарифі Free, оплати немає; варто стежити за датою закінчення безкоштовної бази.

## 11. Чек-лист безпеки після запуску

Виконати в Render Dashboard по черзі, перевіряючи сайт після кожного кроку.

1. **HTTP health check.** `LinkUp` → Settings → Health Check Path: `/api/health` → Save. Перевірка: Events без помилок, сайт відкривається.
2. **Тимчасові змінні.** `LinkUp` → Environment: видалити `LINKUP_OWNER_DATABASE_URL`, `LINKUP_DB_APP_PASSWORD`, `LINKUP_DEMO_PASSWORD`, `LINKUP_ADMIN_EMAIL`, `LINKUP_ADMIN_PASSWORD` → Save. У журналі після перезапуску: `init-db: LINKUP_OWNER_DATABASE_URL не задано — пропускаю`, `/api/health` → `{"status":"ok"}`.
3. **Зовнішній доступ до бази.** `linkup-db` → Info → Networking: видалити правило `0.0.0.0/0` (або залишити лише свою IP-адресу на час копіювання). Сайт працює далі, бо використовує Internal Database URL.
4. **Заміна секретів, які могли потрапити в чат, скриншоти чи журнали.** Кожен секрет змінювати окремо й одразу перевіряти:
   - пароль власника бази: `linkup-db` → Info → змінити пароль (якщо доступно на тарифі), після цього старий Internal і External URL більше не діють;
   - пароль `linkup_app`: тимчасово додати `LINKUP_OWNER_DATABASE_URL` і новий `LINKUP_DB_APP_PASSWORD`, у `DATABASE_URL` поставити той самий новий пароль, Save; після рядка «пароль і права linkup_app синхронізовано» прибрати тимчасові змінні;
   - код запрошення: нове значення `LINKUP_INVITE_CODE`;
   - пароль адміністратора й демо-людей: локально з External Database URL — `python manage.py reset-password EMAIL` (розділ 6).
5. **Резервна копія.** Розділ 7, щонайменше перед показом курсової і до 6 січня 2027 року. Файл копії зберігати поза репозиторієм.

