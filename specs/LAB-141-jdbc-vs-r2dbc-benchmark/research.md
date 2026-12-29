# Research: Comparativa de rendimiento JDBC frente a R2DBC bajo carga (LAB-141)

**Fecha**: 2026-12-29 | **Rama**: `feature/LAB-141-jdbc-vs-r2dbc-benchmark`

## 1. Hallazgos verificados en `origin/main` de los repositorios

### 1.1 Estado de los servicios y versiones disponibles

| Repositorio | Última release (`origin/main`) | Persistencia en `compose` | Persistencia en `dev` (`shoplab-infra`) | Pool R2DBC actual (`application.yml`) | Pool Hikari actual (`jdbc`) |
| --- | --- | --- | --- | --- | --- |
| `shoplab-chat-service` | `v0.7.0` (`2998601`, LAB-137) | `r2dbc` (sin variable override en `docker-compose.yml`) | `jdbc` (pin LAB-137) | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s` | Defecto Hikari (`maximumPoolSize: 10`) |
| `shoplab-retrieval-service` | `v0.7.0` (`0664f85`, LAB-139) | `${SHOPLAB_RETRIEVAL_PERSISTENCE_MODE:-r2dbc}` | `jdbc` (pin LAB-138) | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s` | Defecto Hikari (`maximumPoolSize: 10`) |
| `shoplab-eval-service` | `v0.2.0` (`9ea460d`, LAB-136) | `r2dbc` | `jdbc` (pin LAB-136) | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s` | Defecto Hikari (`10`) |
| `shoplab-catalog-service` | `v0.3.0` (`2c55801`, LAB-140) | `${SHOPLAB_CATALOG_PERSISTENCE_MODE:-r2dbc}` | `jdbc` (pin LAB-140) | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s` | Defecto Hikari (`10`) |
| `shoplab-service-template` | `origin/main` (`5094189`, LAB-134/135) | — | — | `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s` | — |

Hallazgos adicionales en código fuente:
- Ambos `Dockerfile` (`shoplab-chat-service` y `shoplab-retrieval-service`) usan `eclipse-temurin:21-jre` (JRE, sin `jcmd` ni `jstack`).
- En `shoplab-chat-service` y `shoplab-retrieval-service`, `management.endpoints.web.exposure.include` es `health,prometheus` sin autenticación (LAB-61). Spring Boot permite ampliar esa lista por variable de entorno (`MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE=health,prometheus,threaddump`) sin reconstruir ni tocar Java.
- Ninguno de los dos servicios invoca `Schedulers.enableMetrics()`.
- En `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/gateway/GatewayChatAdapter.java:230`, el único uso restante de `Schedulers.boundedElastic()` fuera de `BlockingCalls` ocurre solo cuando el modelo devuelve `toolCalls` (`executeToolsAndContinue`). En turnos RAG sin invocación de herramientas, modo `r2dbc` no debe tocar `boundedElastic`, mientras modo `jdbc` despacha cada lectura/escritura de memoria y feedback sobre `BlockingCalls` (`Schedulers.boundedElastic()`).
- En `shoplab-retrieval-service`, desde LAB-139 (`WebClientEmbeddingAdapter`), ni búsqueda ni embeddings usan `BlockingCalls` en modo `r2dbc`; en modo `jdbc`, los 8 adaptadores JDBC (incluidos los 3 de búsqueda y la escritura de lotes) usan `BlockingCalls` (`Schedulers.boundedElastic()`).

### 1.2 Estado de métricas `r2dbc_pool_*` y dashboards

- **Confirmado en tests de `origin/main`**:
  - `shoplab-service-template/src/test/.../DatabaseHealthAndMetricsTest.java`, `shoplab-chat-service/src/test/.../PersistenceHealthAndMetricsTests.java` y `shoplab-eval-service/src/test/.../PersistenceHealthAndMetricsTests.java` comprueban en `/actuator/prometheus`:
    - `r2dbc_pool_acquired_connections{application="..."}`
    - `r2dbc_pool_idle_connections{application="..."}`
    - `r2dbc_pool_pending_connections{application="..."}`
  - `shoplab-catalog-service/src/test/.../R2dbcQueryTracingTests.java:185` comprueba además `r2dbc_pool_max_allocated`.
  - Los tests `FlywayBeforePool*` en los cuatro servicios comprueban el medidor Micrometer `r2dbc.pool.allocated`.
- **Pendiente de comprobación en vivo (`A comprobar`)**:
  - Lista completa de nombres exactos de series Prometheus y etiquetas (`name`, `pool`, `application`) emitidas por `chat-service:v0.7.0` y `retrieval-service:v0.7.0` en `/actuator/prometheus` para `r2dbc_pool_allocated_connections`, `r2dbc_pool_max_allocated_connections`, `r2dbc_pool_max_pending_connections` (en `r2dbc`) y `hikaricp_connections_active`, `hikaricp_connections_idle`, `hikaricp_connections_pending`, `hikaricp_connections_max` (en `jdbc`).
- **Dashboards actuales en `shoplab-helpdesk/infra/observability/dashboards/`** (6 archivos):
  - `http.json`, `jvm.json`, `pods.json`, `health.json`, `llm-cost.json`, `chat-slos.json`.
  - `jvm.json` ya contiene el panel 7 (`Pool R2DBC`, LAB-134) con `acquired`, `idle` y `pending` para un único `$application`. Por decisión del coordinador (`msg_cd4da0980818`), **no se modifica `jvm.json`**; se crea un 7.º dashboard dedicado `r2dbc-pool.json` (`ShopLab · R2DBC Pool`).

### 1.3 Estado de `shoplab-infra` y PostgreSQL compartido

- `shoplab-infra/scripts/prom-rules.sh` ya fusiona múltiples `PrometheusRule` del overlay `dev` con `yq` `4.53.6` (actualizado en LAB-97) y ejecuta `promtool check rules` y `promtool test rules` sobre `rules-tests/*.test.yaml`.
- `shoplab-infra/k8s/base/alerts/kustomization.yaml` incluye `prometheusrule.yaml` (`ServiceDown`) y `chat-slos-prometheusrule.yaml` (`chat-slos`).
- `shoplab-infra/k8s/base/postgres/statefulset.yaml` y `shoplab-helpdesk/infra/docker-compose.yml` usan `pgvector/pgvector:0.8.7-pg16` sin sobrescribir `max_connections` (valor por defecto de PostgreSQL 16: `100`, con `superuser_reserved_connections = 3`, **`A comprobar`** en vivo).
- En `shoplab-infra/apps/*/base/deployment.yaml`, los 4 servicios Java corren con `replicas: 1` (sin HPA en `k8s/overlays/dev/hpa.yaml`, que solo cubre `frontend` e `ingest` con `maxReplicas: 2`), pero un despliegue progresivo (`RollingUpdate` con `maxSurge: 1`) puede mantener temporalmente 2 réplicas por servicio.

### 1.4 Lecciones y activos reutilizables de LAB-97

- En LAB-97 (`docs/capacidad-chat.md`), el equipo de referencia (Ryzen 9 9900X, 31 GB RAM, RTX 5070 12 GB, Docker 24 CPU / 15,2 GB, nodo Floci 8,8 GiB / 2 CPU) llegó a `0,4 GB` de RAM libre con solo `6 VUs` contra Ollama local.
- Activos directamente reutilizables de `shoplab-helpdesk/load-tests/`:
  - `load-tests/k6/lib/sse.js` (`parseSseResponse` para detectar `sources`, `token`, `done`, `error` mid-stream);
  - `load-tests/k6/prompts.json` (corpus sintético público de políticas, productos y multi-turno);
  - `grafana/k6:1.1.0` como imagen fija;
  - convención de carpetas `load-tests/results/runs/` (ignorada en git) y `load-tests/results/reference/` (versionada).

---

## 2. Decisiones de diseño (D1–D9)

### D1. Medición de `boundedElastic` sin tocar los repositorios Java
- **Decisión**: medir `chat-service:v0.7.0` y `retrieval-service:v0.7.0` tal cual están publicados, habilitando `MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE=health,prometheus,threaddump` **únicamente** en `infra/docker-compose.benchmark.yml`. El recolector muestrea `/actuator/threaddump` cada `5 s` (configurable) durante cada corrida y cuenta los hilos cuyo `threadName` comienza por `boundedElastic-` (total, `RUNNABLE` y en espera). Como respaldo ligero (sin safepoint JVM), el script soporta conteo desde `/proc/1/task/*/comm` vía `docker exec` (en Linux, `"boundedElastic-"` tiene exactamente 15 bytes, justo el límite de `comm`).
- **Alternativa descartada**: añadir `Schedulers.enableMetrics()` en `shoplab-chat-service` y `shoplab-retrieval-service` y publicar releases `v0.8.0` (descartado por el coordinador para no ampliar alcance ni medir artefactos distintos a los ya liberados).

### D2. Aislamiento completo del entorno de benchmark (`shoplab-bench`)
- **Decisión**: crear `infra/docker-compose.benchmark.yml` con `name: shoplab-bench`, red propia `bench-net`, volumen anónimo/temporal para `bench-postgres` (nunca `pgdata`), puertos publicados exclusivamente en `127.0.0.1` con asignación aleatoria (`127.0.0.1::PORT`, resueltos en tiempo de ejecución con `docker compose -p shoplab-bench port ...`) y Prometheus dedicado (`prometheus.benchmark.yml`, `scrape_interval: 5s`).
- **Garantía**: puede ejecutarse sin tocar la base ni los contenedores del usuario ni detener el clúster `make up` (si la RAM libre del host es insuficiente porque el clúster del usuario está levantado, el pre-flight informa y hace `ask` al usuario en lugar de parar nada por su cuenta).

### D3. Diseño de dos niveles y stub OpenAI-compatible determinista
- **Decisión**:
  - **Nivel 1 (aislado, sin Ollama)**: el stub `load-tests/stub/openai_stub.py` (Python 3.12 `asyncio`, biblioteca estándar, ~30 MB RAM, probado con pruebas unitarias) sirve `POST /v1/chat/completions` (SSE `Transfer-Encoding: chunked` con `STUB_TTFT_MS` y `STUB_TOKEN_INTERVAL_MS`/`STUB_TOKEN_COUNT` configurables para mantener streams abiertos ~1,5–2 s y retener 50 y 200 conexiones SSE concurrentes reales) y `POST /v1/embeddings` (1 024 dimensiones):
    - para las consultas conocidas de `prompts.json` y `benchmark-hybrid.js`, devuelve los vectores reales `bge-m3` precalculados en `load-tests/benchmark/embeddings-fixture.json` (coherentes con el corpus `data/kb` sembrado en el Postgres efímero, garantizando similitud `>= 0.6`, uso real de HNSW/GIN y `event: sources` en `chat-service`);
    - para cualquier texto no presente en la tabla (el lote grande sintético del escenario E3), genera un vector normalizado determinista de 1 024 floats (SHA-256 → L2-normalizado) en `< 2 ms`, permitiendo estresar la escritura por lotes de `retrieval-service` y PostgreSQL sin GPU.
  - **Nivel 2 (comprobación acotada con Ollama real, `A comprobar`)**: pasada opcional a `<= 6 VUs` (reutilizando `multi-turn` de LAB-97) en `jdbc` vs `r2dbc`, únicamente previa confirmación `ask` al usuario.
- **Justificación**: resuelve simultáneamente el límite de RAM/VRAM de la RTX 5070 con Ollama (LAB-97) y el riesgo de `no_context` por similitud `< 0.6`, aislando puramente persistencia, hilos y pools.

### D4. Protección del equipo: escalado por fases, guardias y `ask` obligatorio
- **Decisión**:
  - El orquestador `run-benchmark.sh` exige confirmación explícita (`--confirm-heavy` / confirmación interactiva, y `ask` obligatorio en sesiones con agente) antes de cualquier escenario pesado (E1a, E1b, E2, E3 o Nivel 2).
  - E1b (`chat-200`) escala progresivamente `50 → 100 → 200` streams (manteniendo cada escalón el tiempo suficiente para estabilizar pool e hilos).
  - Un vigilante de memoria comprueba antes de arrancar y cada `5 s` la RAM libre del host y el consumo de memoria de Docker: si la RAM libre del host baja de `BENCH_MIN_FREE_RAM_GB` (por defecto `2.0 GB`) o Docker supera `BENCH_MAX_DOCKER_MEM_PCT` (por defecto `85 %`), envía `SIGINT` ordenado a k6, guarda los resultados parciales con `aborted: true` y `abortReason: "low_memory_guard"`, y detiene la corrida.
  - k6 incluye disyuntor `abortOnFail` si la tasa de error supera `25 %` sostenido tras `30 s`.

### D5. Semilla reproducible e igual entre `jdbc` y `r2dbc`
- **Decisión**: el corpus del benchmark (`data/kb` con embeddings `bge-m3` precalculados en un volcado SQL reproducible o cargado una vez sobre el Postgres efímero y restaurado mediante `CREATE DATABASE ... TEMPLATE` / reinicio de tablas `chat.conversation_turn` + borrado de documentos sintéticos de E3 + `VACUUM ANALYZE`) se restablece al estado idéntico antes de iniciar la pasada `r2dbc` tras terminar `jdbc`. Así ambos modos enfrentan exactamente las mismas filas, índices HNSW/GIN y estadísticas del planificador.

### D6. Escenario E3 (indexado de lote grande concurrente con búsquedas `hybrid`)
- **Decisión**: mientras k6 mantiene un flujo constante de búsquedas `hybrid` contra `GET /api/knowledge/search?searchMode=hybrid` (y `/products/search?searchMode=hybrid`), un segundo escenario paralelo dentro del mismo script k6 (`scenarios: { search, index }`) sube un lote grande de documentos Markdown sintéticos (`POST /api/documents` multipart, p. ej. `40` documentos sintéticos de `~40–60 KB` con secciones estructuradas → cientos/miles de chunks, tamaño exacto **`A comprobar`** para cubrir toda la ventana de 2–3 min), ejerciendo concurrentemente `ingest`, `WebClientEmbeddingAdapter` (lotes de 16), escritura batch de `retrieval-service` (JDBC vs R2DBC) y lecturas híbridas (`2×` conexiones por consulta).

### D7. Dashboard dedicado `ShopLab · R2DBC Pool` sin tocar `jvm.json`
- **Decisión**: crear `infra/observability/dashboards/r2dbc-pool.json` (`uid: "shoplab-r2dbc-pool"`, `title: "ShopLab · R2DBC Pool"`, 9 paneles) y sumarlo a `infra/observability/kustomization.yaml` (7 `ConfigMap`), siguiendo todas las reglas de `check-dashboards.sh` y el patrón de `chat-slos.json` (LAB-97). `jvm.json` (y su panel 7 de LAB-134) queda intacto.

### D8. Alertas `PrometheusRule/r2dbc-pool` en `shoplab-infra`
- **Decisión**: añadir `k8s/base/alerts/r2dbc-pool-prometheusrule.yaml` con 3 reglas complementarias (`R2dbcPoolHighUtilization`, `R2dbcPoolPendingRequests`, `R2dbcPoolExhausted`) en el grupo `r2dbc-pool` para `namespace="shoplab-dev"`, protegidas contra `max_allocated == 0` / series ausentes (cero falsos positivos mientras `dev` siga en `jdbc`). Se valida automáticamente con `scripts/prom-rules.sh` (que ya fusiona múltiples `PrometheusRule` desde LAB-97) y `rules-tests/r2dbc-pool.test.yaml`.

### D9. Calibración del pool y presupuesto `max_connections` sin releases Java innecesarias
- **Decisión**: la línea base se mide a igual tamaño de pool (`10` Hikari vs `10` R2DBC). Si E2/E3 o E1b muestran cola sostenida de pendientes en R2DBC (especialmente en `retrieval-service` por el factor `2×` de búsqueda híbrida), se realiza un barrido acotado de `SPRING_R2DBC_POOL_MAX_SIZE` (p. ej. `10`, `15`, `20`) verificando la suma total frente a `max_connections`. El valor óptimo por defecto se fija en `shoplab-service-template/src/main/resources/application.yml` (y `README.md`) y cualquier ajuste específico por servicio en `dev`/compose se aplica por variables de entorno `SPRING_R2DBC_POOL_*` en `shoplab-infra` y `shoplab-helpdesk/infra/docker-compose.yml` sin forzar releases Java en los servicios.

---

## 3. Lista de elementos marcados `A comprobar`

| ID | Elemento | Cuándo y cómo se comprueba |
| --- | --- | --- |
| **AC-1** | Nombres exactos y etiquetas de series `r2dbc_pool_*` (en `r2dbc`) y `hikaricp_connections_*` (en `jdbc`) en `/actuator/prometheus` de `chat-service:v0.7.0` y `retrieval-service:v0.7.0` | Primer arranque `smoke` del stack `shoplab-bench` (antes de cerrar PR 1 y PR 2). |
| **AC-2** | Disponibilidad y formato de `/actuator/threaddump` (y respaldo `/proc/1/task/*/comm`) en `chat-service:v0.7.0` y `retrieval-service:v0.7.0` con `MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE=health,prometheus,threaddump` | Primer arranque `smoke` del stack `shoplab-bench`. |
| **AC-3** | Valores reales de `SHOW max_connections;` y `SHOW superuser_reserved_connections;` en PostgreSQL (`pgvector/pgvector:0.8.7-pg16`) tanto en `compose` como en el StatefulSet de `dev` | Antes de cerrar el panel de presupuesto de `r2dbc-pool.json` y la tabla de `docs/rendimiento-jdbc-vs-r2dbc.md`. |
| **AC-4** | Tamaño exacto del lote sintético de E3 (número y tamaño de documentos Markdown) para sostener escritura concurrente durante toda la ventana de búsqueda `hybrid` sin desbordar `ingest` ni la RAM local | Prueba piloto acotada de E3 en `shoplab-bench` tras confirmación `ask`. |
| **AC-5** | Calibración de `BENCH_MIN_FREE_RAM_GB` (`2.0 GB`) y `STUB_TTFT_MS` / `STUB_TOKEN_INTERVAL_MS` para que 50 y 200 streams coincidan simultáneamente en vuelo sin exceder el timeout de 60 s ni agotar la RAM local | Prueba piloto escalada en `shoplab-bench`. |
| **AC-6** | Comprobación opcional de **Nivel 2** con Ollama real (`<= 6 VUs`, `multi-turn` de LAB-97) en `jdbc` vs `r2dbc` | Solo tras confirmación explícita `ask` del usuario; si se omite por restricción de máquina, dejarlo documentado en el informe. |
| **AC-7** | Si el tamaño óptimo del pool R2DBC difiere del defecto actual (`initial-size: 2`, `max-size: 10`, `max-acquire-time: 5s`) | Tras analizar los resultados de E1–E3 en `jdbc` vs `r2dbc` y el barrido de `max-size`. |
