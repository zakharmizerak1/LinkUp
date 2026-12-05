#!/bin/sh
# Створює окрему роль для вебзастосунку з мінімальними правами.
# Застосунок може читати й змінювати дані, але не може змінювати схему (CREATE, DROP, ALTER).
# Запускається Docker один раз, коли том бази порожній, після schema.sql, views.sql і seed.sql.
set -eu

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv app_password LINKUP_DB_APP_PASSWORD
CREATE ROLE linkup_app LOGIN PASSWORD :'app_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO linkup_app;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO linkup_app;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO linkup_app;
SQL
