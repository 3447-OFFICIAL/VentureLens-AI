#!/bin/sh
# Row-level security does not apply to superusers, so the app gets its own ordinary role.
set -e
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" -v password="$APP_DB_PASSWORD" <<'SQL'
CREATE ROLE venturelens LOGIN PASSWORD :'password' NOSUPERUSER NOBYPASSRLS;
ALTER DATABASE venturelens OWNER TO venturelens;
ALTER SCHEMA public OWNER TO venturelens;
SQL
