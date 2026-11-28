#!/bin/sh
set -eu

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" --set ON_ERROR_STOP=1 <<'SQL'
\getenv owner_password LINKUP_DB_OWNER_PASSWORD
\getenv app_password LINKUP_DB_APP_PASSWORD
CREATE ROLE linkup_owner LOGIN PASSWORD :'owner_password';
CREATE ROLE linkup_app LOGIN PASSWORD :'app_password';
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO linkup_owner;
GRANT CREATE ON DATABASE linkup TO linkup_owner;
GRANT USAGE ON SCHEMA public TO linkup_app;
SQL
