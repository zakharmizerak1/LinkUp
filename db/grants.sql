-- LinkUp — права ролі вебзастосунку linkup_app (принцип найменших привілеїв).
-- Роль створює db/app_role.sh. Цей файл можна виконувати повторно: спершу забирає всі права, потім видає потрібні.
-- Власник схеми linkup_owner (DBeaver, тести) має всі права і тут не згадується.

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM linkup_app;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;          -- ніхто, крім власника, не створює таблиць
GRANT USAGE ON SCHEMA public TO linkup_app;

-- Довідники. Райони лише читаються; категорії та інтереси веде адміністратор.
GRANT SELECT                         ON districts                TO linkup_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON categories, interests    TO linkup_app;

-- Користувачі не видаляються через сайт (лише блокуються), тому DELETE не потрібен.
GRANT SELECT, INSERT, UPDATE         ON users                    TO linkup_app;
GRANT SELECT, INSERT, DELETE         ON user_interests           TO linkup_app;  -- інтереси замінюються цілком

GRANT SELECT, INSERT, UPDATE, DELETE ON activities               TO linkup_app;
-- Заявки не видаляються: скасування — це status = 'cancelled'.
GRANT SELECT, INSERT, UPDATE         ON join_requests            TO linkup_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON friendships              TO linkup_app;
-- UPDATE лише для позначки read_at.
GRANT SELECT, INSERT, UPDATE         ON messages, notifications  TO linkup_app;

-- Службові таблиці: рядки додаються й видаляються, але не змінюються.
GRANT SELECT, INSERT, DELETE         ON sessions, login_attempts TO linkup_app;

-- Представлення лише для читання.
GRANT SELECT ON v_activity_capacity, v_interest_counts, v_user_match, v_admin_stats TO linkup_app;

-- Лічильники id (identity) потрібні для INSERT.
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO linkup_app;
