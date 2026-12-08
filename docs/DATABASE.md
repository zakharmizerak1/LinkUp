# База даних LinkUp

PostgreSQL 17, база `linkup_study`. Схема зберігається у файлах, які PostgreSQL виконує під час першого запуску з порожнім томом:

| Файл | Що містить |
| --- | --- |
| [`db/schema.sql`](../db/schema.sql) | 12 таблиць, ключі, обмеження, індекси, тригер `join_requests_notify` з функцією `notify_on_request()` |
| [`db/views.sql`](../db/views.sql) | 4 представлення |
| [`db/seed.sql`](../db/seed.sql) | синтетичні демо-дані: 8 людей, 6 районів, 9 планів, заявки, дружба, повідомлення |
| [`db/app_role.sh`](../db/app_role.sh) | створення ролі `linkup_app` для вебзастосунку |
| [`db/grants.sql`](../db/grants.sql) | права ролі `linkup_app`: лише потрібні дії над кожною таблицею |
| [`db/demo.sql`](../db/demo.sql) | запити для демонстрації в DBeaver |

## ER-діаграма

```mermaid
erDiagram
    districts  |o--o{ users          : "district_id (необов'язковий, SET NULL)"
    districts  ||--o{ activities     : "district_id"
    categories ||--o{ activities     : "category_id"
    users      ||--o{ activities     : "host_id"
    users      ||--o{ user_interests : "user_id"
    interests  ||--o{ user_interests : "interest_id"
    users      ||--o{ join_requests  : "user_id"
    activities ||--o{ join_requests  : "activity_id"
    users      ||--o{ friendships    : "user_low_id"
    users      ||--o{ friendships    : "user_high_id"
    users      ||--o{ messages       : "sender_id"
    users      ||--o{ messages       : "recipient_id"
    users      ||--o{ notifications  : "user_id (отримувач)"
    users      |o--o{ notifications  : "actor_id (необов'язковий)"
    activities |o--o{ notifications  : "activity_id (необов'язковий)"
    users      ||--o{ sessions       : "user_id"

    districts {
        int id PK
        varchar name UK
        numeric center_lat
        numeric center_lon
    }
    categories {
        int id PK
        varchar name UK
    }
    interests {
        int id PK
        varchar name UK
    }
    users {
        int id PK
        varchar email UK
        varchar password_hash
        varchar name
        date birth_date
        int district_id FK "NULL дозволено"
        varchar bio
        varchar avatar_file "NULL дозволено"
        varchar role
        bool is_blocked
        timestamptz created_at
    }
    user_interests {
        int user_id PK, FK
        int interest_id PK, FK
    }
    activities {
        int id PK
        int host_id FK
        int category_id FK
        int district_id FK
        varchar title
        varchar description
        varchar location
        numeric latitude "NULL дозволено"
        numeric longitude "NULL дозволено"
        timestamptz starts_at
        smallint max_participants
        varchar status
        timestamptz created_at
    }
    join_requests {
        int id PK
        int activity_id FK, UK "UNIQUE (activity_id, user_id)"
        int user_id FK, UK "UNIQUE (activity_id, user_id)"
        varchar status
        varchar message
        timestamptz created_at
        timestamptz decided_at "NULL лише для pending"
    }
    friendships {
        int user_low_id PK, FK
        int user_high_id PK, FK
        int requested_by
        varchar status
        timestamptz created_at
    }
    messages {
        int id PK
        int sender_id FK
        int recipient_id FK
        varchar body
        timestamptz created_at
        timestamptz read_at "NULL — не прочитано"
    }
    notifications {
        int id PK
        int user_id FK
        varchar kind
        int actor_id FK "NULL дозволено"
        int activity_id FK "NULL дозволено"
        timestamptz created_at
        timestamptz read_at
    }
    sessions {
        char token_hash PK
        int user_id FK
        char csrf_token
        timestamptz created_at
        timestamptz expires_at
    }
    login_attempts {
        int id PK
        char key_hash
        timestamptz attempted_at
    }
```

Позначення на лініях: `||` — рівно один, `|o` — нуль або один (зовнішній ключ може бути `NULL`), `o{` — нуль або багато. `login_attempts` не має зовнішніх ключів: її рядки прив'язані до хешу email + IP, а не до користувача, бо спроба може бути і для email, якого немає в базі.

DBeaver будує таку саму діаграму автоматично: правою кнопкою на схемі `public` → *View Diagram*.

## Таблиці

| Таблиця | Призначення | PK | Зовнішні ключі |
| --- | --- | --- | --- |
| `districts` | Райони Львова з центром для карти | `id` | — |
| `categories` | Категорії планів | `id` | — |
| `interests` | Інтереси людей | `id` | — |
| `users` | Користувачі й адміністратори (`role = 'admin'`) | `id` | `district_id → districts` (SET NULL) |
| `user_interests` | M:N «людина — інтерес» | (`user_id`, `interest_id`) | обидва CASCADE |
| `activities` | Плани (активності) | `id` | `host_id → users` (CASCADE); `category_id`, `district_id` (RESTRICT) |
| `join_requests` | Заявки на участь; **UNIQUE (`activity_id`, `user_id`)** — одна заявка людини на план | `id` | обидва CASCADE |
| `friendships` | Дружба, один рядок на пару | (`user_low_id`, `user_high_id`) | обидва CASCADE |
| `messages` | Особисті повідомлення | `id` | `sender_id`, `recipient_id` CASCADE |
| `notifications` | Сповіщення | `id` | `user_id` → `users` (отримувач, обов'язковий); `actor_id` → `users` і `activity_id` → `activities` (необов'язкові, `NULL` дозволено); усі три CASCADE |
| `sessions` | Сесії входу (лише SHA-256 токена) | `token_hash` | `user_id` CASCADE |
| `login_attempts` | Невдалі спроби входу для ліміту | `id` | — (ключ — SHA-256 від email + IP) |

**Чому такі правила видалення.** Видалення людини прибирає все, що без неї не має сенсу (її плани, заявки, повідомлення) — `CASCADE`. Категорію чи район, які вже використовують плани, видалити не можна — `RESTRICT`, бо інакше зникли б чужі плани. Якщо зникає район із профілю людини, поле просто очищується — `SET NULL`.

## Зв'язки

- **1:N** — район → люди, район → плани, категорія → плани, людина → організовані плани, план → заявки, людина → отримані сповіщення, людина → сесії.
- **Необов'язкові 1:N** (зовнішній ключ може бути `NULL`): район → люди (`users.district_id`), людина-ініціатор → сповіщення (`notifications.actor_id`), план → сповіщення (`notifications.activity_id`; сповіщення про дружбу не стосуються плану).
- **M:N** — люди ↔ інтереси через `user_interests` (складений PK не дає додати інтерес двічі); люди ↔ плани через `join_requests` (статус і повідомлення — атрибути самого зв'язку); люди ↔ люди через `friendships` і `messages`.

## Нормалізація (3НФ)

- **1НФ:** усі значення атомарні. Інтереси не зберігаються рядком через кому, а окремими рядками `user_interests`.
- **2НФ:** у таблицях зі складеним ключем (`user_interests`, `friendships`) немає атрибутів, що залежать лише від частини ключа. Статус дружби залежить від усієї пари.
- **3НФ:** немає транзитивних залежностей. Назва району зберігається лише в `districts`, а `users` і `activities` посилаються на неї через `district_id`. Вік **не** зберігається: його обчислюють із `birth_date`, бо інакше він залежав би від поточної дати, а не від ключа. Кількість вільних місць теж обчислюється (`v_activity_capacity`), а не дублюється.

## Обмеження цілісності

| Тип | Приклади |
| --- | --- |
| `NOT NULL` | email, ім'я, дата народження, назва й час плану |
| `UNIQUE` | `users.email`, назви довідників, пара (`activity_id`, `user_id`) у заявках |
| `CHECK` | email у нижньому регістрі; `max_participants BETWEEN 2 AND 50`; координати в межах Львова й задані обидві або жодна; статуси з фіксованого переліку; `decided_at` порожній лише для `pending`; `user_low_id < user_high_id`; не можна написати самому собі |
| `FOREIGN KEY` | див. таблицю вище, з `CASCADE` / `RESTRICT` / `SET NULL` |
| `DEFAULT` | `status = 'open'`, `role = 'user'`, `created_at = now()` |

### Що перевіряє база, а що — Python

| Правило | Де перевіряється | Чому саме там |
| --- | --- | --- |
| Унікальний email, одна заявка на план, одна пара друзів | БД: `UNIQUE`, `PRIMARY KEY` | спрацює навіть за двох одночасних запитів |
| Категорія, район, інтерес, людина справді є в базі | БД: `FOREIGN KEY` | неможливо послатися на рядок, якого немає |
| 2–50 учасників, координати в межах Львова, статуси з переліку, `user_low_id < user_high_id`, не писати самому собі | БД: `CHECK` | дані коректні навіть після прямого SQL |
| Сповіщення про заявки | БД: тригер `join_requests_notify` | спрацює для будь-якої вставки заявки |
| Вік від 16 до 100 років | Python (`schemas.py`) | залежить від поточної дати; `CHECK` у PostgreSQL має бути незмінним у часі, тому в БД лише нижня межа дати народження (1920) |
| Район обов'язковий під час **реєстрації** | Python (`RegisterIn`) | у БД стовпець `NULL`-овий, бо район можна видалити (`SET NULL`) і в профілі його можна не вказувати |
| План у майбутньому, змінювати заявки можна лише до початку плану | Python (`schemas.py`, `require_open`) | залежить від поточного часу |
| Вільне місце перед прийняттям заявки | Python + блокування `FOR UPDATE` | потрібно порахувати прийняті заявки іншої таблиці; блокування робить перевірку атомарною |
| Хто що може робити (лише організатор приймає заявки, писати лише друзям, адмінка лише для admin) | Python (`security.py`, роутери) | це правила доступу користувачів сайту, а не цілісність даних |
| Довжина й формат полів форми | Python (Pydantic) **і** БД (`varchar(n)`, `CHECK`) | Python дає зрозуміле повідомлення біля поля, БД — останній захист |

Розділ 2 у `db/demo.sql` показує, що навіть прямий SQL-запит в обхід застосунку не створить некоректних даних.

## Індекси

| Індекс | Для якого запиту |
| --- | --- |
| `activities (starts_at)` | стрічка майбутніх планів |
| `activities (district_id, starts_at)`, `(category_id, starts_at)` | фільтри каталогу за районом або категорією з сортуванням за часом |
| `activities (host_id)`, `join_requests (user_id)` | «Мої плани» |
| `user_interests (interest_id)` | пошук людей за інтересом (другий стовпець PK окремо не індексується) |
| `users (district_id)`, `users (birth_date)` | пошук людей за районом і віком |
| `friendships (user_high_id)` | друзі, коли людина в другому стовпці пари |
| `messages (sender_id, recipient_id, id)` | історія діалогу |
| `messages (recipient_id) WHERE read_at IS NULL` | частковий індекс для лічильника непрочитаних |
| `notifications (user_id, created_at DESC)` | стрічка сповіщень |
| `sessions (user_id)`, `login_attempts (key_hash, attempted_at)` | завершення всіх сесій, ліміт спроб входу |

Первинні ключі й `UNIQUE` індексуються автоматично. `EXPLAIN ANALYZE` у розділі 7 `db/demo.sql` показує `Index Scan using activities_district_starts_idx`; якщо на малій таблиці планувальник обере `Seq Scan`, розділ 7.3 тимчасово вимикає послідовне сканування (`SET LOCAL enable_seqscan = off`).

## Представлення

| VIEW | Що повертає |
| --- | --- |
| `v_activity_capacity` | для кожного плану: максимум, прийняті, вільні місця (організатор займає одне) |
| `v_interest_counts` | кількість інтересів кожної людини |
| `v_user_match` | для кожної пари людей зі спільними інтересами — кількість спільних і відсоток збігу |
| `v_admin_stats` | загальна статистика адмінпанелі одним рядком |

**Відсоток збігу** — коефіцієнт Жаккара: `спільні / (мої + чужі − спільні) × 100`. Приклад: у мене {біг, кіно, музика}, у тебе {кіно, музика, фото, ігри} → спільних 2, різних разом 5 → 40 %.

## Тригер

Тригер **`join_requests_notify`** на таблиці `join_requests` (`AFTER INSERT OR UPDATE OF status`, `FOR EACH ROW`) викликає функцію **`notify_on_request()`** мовою PL/pgSQL. Тригер — це «коли запускати», функція — «що робити»:

- нова заявка (або повторна після скасування) → сповіщення `new_request` організатору;
- рішення організатора `accepted` / `rejected` → сповіщення `request_accepted` / `request_rejected` автору заявки.

Backend ці сповіщення не створює: логіка в одному місці й спрацьовує навіть для заявки, вставленої вручну в DBeaver (розділ 6 у `db/demo.sql`). Сповіщення про дружбу створює backend звичайною вставкою в тій самій транзакції.

## Транзакції та розмежування доступу

- Подання заявки, скасування й рішення організатора блокують рядок плану `SELECT … FOR UPDATE` — див. [TRANSACTIONS.md](TRANSACTIONS.md).
- `linkup_owner` — власник схеми (DBeaver, тести). `linkup_app` — роль вебзастосунку з правами з [`db/grants.sql`](../db/grants.sql): лише ті дії, які справді виконує сайт.

| Об'єкти | Права `linkup_app` | Пояснення |
| --- | --- | --- |
| `districts` | `SELECT` | райони лише читаються |
| `categories`, `interests` | `SELECT, INSERT, UPDATE, DELETE` | довідники веде адміністратор |
| `users` | `SELECT, INSERT, UPDATE` | людей не видаляють, а блокують |
| `user_interests` | `SELECT, INSERT, DELETE` | інтереси замінюються цілком |
| `activities`, `friendships` | `SELECT, INSERT, UPDATE, DELETE` | план і дружбу можна видалити |
| `join_requests` | `SELECT, INSERT, UPDATE` | заявку скасовують статусом `cancelled` |
| `messages`, `notifications` | `SELECT, INSERT, UPDATE` | `UPDATE` лише для позначки `read_at` |
| `sessions`, `login_attempts` | `SELECT, INSERT, DELETE` | рядки додаються й видаляються |
| 4 представлення | `SELECT` | представлення лише для читання |
| послідовності (IDENTITY) | `USAGE` | потрібні для `INSERT` |

Право `CREATE` у схемі `public` відкликане, тож навіть за помилки в коді застосунок не змінить схему. Каскадні видалення (`ON DELETE CASCADE`) PostgreSQL виконує від імені власника таблиці, тому видалення плану прибирає його заявки, хоча `DELETE` на `join_requests` у ролі немає. Тести запускають застосунок саме під `linkup_app`, тож нестача потрібного права одразу помітна. Перевірка — розділ 9 у `db/demo.sql`.
