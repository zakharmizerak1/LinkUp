# Розгортання на PythonAnywhere

Публічна версія LinkUp — демонстрація курсової роботи, а не відкрита соціальна мережа. У базі лише синтетичні дані, реєстрація можлива тільки з кодом запрошення. Локальний запуск через Docker Compose (README) від цього не змінюється.

Інструкцію складено за документацією PythonAnywhere станом на 07.12.2026: «Deploying ASGI sites on PythonAnywhere (beta)», «Postgres», «Regular Postgres backups», «Web app client IP addresses», «External VCS», сторінка тарифів і блог (пости 221, 224). Ціни й умови змінюються, тому перед оплатою їх варто звірити.

## 1. Що потрібно від хостингу

| Вимога | Як на PythonAnywhere |
| --- | --- |
| PostgreSQL | лише на платному акаунті: тариф Custom з увімкненою опцією «Postgres server». На безкоштовному акаунті й на тарифі Developer PostgreSQL немає |
| Версія PostgreSQL | нові бази — PostgreSQL 15. Схему й усі 96 тестів перевірено на 15.20 |
| FastAPI (ASGI) | є, але в статусі **експериментальної** функції: керування лише з командного рядка (`pa website …`), сайт не показується на сторінці Web, синтаксис команд може змінитися |
| Python | образ системи «innit»: 3.8–3.13. Використовуємо **3.13** (тести пройдено на 3.13.5) |
| Статичні файли | для ASGI-сайтів хостинг їх не роздає, тому `/static` роздає сам FastAPI |
| HTTPS | є на домені `ІМ'Я.pythonanywhere.com` |
| Доступ до бази ззовні | закритий брандмауером; ззовні — лише через SSH-тунель на платному акаунті |

Чому не безкоштовний акаунт: на ньому немає PostgreSQL, а вихід в інтернет дозволений лише за HTTP(S) до сайтів зі списку, тому зовнішню базу PostgreSQL теж не підключити. До того ж безкоштовний вебзастосунок вимикається, якщо його не продовжувати раз на місяць.

## 2. Вартість

| Варіант | Ціна | Коментар |
| --- | --- | --- |
| Beginner (безкоштовний) | $0 | не підходить: немає PostgreSQL |
| Developer | $10 на місяць | PostgreSQL не входить |
| **Custom з опцією Postgres** | від $10 на місяць; точна сума залежить від вибраних параметрів | **потрібний варіант** |

Ціну опції Postgres сторінка тарифів не показує: суму рахує конструктор у розділі Account → «Customize your plan» після вибору параметрів. Для LinkUp достатньо мінімальних значень: 1 вебзастосунок, мінімум CPU-секунд, мінімальний диск для Postgres. Річна оплата коштує як 10 місяців. **Остаточну суму видно лише в конструкторі, і її погоджує власник проєкту.**

## 3. Перший запуск

Нижче `USER` — ім'я акаунта PythonAnywhere, `HOST` і `PORT` — адреса Postgres з вкладки Databases (наприклад, `USER-1234.postgres.pythonanywhere-services.com` і `11234`).

### 3.1. Акаунт і база

1. Account → «Customize your plan»: увімкнути «Postgres server», вибрати мінімальний диск, перевірити суму й оплатити.
2. Databases → Postgres: задати пароль суперкористувача `super` (це адміністратор бази, вебзастосунок ним не користується).
3. Databases → «Start a console on default database» і виконати:

   ```sql
   CREATE DATABASE linkup;
   ```

### 3.2. Код з GitHub

Репозиторій приватний, тому PythonAnywhere отримує окремий ключ лише для читання (deploy key). Токени в URL не зберігаються.

```bash
ssh-keygen -t ed25519 -N "" -f ~/.ssh/id_ed25519 -C "pythonanywhere-linkup"
cat ~/.ssh/id_ed25519.pub
```

Вивід додати на GitHub: репозиторій → Settings → Deploy keys → Add deploy key, без «Allow write access». Далі:

```bash
git clone -b release/public-demo git@github.com:zakharmizerak1/LinkUp.git ~/LinkUp
```

### 3.3. Віртуальне середовище

```bash
mkvirtualenv linkup --python=python3.13
pip install -r ~/LinkUp/requirements.txt
deactivate
python3.13 -m pip install --user --upgrade pythonanywhere   # команда pa
mkdir -p ~/linkup-media                                      # аватари
```

### 3.4. Змінні середовища

Секрети зберігаються лише у файлах у домашньому каталозі, не в репозиторії. Випадкове значення: `python3.13 -c "import secrets; print(secrets.token_urlsafe(24))"`.

Постійний файл `~/.linkup.env` (його читає `deploy/pythonanywhere/start.sh`):

| Змінна | Значення |
| --- | --- |
| `DATABASE_URL` | `postgresql+psycopg://linkup_app:APP_PASSWORD@HOST:PORT/linkup` |
| `LINKUP_MEDIA_DIR` | `/home/USER/linkup-media` |
| `LINKUP_PUBLIC_ORIGIN` | `https://USER.pythonanywhere.com` |
| `LINKUP_ALLOWED_HOSTS` | `USER.pythonanywhere.com` |
| `LINKUP_COOKIE_SECURE` | `1` |
| `LINKUP_TRUST_PROXY` | `1` (див. крок 3 розділу 4) |
| `LINKUP_API_DOCS` | `0` |
| `LINKUP_INVITE_CODE` | випадковий код запрошення |

Тимчасовий файл `~/.linkup-init.env` (лише для ініціалізації, потім видалити):

| Змінна | Значення |
| --- | --- |
| `LINKUP_OWNER_DATABASE_URL` | `postgresql://super:SUPER_PASSWORD@HOST:PORT/linkup` |
| `LINKUP_DB_APP_PASSWORD` | `APP_PASSWORD` (той самий, що в `DATABASE_URL`, щонайменше 16 символів) |
| `LINKUP_DEMO_PASSWORD` | спільний пароль восьми демо-людей `…@demo.linkup`, щонайменше 12 символів |
| `LINKUP_ADMIN_EMAIL` | email адміністратора демоверсії |
| `LINKUP_ADMIN_PASSWORD` | пароль адміністратора, щонайменше 12 символів |

Формат файлів — рядки `ЗМІННА=значення` без пробілів навколо `=`. Після створення: `chmod 600 ~/.linkup.env ~/.linkup-init.env`.

### 3.5. Ініціалізація бази

```bash
cd ~/LinkUp && workon linkup
set -a; . ~/.linkup.env; . ~/.linkup-init.env; set +a
python manage.py init-db
rm ~/.linkup-init.env
```

`init-db` в одній транзакції виконує `db/schema.sql`, `db/views.sql` і `db/seed.sql`, замінює відомий з репозиторію пароль демо-людей (`demo-pass-2026`) на `LINKUP_DEMO_PASSWORD`, створює адміністратора й роль `linkup_app` та видає їй права з `db/grants.sql`. Очікуваний рядок у виводі: `init-db: схему, демо-дані, адміністратора й роль linkup_app створено`.

Повторний запуск нічого не очищає й не дублює: якщо таблиця `users` уже є, команда пише «схема вже існує» і завершується.

Об'єкти бази належать `super`, а вебзастосунок працює під `linkup_app`. Ця роль не є суперкористувачем, не створює ролей і має лише права з `db/grants.sql`.

### 3.6. Запуск сайту

```bash
pa website create --domain USER.pythonanywhere.com \
  --command 'bash /home/USER/LinkUp/deploy/pythonanywhere/start.sh'
```

Кілька секунд після створення сайт може відповідати 404. Це відома поведінка хостингу: досить оновити сторінку.

## 4. Перевірка після запуску

1. `https://USER.pythonanywhere.com/api/health` → `{"status":"ok"}` (перевіряє і з'єднання з базою).
2. `https://USER.pythonanywhere.com/openapi.json` повертає сторінку сайту, а не JSON.
3. **IP клієнта.** PythonAnywhere гарантує лише останню адресу в `X-Forwarded-For`, тобто адресу, з якої балансувальник отримав запит. Застосунок бере саме її, а `X-Real-IP` ігнорує. Перевірка: шість невдалих входів одного email з різними підробленими адресами.

   ```bash
   for n in 1 2 3 4 5 6; do
     curl -s -o /dev/null -w "%{http_code} " -X POST "https://USER.pythonanywhere.com/api/auth/login" \
       -H "Origin: https://USER.pythonanywhere.com" -H "Content-Type: application/json" \
       -H "X-Forwarded-For: 192.0.2.$n" -H "X-Real-IP: 192.0.2.$n" \
       -d '{"email":"check@example.test","password":"wrong-password"}'
   done
   ```

   Очікується `401 401 401 401 401 429`: підроблені адреси не обходять ліміт. Якщо 429 не з'являється, встанови `LINKUP_TRUST_PROXY=0` і перезапусти сайт. Тоді ліміти за IP стануть спільними для всіх відвідувачів: суворішими, але без способу їх обійти. Межі, що не залежать від IP (20 невдалих входів на email за 15 хвилин, 30 реєстрацій на годину для всього сайту), діють завжди.
4. Реєстрація без коду → «Неправильний код запрошення»; вхід демо-людини з новим паролем; cookie з прапорцями `Secure; HttpOnly; SameSite=lax`.

## 5. Обслуговування

| Дія | Команда (Bash-консоль PythonAnywhere) |
| --- | --- |
| Перезапуск | `pa website reload --domain USER.pythonanywhere.com` |
| Стан сайту й шляхи до журналів | `pa website get --domain USER.pythonanywhere.com` |
| Журнали | `/var/log/USER.pythonanywhere.com.error.log`, `.server.log`, `.access.log` (також через сторінку Files) |
| Оновлення з GitHub | `cd ~/LinkUp && git pull && workon linkup && pip install -r requirements.txt && pa website reload --domain USER.pythonanywhere.com` |
| Змінити код запрошення | відредагувати `LINKUP_INVITE_CODE` у `~/.linkup.env`, потім перезапуск |
| Новий пароль користувача | `cd ~/LinkUp && workon linkup && set -a && . ~/.linkup.env && set +a && python manage.py reset-password EMAIL` |

## 6. Резервне копіювання й відновлення

PythonAnywhere захищає дані Postgres від збою обладнання, але не дає повернутися до стану на певний момент. Тому копії робимо самі через `pg_dump`.

Пароль для `pg_dump` зберігається у `~/.pgpass` (права 600) рядком `HOST:PORT:*:super:SUPER_PASSWORD`. Щоденне завдання (Tasks → Scheduled tasks):

```bash
mkdir -p ~/backups && pg_dump --host=HOST --port=PORT --username=super --format=c --file=$HOME/backups/linkup-$(date +\%F).dump linkup && find ~/backups -name 'linkup-*.dump' -mtime +14 -delete
```

Копія аватарів: `tar czf ~/backups/media-$(date +%F).tgz -C ~ linkup-media`.

Відновлення в нову базу (`CREATE DATABASE linkup_restore;` у Postgres-консолі), потім:

```bash
pg_restore --host=HOST --port=PORT --username=super -d linkup_restore --no-owner --no-privileges --exit-on-error ~/backups/linkup-ДАТА.dump
psql --host=HOST --port=PORT --username=super -d linkup_restore -f ~/LinkUp/db/grants.sql
```

Права ролі `linkup_app` у дамп не входять, тому `grants.sql` треба виконати знову. Щоб перейти на відновлену базу, зміни назву бази в `DATABASE_URL` і перезапусти сайт. Процедуру `pg_dump --format=c` → `pg_restore` перевірено на PostgreSQL 15: відновлено ті самі рядки, 4 представлення й тригер.

## 7. Типові помилки

| Ознака | Причина й рішення |
| --- | --- |
| 404 одразу після `pa website create` | сайт ще запускається; оновити сторінку через кілька секунд |
| 502 або сайт не відповідає | помилка під час старту: дивитися `…server.log` і `…error.log`; часто це хибний шлях у команді або відсутній `~/.linkup.env` |
| `/api/health` повертає 500 | немає з'єднання з базою: перевірити `HOST`, `PORT` і пароль `linkup_app` у `DATABASE_URL` |
| 400 «Invalid host header» | `LINKUP_ALLOWED_HOSTS` не збігається з доменом |
| 403 «Запит з чужого сайту відхилено» | `LINKUP_PUBLIC_ORIGIN` не збігається з адресою в браузері (`https://`, без `/` у кінці) |
| вхід ніби проходить, але сесія не зберігається | сайт відкрито через `http://` при `LINKUP_COOKIE_SECURE=1`; відкривати через `https://` |
| `init-db: LINKUP_OWNER_DATABASE_URL не задано` | не підвантажено `~/.linkup-init.env` |

## 8. Відомі обмеження

- ASGI на PythonAnywhere — експериментальна функція: команди `pa website` і ціни на ASGI-сайти можуть змінитися.
- Примусове перенаправлення з `http://` на `https://` для ASGI-сайтів у документації не описане. Після першого відвідування через HTTPS браузер сам відкриває сайт через HTTPS (заголовок HSTS).
- Ліміти частоти запитів зберігаються в пам'яті одного процесу Uvicorn і обнуляються після перезапуску.
- Локально працює PostgreSQL 17, на хостингу — 15. Схема не використовує можливостей, яких немає в 15, і тести пройдено на обох версіях.

## 9. Коротко для власника проєкту

- **Відкрити сайт:** `https://USER.pythonanywhere.com` з будь-якого браузера; ноутбук для цього не потрібен.
- **Увійти адміністратором:** email і пароль з `LINKUP_ADMIN_EMAIL` і `LINKUP_ADMIN_PASSWORD`, пункт меню «Адмін».
- **Видати код запрошення:** повідомити значення `LINKUP_INVITE_CODE` особисто, не публікувати. Як змінити код — розділ 5.
- **Показати викладачу:** дати посилання і код запрошення або пароль демо-акаунтів (`olena@demo.linkup` тощо). Пароль адміністратора нікому не передавати.
- **Оновити й перезапустити:** розділ 5.
- **Перевірити стан:** відкрити `/api/health`; якщо щось не так — `pa website get` і журнали.
- **Контролювати витрати:** Account → поточний тариф і дата наступного списання. Сума не змінюється, поки не змінено параметри тарифу.
