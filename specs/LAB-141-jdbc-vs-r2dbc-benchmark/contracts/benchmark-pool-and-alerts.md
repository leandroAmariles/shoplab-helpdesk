# Contracts: Benchmark aislado, Stub OpenAI, Dashboard R2DBC y Alertas (LAB-141)

**Feature**: `specs/LAB-141-jdbc-vs-r2dbc-benchmark/spec.md` | **Fecha**: 2026-12-29

---

## 1. Contrato del stub OpenAI-compatible (`shoplab-helpdesk/load-tests/stub/openai_stub.py`)

Implementado en Python 3.12 (`asyncio`, biblioteca estándar, sin dependencias externas), escuchando en `0.0.0.0:4000` dentro de la red aislada `bench-net`.

### 1.1 Endpoints

1. **`GET /health`**:
   - Respuesta `200 OK`, `{"status": "ok", "fixtureQueries": <n>}`.
2. **`POST /v1/embeddings`**:
   - Entrada OpenAI-compatible: `{"model": "...", "input": "texto" | ["t1", "t2", ...]}`.
   - Salida `200 OK`:
     ```json
     {
       "object": "list",
       "data": [
         { "object": "embedding", "index": 0, "embedding": [0.0123, "... (1024 floats)"] }
       ],
       "model": "embeddings",
       "usage": { "prompt_tokens": 12, "total_tokens": 12 }
     }
     ```
   - Resolución del vector:
     1. Normaliza el texto (`strip().lower()`). Si existe en `embeddings-fixture.json`, devuelve el vector `bge-m3` real precalculado (1 024 floats).
     2. Si no existe (p. ej. chunks sintéticos del lote E3), genera un vector determinista L2-normalizado de 1 024 dimensiones derivado de `SHA-256(text)` (latencia configurada por `STUB_EMBED_DELAY_MS`, por defecto `5 ms`).
3. **`POST /v1/chat/completions`**:
   - Entrada OpenAI-compatible: `{"model": "...", "messages": [...], "stream": true|false}`.
   - Si `stream: true`: responde `200 OK` con `Content-Type: text/event-stream; charset=utf-8` y `Transfer-Encoding: chunked`:
     - espera `STUB_TTFT_MS` (por defecto `120 ms`);
     - emite `STUB_TOKEN_COUNT` (por defecto `24`) bloques `data: {"id":"chatcmpl-bench-...","object":"chat.completion.chunk","created":...,"model":"chat","choices":[{"index":0,"delta":{"content":"... "},"finish_reason":null}]}\n\n` separados por `STUB_TOKEN_INTERVAL_MS` (por defecto `60 ms`, duración total de stream `~1,56 s`, suficiente para solapar 50 y 200 streams concurrentes);
     - emite bloque final con `finish_reason: "stop"` y `usage` si `stream_options.include_usage` es verdadero, seguido de `data: [DONE]\n\n`.
   - Si `stream: false`: devuelve una respuesta JSON `chat.completion` tras `STUB_TTFT_MS`.

---

## 2. Contrato del Compose aislado (`shoplab-helpdesk/infra/docker-compose.benchmark.yml`)

- **Nombre de proyecto fijo**: `name: shoplab-bench`.
- **Aislamiento obligatorio**:
  - Red propia `bench-net` (no usa la red de `shoplab`).
  - Volumen anónimo/ephemeral `bench_pgdata` (o `tmpfs`, **nunca** `pgdata` del compose normal); destruido con `docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml down -v`.
  - Puertos expuestos al host exclusivamente en `127.0.0.1` con puerto efímero aleatorio (`"127.0.0.1::8080"`, `"127.0.0.1::8082"`, `"127.0.0.1::8083"`, `"127.0.0.1::5432"`, `"127.0.0.1::9090"`), descubiertos en tiempo de ejecución con `docker compose ... port <servicio> <puerto>`, evitando cualquier choque con `make up` o `make up-all`.
  - Sin contenedores `ollama`, `litellm`, `grafana`, `langfuse` ni `mlflow`.
- **Servicios y variables clave**:
  - `bench-postgres`: `pgvector/pgvector:0.8.7-pg16`, scripts `infra/postgres/init/01-extensions.sql`, `retrieval-db-init.sh` y `chat-db-init.sh` montados en solo lectura.
  - `bench-stub`: `python:3.12-slim` (versión fija por tag/digest) ejecutando `openai_stub.py` con `embeddings-fixture.json` montado en `:ro`.
  - `bench-ingest`: `ghcr.io/leandroamariles/ingest:v0.26.0`.
  - `bench-retrieval`: `ghcr.io/leandroamariles/retrieval-service:v0.7.0` con:
    - `SHOPLAB_PERSISTENCE_MODE: ${BENCH_PERSISTENCE_MODE:-jdbc}`
    - `SPRING_AI_OPENAI_BASE_URL: http://bench-stub:4000/v1`
    - `SPRING_R2DBC_POOL_INITIAL_SIZE: ${BENCH_R2DBC_POOL_INITIAL_SIZE:-2}`
    - `SPRING_R2DBC_POOL_MAX_SIZE: ${BENCH_R2DBC_POOL_MAX_SIZE:-10}`
    - `SPRING_R2DBC_POOL_MAX_ACQUIRE_TIME: ${BENCH_R2DBC_POOL_MAX_ACQUIRE_TIME:-5s}`
    - `SPRING_DATASOURCE_HIKARI_MAXIMUM_POOL_SIZE: ${BENCH_HIKARI_MAX_POOL_SIZE:-10}`
    - `MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE: health,prometheus,threaddump` *(exclusivo de este compose de benchmark)*
  - `bench-chat`: `ghcr.io/leandroamariles/chat-service:v0.7.0` con las mismas variables de persistencia, pool y `threaddump`, más:
    - `SPRING_AI_OPENAI_BASE_URL: http://bench-stub:4000/v1`
    - `SHOPLAB_RETRIEVAL_CLIENT_BASE_URL: http://bench-retrieval:8080`
    - `SHOPLAB_CHAT_RAG_SEARCH_MODE: ${BENCH_CHAT_RAG_SEARCH_MODE:-hybrid}`
    - `SHOPLAB_CHAT_TRACING_ENABLED: "false"`
    - `SHOPLAB_CHAT_PROMPTS_ENABLED: "false"`
  - `bench-gateway`: `ghcr.io/leandroamariles/gateway:v0.2.0` enrutando `/api/chat` → `http://bench-chat:8080` y `/api/documents`, `/api/knowledge` → `http://bench-retrieval:8080`.
  - `bench-prometheus`: `prom/prometheus:v3.16.0` montando `infra/observability/prometheus/prometheus.benchmark.yml` (`scrape_interval: 5s`, objetivos `bench-gateway:8080`, `bench-chat:8080`, `bench-retrieval:8080`).

---

## 3. Contrato del orquestador (`load-tests/scripts/run-benchmark.sh`) y scripts k6

### 3.1 Interfaz de ejecución

```bash
make benchmark-r2dbc BENCH_SCENARIO=bench-smoke BENCH_MODE=r2dbc
make benchmark-r2dbc BENCH_SCENARIO=chat-50 BENCH_MODE=jdbc CONFIRM_HEAVY=1
make benchmark-r2dbc BENCH_SCENARIO=chat-200 BENCH_MODE=r2dbc CONFIRM_HEAVY=1
make benchmark-r2dbc BENCH_SCENARIO=hybrid-burst BENCH_MODE=jdbc CONFIRM_HEAVY=1
make benchmark-r2dbc BENCH_SCENARIO=index-while-search BENCH_MODE=r2dbc CONFIRM_HEAVY=1
```

### 3.2 Reglas obligatorias de seguridad y aislamiento

1. **Bloqueo sin confirmación para carga pesada**: cualquier `BENCH_SCENARIO` distinto de `bench-smoke` falla con código `2` si `CONFIRM_HEAVY != 1` (en flujos con agente, el agente DEBE obtener autorización explícita del usuario mediante `ask` antes de pasar `CONFIRM_HEAVY=1`).
2. **Pre-flight de memoria y sanidad**:
   - Comprueba RAM libre del host `>= BENCH_MIN_FREE_RAM_GB` (por defecto `2.0 GB`; aviso si `< 4.0 GB`).
   - Comprueba `bench-gateway`, `bench-chat`, `bench-retrieval`, `bench-stub` y `bench-prometheus` en `UP`.
   - Comprueba que el modo de persistencia activo de `bench-chat` y `bench-retrieval` coincide con `BENCH_MODE` (verificando logs de arranque y presencia de `r2dbc_pool_*` en `r2dbc` o `hikaricp_connections_*` en `jdbc`).
   - Envía 1 petición de calentamiento a `POST /api/chat` y exige `event: sources`, `event: token` y `event: done` (falla rápido si cae en `no_context`).
3. **Vigilante de RAM y muestreador en paralelo**:
   - Durante la corrida, un proceso en segundo plano consulta cada `5 s`:
     - RAM libre del host y memoria de Docker (`docker stats --no-stream`); si cruza el umbral (`host_free < BENCH_MIN_FREE_RAM_GB` o `docker_pct > BENCH_MAX_DOCKER_MEM_PCT`), envía `SIGINT` ordenado a k6 y registra `abortReason = "low_memory_guard"`.
     - `/actuator/threaddump` de `bench-chat` y `bench-retrieval` (con respaldo `docker exec ... cat /proc/1/task/*/comm`) contando hilos `boundedElastic-*` (total y `RUNNABLE`).
4. **Limpieza determinista (`trap EXIT INT TERM`)**:
   - Al terminar cada corrida (con éxito, aborto o `Ctrl-C`), espera `10 s` (`2 × scrape_interval` de `bench-prometheus`), descarga las series temporales del rango `[start, end]` desde `bench-prometheus` (`/api/v1/query_range`), genera `summary.json`, `metrics-timeseries.json` y `report.md` en `load-tests/results/runs/<run-id>/`, y si `BENCH_KEEP_STACK != 1`, ejecuta `docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml down -v`.

---

## 4. Contrato del dashboard `ShopLab · R2DBC Pool` (`shoplab-helpdesk`)

- **Archivo**: `shoplab-helpdesk/infra/observability/dashboards/r2dbc-pool.json`.
- **Registro Kustomize**: añadir en `shoplab-helpdesk/infra/observability/kustomization.yaml`:
  ```yaml
  - name: shoplab-dashboard-r2dbc-pool
    files:
      - dashboards/r2dbc-pool.json
  ```
- **Reglas de `check-dashboards.sh`**: `uid: "shoplab-r2dbc-pool"` único, `title: "ShopLab · R2DBC Pool"` único, variable `datasource` (tipo `datasource`, consulta `prometheus`), ningún `datasource.uid` fijo en paneles.
- **Invariante**: `http.json`, `jvm.json`, `pods.json`, `health.json`, `llm-cost.json` y `chat-slos.json` permanecen byte a byte idénticos.

---

## 5. Contrato de alertas `PrometheusRule/r2dbc-pool` (`shoplab-infra`)

### 5.1 Manifiesto `shoplab-infra/k8s/base/alerts/r2dbc-pool-prometheusrule.yaml`

*(Los nombres exactos `r2dbc_pool_acquired_connections`, `r2dbc_pool_max_allocated_connections` y `r2dbc_pool_pending_connections` quedan marcados **`A comprobar`** frente a `/actuator/prometheus` real de `chat-service:v0.7.0` y `retrieval-service:v0.7.0` en la primera pasada `smoke`.)*

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: r2dbc-pool
  labels:
    app.kubernetes.io/name: r2dbc-pool
spec:
  groups:
    - name: r2dbc-pool
      rules:
        - alert: R2dbcPoolHighUtilization
          expr: |
            (
              sum by (application, instance) (r2dbc_pool_acquired_connections{namespace="shoplab-dev"})
              /
              (sum by (application, instance) (r2dbc_pool_max_allocated_connections{namespace="shoplab-dev"}) > 0)
            ) > 0.85
          for: 5m
          labels:
            severity: warning
            component: r2dbc-pool
          annotations:
            summary: Utilización alta del pool R2DBC en {{ $labels.application }}
            description: >-
              El pool R2DBC de {{ $labels.application }} ({{ $labels.instance }}) supera el 85 % de conexiones
              adquiridas desde hace más de 5 minutos (valor actual: {{ $value | humanizePercentage }}). Revisa el
              dashboard «ShopLab · R2DBC Pool».

        - alert: R2dbcPoolPendingRequests
          expr: |
            sum by (application, instance) (r2dbc_pool_pending_connections{namespace="shoplab-dev"}) > 0
          for: 2m
          labels:
            severity: warning
            component: r2dbc-pool
          annotations:
            summary: Peticiones en espera en el pool R2DBC de {{ $labels.application }}
            description: >-
              {{ $labels.application }} ({{ $labels.instance }}) mantiene peticiones pendientes de conexión R2DBC
              desde hace más de 2 minutos (pendientes: {{ $value }}). Revisa «ShopLab · R2DBC Pool» y el límite
              max_connections de PostgreSQL.

        - alert: R2dbcPoolExhausted
          expr: |
            (
              sum by (application, instance) (r2dbc_pool_acquired_connections{namespace="shoplab-dev"})
              >=
              (sum by (application, instance) (r2dbc_pool_max_allocated_connections{namespace="shoplab-dev"}) > 0)
            )
            and
            (sum by (application, instance) (r2dbc_pool_pending_connections{namespace="shoplab-dev"}) > 0)
          for: 1m
          labels:
            severity: critical
            component: r2dbc-pool
          annotations:
            summary: Pool R2DBC agotado en {{ $labels.application }}
            description: >-
              El pool R2DBC de {{ $labels.application }} ({{ $labels.instance }}) está al 100 % de su capacidad con
              peticiones pendientes desde hace más de 1 minuto. Las peticiones pueden fallar por max-acquire-time (503).
              Revisa «ShopLab · R2DBC Pool» y PostgreSQL.
```

### 5.2 Casos obligatorios en `shoplab-infra/rules-tests/r2dbc-pool.test.yaml`

1. `R2dbcPoolHighUtilization` dispara tras `for: 5m` cuando `acquired / max_allocated > 0.85`, y **no** dispara con pico breve (`< 5m`) ni con utilización `<= 0.85`.
2. `R2dbcPoolPendingRequests` dispara tras `for: 2m` cuando `pending > 0`, y **no** dispara con pico breve (`< 2m`) ni con `pending == 0`.
3. `R2dbcPoolExhausted` dispara tras `for: 1m` cuando `acquired >= max_allocated` y `pending > 0`, y **no** dispara si solo hay `acquired == max_allocated` sin pendientes ni con picos `< 1m`.
4. **Aislamiento en modo `jdbc` / reposo**: sin series `r2dbc_pool_*` o con `max_allocated == 0`, ninguna de las 3 alertas dispara (cero `NaN`, cero falsos positivos).
5. **Recuperación**: al bajar `acquired` y `pending` a `0`, las alertas dejan de estar activas.

---

## 6. Contrato del informe final (`shoplab-helpdesk/docs/rendimiento-jdbc-vs-r2dbc.md`)

Secciones obligatorias:
1. **Resumen ejecutivo y veredicto (puerta del 10 %)**: conclusión clara (`APROBADO para LAB-142` o `BLOQUEO: abrir historia de seguimiento en Jira antes de retirar JDBC`).
2. **Entorno, versiones y metodología de dos niveles**: hardware exacto, versiones (`chat-service:v0.7.0`, `retrieval-service:v0.7.0`, `gateway:v0.2.0`, `pgvector:0.8.7-pg16`, `k6:1.1.0`), explicación del aislamiento (`shoplab-bench`, stub OpenAI-compatible con embeddings `bge-m3` precalculados y por qué 50/200 streams no corren sobre Ollama local).
3. **Resultados comparativos `jdbc` frente a `r2dbc` (Nivel 1)**: una tabla por escenario (E1a `50 streams`, E1b `200 streams`, E2 `ráfaga hybrid`, E3 `indexado concurrente`) con columnas `Métrica`, `JDBC`, `R2DBC`, `Delta (%)` y `run-id`, cubriendo p50/p95/p99 latencia y TTFT, tasa de error, hilos vivos, hilos `boundedElastic`, conexiones activas/pendientes del pool, CPU y memoria.
4. **Comprobación acotada con Ollama real (Nivel 2, `A comprobar`)**: tabla `jdbc` vs `r2dbc` a `<= 6 VUs` si fue aprobada por el usuario, o constancia explícita si se omitió.
5. **Calibración del pool R2DBC y presupuesto frente a `max_connections`**: barrido de tamaño de pool (si aplicó), valor fijado en `shoplab-service-template` (y variables `SPRING_R2DBC_POOL_*` en `shoplab-infra`/compose si cambió), y tabla completa de suma de conexiones frente a `SHOW max_connections` y `SHOW superuser_reserved_connections`.
6. **Observabilidad y seguimiento**: referencia a `ShopLab · R2DBC Pool`, `PrometheusRule/r2dbc-pool`, artefactos curados en `load-tests/results/reference/benchmark-jdbc-r2dbc/` y, si algún escenario superó `+10 %` de regresión, detalle de causa raíz e historia de seguimiento propuesta.
