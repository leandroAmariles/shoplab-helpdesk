# Research: LAB-147 — Preparar el entorno deja funcionando la búsqueda de productos

Leído en `shoplab-infra` (`main`, tras LAB-158): `Makefile`, `scripts/seed.sh`, `scripts/lib.sh`,
`scripts/tests/`, `.github/workflows/ci.yml`; y en `shoplab-contracts`: `retrieval-api.yaml`. Medido en dev el
2026-12-09.

## Causa confirmada

`scripts/seed.sh` solo sube los documentos de `data/kb` (`POST /api/documents`). Nada llama a
`POST /api/knowledge/catalog/sync`, así que en un entorno nuevo la base de productos de `retrieval-service` queda vacía
(`results: []`, sincronización `IDLE`). El README de `shoplab-helpdesk` tampoco menciona ni `make seed` ni la
sincronización; en el camino sin clúster (`make up-all`) tampoco hay ningún paso.

## Lo que ya da la sincronización (no hay que tocar `retrieval-service`)

Contrato (`retrieval-api.yaml`): `POST /catalog/sync` responde `202` con el estado, `409` si ya hay una en curso
(`SLHD_RETR_00012`), `503` si la base no está disponible. `GET /catalog/sync/status` devuelve `status`
(`IDLE|RUNNING|COMPLETED|FAILED`), `runId`, `productsRead`, `indexedCount`, `unchangedCount`, `deletedCount`,
`failedCount`, `errorCode` y `errorDetail`.

**Idempotencia (FR-003, SC-002), medida en dev:** con el índice ya cargado (32.951 productos), una sincronización sin
`force` terminó `COMPLETED` en 84 s con `indexedCount=0`, `unchangedCount=32951`, `failedCount=0`. La primera carga
tardó unos 11 minutos con GPU. La spec dejaba abierto ampliar el alcance si no fuera idempotente; no hace falta.

## Decisión 1 — Un script aparte que `seed.sh` invoca

`scripts/catalog-sync.sh` lanza la sincronización, espera y devuelve éxito o error; `scripts/seed.sh` lo llama después
de cargar los documentos (FR-001). Separarlo permite probarlo con un `curl` simulado y reutilizarlo sin clúster
(FR-005): `BASE_URL`/`INGRESS_PORT` apuntan al gateway de `make up-all` (8080).

Comportamiento (cada punto es un caso de la spec):

| Situación | Comportamiento |
|---|---|
| `202` | espera a su `runId` |
| `409` (ya hay una en marcha) | lo dice y espera a la existente; no falla |
| Sin respuesta, `503` u otro código | falla pronto con un mensaje que nombra el servicio y el código |
| `RUNNING` | muestra el avance (leídos / indexados / sin cambios) cada 30 s |
| `COMPLETED` | resume los contadores; `failedCount > 0` se avisa con el número y no se oculta |
| `COMPLETED` con `productsRead = 0` | falla: no se da por bueno un índice vacío |
| `FAILED` | falla con `errorCode` y `errorDetail` |
| `IDLE` tras lanzarla, o un estado desconocido | falla con el estado recibido |
| Tiempo máximo (`CATALOG_SYNC_TIMEOUT`, 3600 s por defecto) | falla diciendo que la sincronización sigue en el servidor y que repetir `make seed` la espera |
| Ctrl+C | la sincronización sigue en el servidor; repetir `make seed` recibe `409` y espera a la existente |
| Fallos de consulta del estado | tolera hasta 5 seguidos; el sexto falla |

**Por qué 3600 s por defecto:** con GPU son ~11 minutos; en CPU los embeddings son varias veces más lentos
(`SEED_TIMEOUT` de los documentos ya parte de 300 s por documento por eso). Es configurable.

**Alternativas descartadas**: lanzar la sincronización desde `make up` (alarga `make up` ~11 minutos; la spec lo
descarta); un objetivo nuevo `make catalog` (la spec pide ampliar `make seed`); sincronizar con `maxProducts` para ir
más rápido (deja un índice parcial); `force=true` (recalcula todo, contra FR-003).

## Decisión 2 — Pruebas con un `curl` simulado

`scripts/tests/*.test.sh` ya prueba scripts sin Docker ni red (`make test-ci-scripts`, que corre en CI). La prueba nueva
pone un `curl` falso en el `PATH` que responde en secuencia según archivos de un directorio temporal, y comprueba el
código de salida y el mensaje de cada fila de la tabla. Se escribe antes que el script.

## Decisión 3 — Documentación (FR-004, FR-005)

- `shoplab-infra`: comentario de `make seed` y cabecera del script (qué hace y cuánto tarda).
- `shoplab-helpdesk/README.md`: tras `make up`, el paso `make seed` con su duración (~11 min la primera vez con GPU;
  ~1,5 min al repetirlo); en la sección de `make up-all`, el equivalente: ejecutar el mismo script apuntando al
  gateway en 8080.

## Lo que no cambia

`retrieval-service`, `catalog-service`, los contratos y `make up` (no lanza la sincronización).
