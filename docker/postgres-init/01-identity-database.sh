#!/bin/sh
# Two login roles. seven23_app can use only the seven23 database.
# identity_app can use only the identity database.
# The POSTGRES_USER superuser stays for administration and is not put in either app URL.
# Alpine Postgres images ship /bin/sh, not bash.
set -eu

if [ -z "${SEVEN23_DB_PASSWORD:-}" ] || [ -z "${IDENTITY_DB_PASSWORD:-}" ]; then
  echo "SEVEN23_DB_PASSWORD and IDENTITY_DB_PASSWORD are required." >&2
  exit 1
fi

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  -v seven23_db_password="$SEVEN23_DB_PASSWORD" \
  -v identity_db_password="$IDENTITY_DB_PASSWORD" <<'SQL'
CREATE ROLE seven23_app LOGIN PASSWORD :'seven23_db_password';
CREATE ROLE identity_app LOGIN PASSWORD :'identity_db_password';
CREATE DATABASE identity OWNER identity_app;
REVOKE ALL ON DATABASE seven23 FROM PUBLIC;
REVOKE ALL ON DATABASE identity FROM PUBLIC;
GRANT CONNECT, TEMP ON DATABASE seven23 TO seven23_app;
GRANT CONNECT, TEMP ON DATABASE identity TO identity_app;
ALTER DATABASE seven23 OWNER TO seven23_app;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname seven23 <<'SQL'
ALTER SCHEMA public OWNER TO seven23_app;
GRANT ALL ON SCHEMA public TO seven23_app;
SQL

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname identity <<'SQL'
ALTER SCHEMA public OWNER TO identity_app;
GRANT ALL ON SCHEMA public TO identity_app;
SQL
