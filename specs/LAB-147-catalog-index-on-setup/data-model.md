# Modelo de datos: LAB-147

No hay entidades, tablas ni DTO nuevos. El script consume `CatalogSyncStatusResponse` del contrato de retrieval
(`retrieval-api.yaml`) sin cambiarlo.

## Campos que lee `catalog-sync.sh`

| Campo | Uso |
|---|---|
| `status` | `RUNNING` espera; `COMPLETED` termina; `FAILED`, `IDLE` o desconocido fallan |
| `runId` | de la respuesta `202`: solo se acepta el resultado de esa ejecución |
| `productsRead` | `0` con `COMPLETED` es un catálogo vacío: falla |
| `indexedCount`, `unchangedCount`, `deletedCount` | se muestran en el avance y en el resumen |
| `failedCount` | `> 0` se avisa con el número |
| `errorCode`, `errorDetail` | se muestran si el estado es `FAILED` |

## Variables del script

| Variable | Por defecto | Qué controla |
|---|---|---|
| `INGRESS_PORT` | `8080` | Puerto del ingress o del gateway en el host |
| `BASE_URL` | `http://127.0.0.1:$INGRESS_PORT` | Dirección base de la API |
| `CATALOG_SYNC_TIMEOUT` | `3600` | Segundos máximos de espera |
| `CATALOG_SYNC_POLL` | `5` | Segundos entre consultas del estado |
