@echo off
rem Pruebas de MAKeeping contra PostgreSQL real en Docker (contenedor makeeping-pg-test, puerto 55434).
rem Requiere Docker Desktop en marcha y Python 3.12 con requirements-dev.txt instalado.
setlocal
cd /d "%~dp0servidor"

docker info >nul 2>&1
if errorlevel 1 (
  echo Docker no esta en marcha. Abre Docker Desktop y vuelve a lanzar este archivo.
  pause
  exit /b 1
)

docker container inspect makeeping-pg-test >nul 2>&1
if errorlevel 1 (
  echo Creando la base de datos de pruebas...
  docker run -d --name makeeping-pg-test -e POSTGRES_USER=owner -e POSTGRES_PASSWORD=owner -e POSTGRES_DB=makeeping_test -p 127.0.0.1:55434:5432 postgres:16-alpine >nul
  if errorlevel 1 ( echo No se ha podido crear el contenedor. & pause & exit /b 1 )
  timeout /t 6 /nobreak >nul
  docker exec makeeping-pg-test psql -U owner -d makeeping_test -c "CREATE ROLE makeeping_owner LOGIN PASSWORD 'owner_dev'; CREATE ROLE makeeping_app LOGIN PASSWORD 'app_dev'; ALTER DATABASE makeeping_test OWNER TO makeeping_owner; ALTER SCHEMA public OWNER TO makeeping_owner;"
) else (
  docker start makeeping-pg-test >nul
)

python -m pytest -q
pause
