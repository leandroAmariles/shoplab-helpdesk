# Contrato del perfil `mlops` de `infra/docker-compose.yml`

Arranque: `docker compose -f infra/docker-compose.yml --profile mlops up -d --wait mlflow` (o `make mlops`).

| Servicio | Imagen | Puerto en el host | Persistencia | Depende de |
|---|---|---|---|---|
| `mlflow-db-init` | la de `postgres` | — | — (un solo disparo, idempotente) | `postgres` sano |
| `mlflow-minio` | misma imagen fijada que `langfuse-minio` | ninguno | volumen `mlflow_minio_data`, bucket `mlflow` | — |
| `mlflow` | `ghcr.io/mlflow/mlflow:v3.18.0-full` | `127.0.0.1:${MLFLOW_PORT:-5001}` → 5000 | — | `mlflow-db-init` terminado, `mlflow-minio` sano |

- Pedir solo `mlflow` levanta también `postgres`, pero no el resto del stack.
- Sin `--profile mlops` no arranca ninguno de los tres.
- Metadatos: base `shoplab`, esquema `mlflow`, rol `mlflow` sin acceso a otros esquemas.
- Artefactos: el servidor hace de proxy; las credenciales S3 solo existen en `mlflow` y `mlflow-minio`.
- Healthcheck de `mlflow`: `GET /health`.

| Variable | Valor local por defecto |
|---|---|
| `MLFLOW_IMAGE` | `ghcr.io/mlflow/mlflow:v3.18.0-full` |
| `MLFLOW_MINIO_IMAGE` | el digest de `langfuse-minio` |
| `MLFLOW_PORT` | `5001` |
| `MLFLOW_DB_PASSWORD` | `change-me-local-only` |
| `MLFLOW_S3_PASSWORD` | `change-me-local-only` |

**Bajada**: `make down` incluye `--profile mlops` y no borra volúmenes.

**Reinicio desde cero** (destructivo, a mano): detener `mlflow`, ejecutar `DROP SCHEMA mlflow CASCADE` en `shoplab` y
borrar el volumen `mlflow_minio_data`.
