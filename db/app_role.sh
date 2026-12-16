#!/bin/sh
# Створює окрему роль для вебзастосунку. Пароль береться зі змінної LINKUP_DB_APP_PASSWORD (.env).
# Права ролі описано в db/grants.sql, який Docker виконує одразу після цього скрипту.
# Запускається один раз, коли том бази порожній, після schema.sql, views.sql і seed.sql.
set -eu

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv app_password LINKUP_DB_APP_PASSWORD
CREATE ROLE linkup_app LOGIN PASSWORD :'app_password';
SQL
