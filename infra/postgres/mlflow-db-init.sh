#!/usr/bin/env bash
# Rol y esquema de MLflow en la base de la aplicacion (LAB-119). El rol solo es dueno de su esquema `mlflow` y no recibe
# permisos sobre ningun otro. Idempotente; funciona tambien sobre un volumen que ya existe.
# Entorno: MLFLOW_DB_PASSWORD (obligatoria); PGHOST, PGUSER (superusuario) y PGPASSWORD para llegar al servidor;
# APP_DB (base donde vive el esquema).
set -euo pipefail

: "${MLFLOW_DB_PASSWORD:?falta MLFLOW_DB_PASSWORD}"
PGUSER="${PGUSER:-shoplab}"
APP_DB="${APP_DB:-shoplab}"
export PGUSER

psql -v ON_ERROR_STOP=1 -q -d "$APP_DB" -v password="$MLFLOW_DB_PASSWORD" -v app_db="$APP_DB" <<'SQL'
-- The init containers start at the same time and change the same database: only one runs at once (LAB-157).
DO $$ BEGIN PERFORM pg_advisory_lock(hashtext('shoplab-db-init')); END $$;
SELECT 'CREATE ROLE mlflow LOGIN' WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'mlflow')
\gexec
ALTER ROLE mlflow LOGIN PASSWORD :'password';
GRANT CONNECT ON DATABASE :"app_db" TO mlflow;
CREATE SCHEMA IF NOT EXISTS mlflow AUTHORIZATION mlflow;
ALTER ROLE mlflow IN DATABASE :"app_db" SET search_path = mlflow;
SQL

echo "esquema 'mlflow' listo en la base '$APP_DB'"
