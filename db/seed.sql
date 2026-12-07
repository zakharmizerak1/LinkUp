-- LinkUp — синтетичні демонстраційні дані. Виконується після schema.sql і views.sql.
-- Усі люди, адреси й повідомлення вигадані. Реальних персональних даних тут немає.
--
-- Пароль усіх демо-акаунтів: demo-pass-2026 (у БД лише його хеш Argon2id).
-- Адміністратора тут немає: його створює скрипт manage.py (див. README).

INSERT INTO districts (id, name, center_lat, center_lon) VALUES
    (1, 'Галицький',      49.84100, 24.03100),
    (2, 'Залізничний',    49.83500, 23.97000),
    (3, 'Личаківський',   49.83700, 24.07000),
    (4, 'Сихівський',     49.79500, 24.05500),
    (5, 'Франківський',   49.82000, 24.00500),
    (6, 'Шевченківський', 49.86500, 24.02000);

INSERT INTO categories (id, name) VALUES
    (1, 'Спорт'), (2, 'Кіно'), (3, 'Навчання'), (4, 'Прогулянки'),
    (5, 'Настільні ігри'), (6, 'Подорожі'), (7, 'Музика');

INSERT INTO interests (id, name) VALUES
    (1, 'Біг'), (2, 'Футбол'), (3, 'Кіно'), (4, 'Програмування'),
    (5, 'Подорожі'), (6, 'Настільні ігри'), (7, 'Музика'), (8, 'Фотографія'),
    (9, 'Йога'), (10, 'Велосипед'), (11, 'Кава'), (12, 'Книги');

INSERT INTO users (id, email, password_hash, name, birth_date, district_id, bio) VALUES
    (1, 'olena@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Олена',  '2003-04-12', 1, 'Люблю прогулянки старим містом і фотографувати двори.'),
    (2, 'taras@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Тарас',  '2001-09-30', 4, 'Бігаю зранку в парку, шукаю компанію на вихідні.'),
    (3, 'iryna@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Ірина',  '1998-01-05', 3, 'Настільні ігри, кава й довгі розмови.'),
    (4, 'maksym@demo.linkup', '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Максим', '2004-11-21', 6, 'Студент-програміст. Футбол по середах.'),
    (5, 'sofia@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Софія',  '2002-06-17', 1, 'Кіно, книги і джаз.'),
    (6, 'andrii@demo.linkup', '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Андрій', '1995-03-08', 5, 'Велосипед і подорожі Карпатами.'),
    (7, 'marta@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Марта',  '2000-08-02', 2, 'Йога, музика і фотографія.'),
    (8, 'yurii@demo.linkup',  '$argon2id$v=19$m=65536,t=3,p=4$hEJKVgZC+EhvUdW8jI32bg$exhAiNATEQFZ0fJ1CbGFGGMnJs5ZxyvBtNeJ92Cxr+s',
        'Юрій',   '1990-12-14', 3, 'Організовую ігрові вечори.');

INSERT INTO user_interests (user_id, interest_id) VALUES
    (1, 3), (1, 8), (1, 11), (1, 12),
    (2, 1), (2, 2), (2, 10),
    (3, 6), (3, 11), (3, 12), (3, 3),
    (4, 4), (4, 2), (4, 6),
    (5, 3), (5, 12), (5, 7),
    (6, 10), (6, 5), (6, 8),
    (7, 9), (7, 7), (7, 8), (7, 1),
    (8, 6), (8, 4), (8, 11);

-- Час активностей рахується від дня ініціалізації БД за київським часом, щоб демо завжди мало майбутні плани.
INSERT INTO activities (id, host_id, category_id, district_id, title, description, location,
                        latitude, longitude, starts_at, max_participants, status) VALUES
    (1, 1, 4, 1, 'Вечірня прогулянка двориками', 'Неспішна прогулянка центром з фотопаузами.',
        'Площа Ринок, біля фонтану Нептуна', 49.84180, 24.03170, (current_date + interval '2 days 18 hours') AT TIME ZONE 'Europe/Kyiv', 6, 'open'),
    (2, 3, 5, 3, 'Настільні ігри в кав''ярні', 'Кілька коротких партій для новачків і не тільки.',
        'вул. Пекарська, 12, ігрова кав''ярня', 49.83620, 24.04150, (current_date + interval '4 days 17 hours') AT TIME ZONE 'Europe/Kyiv', 5, 'open'),
    (3, 5, 2, 1, 'Перегляд нового фільму', 'Йдемо на вечірній сеанс, потім обговорення.',
        'Кінотеатр на пр. Свободи', 49.84390, 24.02630, (current_date + interval '3 days 19 hours') AT TIME ZONE 'Europe/Kyiv', 4, 'open'),
    (4, 2, 1, 4, 'Ранкова пробіжка 5 км', 'Спокійний темп, підходить для початківців.',
        'Парк «Залізна вода», головний вхід', 49.81640, 24.03470, (current_date + interval '1 day 8 hours') AT TIME ZONE 'Europe/Kyiv', 8, 'open'),
    (5, 4, 1, 6, 'Футбол на штучному полі', 'Граємо 5 на 5, м''яч є.',
        'Стадіон на вул. Замарстинівській', 49.86320, 24.02800, (current_date + interval '5 days 19 hours') AT TIME ZONE 'Europe/Kyiv', 10, 'open'),
    (6, 6, 6, 5, 'Велопоїздка до Винників', 'Близько 30 км, повернення до обіду.',
        'Стрийський парк, верхній вхід', 49.82250, 24.02210, (current_date + interval '6 days 9 hours') AT TIME ZONE 'Europe/Kyiv', 6, 'open'),
    (7, 8, 3, 3, 'Вечір програмування: Python', 'Розбираємо задачі й допомагаємо одне одному.',
        'Коворкінг на вул. Личаківській', 49.83810, 24.05400, (current_date + interval '2 days 18 hours') AT TIME ZONE 'Europe/Kyiv', 3, 'open'),
    (8, 7, 7, 2, 'Джем-сейшн у підвальчику', 'Беріть інструменти або просто приходьте слухати.',
        'вул. Городоцька, музичний клуб', 49.83700, 23.99600, (current_date + interval '7 days 20 hours') AT TIME ZONE 'Europe/Kyiv', 12, 'open'),
    (9, 1, 4, 1, 'Фотопрогулянка на Високий замок', 'Минула прогулянка для історії.',
        'Високий замок, оглядовий майданчик', 49.84830, 24.03920, (current_date - interval '5 days' + interval '18 hours') AT TIME ZONE 'Europe/Kyiv', 5, 'completed');

-- Заявки: частина вже прийнята, частина чекає рішення.
-- Вставка заявки зі статусом pending запускає тригер notify_on_request.
INSERT INTO join_requests (id, activity_id, user_id, status, message, decided_at) VALUES
    (1, 1, 5, 'accepted', 'Залюбки приєднаюсь!', now() - interval '1 day'),
    (2, 1, 7, 'pending',  'Візьму фотоапарат.',  NULL),
    (3, 2, 8, 'accepted', '',                     now() - interval '2 hours'),
    (4, 2, 1, 'pending',  'Ніколи не грала, але хочу спробувати.', NULL),
    (5, 4, 7, 'accepted', '',                     now() - interval '3 hours'),
    (6, 5, 2, 'pending',  'Граю в захисті.',     NULL),
    (7, 7, 4, 'accepted', '',                     now() - interval '1 day'),
    (8, 7, 2, 'accepted', '',                     now() - interval '1 day'),
    (9, 9, 5, 'accepted', '',                     now() - interval '6 days');

INSERT INTO friendships (user_low_id, user_high_id, requested_by, status) VALUES
    (1, 5, 1, 'accepted'),
    (1, 3, 3, 'accepted'),
    (2, 7, 7, 'accepted'),
    (1, 7, 7, 'pending'),
    (4, 8, 4, 'pending');

INSERT INTO messages (sender_id, recipient_id, body, created_at, read_at) VALUES
    (5, 1, 'Привіт! Я буду на прогулянці в четвер.',   now() - interval '1 day',     now() - interval '23 hours'),
    (1, 5, 'Супер, зустрінемось біля фонтану.',         now() - interval '23 hours', now() - interval '22 hours'),
    (3, 1, 'Приходь у суботу на ігри, буде весело!',   now() - interval '2 hours',  NULL),
    (7, 2, 'Завтра біжимо о восьмій?',                 now() - interval '5 hours',  NULL);

-- Після вставки з явними id потрібно зсунути лічильники, інакше наступна вставка дасть конфлікт ключа.
SELECT setval(pg_get_serial_sequence('districts', 'id'),     (SELECT max(id) FROM districts));
SELECT setval(pg_get_serial_sequence('categories', 'id'),    (SELECT max(id) FROM categories));
SELECT setval(pg_get_serial_sequence('interests', 'id'),     (SELECT max(id) FROM interests));
SELECT setval(pg_get_serial_sequence('users', 'id'),         (SELECT max(id) FROM users));
SELECT setval(pg_get_serial_sequence('activities', 'id'),    (SELECT max(id) FROM activities));
SELECT setval(pg_get_serial_sequence('join_requests', 'id'), (SELECT max(id) FROM join_requests));
