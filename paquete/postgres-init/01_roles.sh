#!/bin/sh
# Solo se ejecuta la primera vez (base de datos vacía). Crea los dos roles de MAKeeping:
#  - makeeping_owner: propietario de las tablas (lo usa únicamente el servicio «migrar»).
#  - makeeping_app:   la aplicación; sin BYPASSRLS, sin crear tablas ni roles.
set -eu
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<SQL
CREATE ROLE makeeping_owner LOGIN PASSWORD '${MAKEEPING_OWNER_PASSWORD}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
CREATE ROLE makeeping_app   LOGIN PASSWORD '${MAKEEPING_APP_PASSWORD}'   NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
ALTER DATABASE ${POSTGRES_DB} OWNER TO makeeping_owner;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
ALTER SCHEMA public OWNER TO makeeping_owner;
GRANT USAGE ON SCHEMA public TO makeeping_app;
REVOKE CREATE ON SCHEMA public FROM makeeping_app;
SQL
