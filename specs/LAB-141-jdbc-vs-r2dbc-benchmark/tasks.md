# Tasks: Comparativa de rendimiento JDBC frente a R2DBC bajo carga (LAB-141)

**Input**: Design documents from `shoplab-helpdesk/specs/LAB-141-jdbc-vs-r2dbc-benchmark/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/benchmark-pool-and-alerts.md](contracts/benchmark-pool-and-alerts.md), [quickstart.md](quickstart.md)

**Convención de rutas**: toda ruta empieza por el nombre del repositorio (`shoplab-helpdesk/...`, `shoplab-infra/...` o `shoplab-service-template/...`).

**Repositorios NO afectados**: `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-eval-service` y `shoplab-catalog-service` no se modifican (se miden los artefactos `v0.7.0` publicados; los hilos `boundedElastic-*` se muestrean con `/actuator/threaddump` habilitado exclusivamente en el compose aislado de benchmark).

**Sin `requests.http`**: LAB-141 no añade ni modifica endpoints HTTP de los servicios de aplicación.

**Orden de merge entre repositorios**:
0. **`shoplab-helpdesk`** *(este PR de spec)*: se revisa y fusiona primero (solo documentación de especificación).
1. **`shoplab-helpdesk` (PR 1 — Dashboard `ShopLab · R2DBC Pool` + entorno aislado y suite de benchmark)**: incluye la verificación `smoke` en vivo que cierra `AC-1`, `AC-2` y `AC-3` antes del merge; al fusionar en `main`, Argo CD (`shoplab-observability`) despliega el 7.º dashboard en `dev`.
2. **`shoplab-infra` (PR 2 — Alertas `PrometheusRule/r2dbc-pool` y pruebas `promtool`)**: se fusiona tras el PR 1 para que el dashboard `ShopLab · R2DBC Pool` citado en las anotaciones ya exista en Grafana y las series `r2dbc_pool_*` estén confirmadas.
3. **Ejecución de la comparativa en local (`shoplab-bench`, con `ask` obligatorio antes de cada carga pesada)**: produce los resultados `jdbc` vs `r2dbc` y determina si el tamaño del pool R2DBC cambia respecto a `initial-size: 2` / `max-size: 10`.
4. **`shoplab-service-template` (PR 3 — Tamaño del pool R2DBC y presupuesto `max_connections`)**: fija el tamaño calibrado en `application.yml` (si cambia) y documenta la decisión y cotas en `README.md`.
5. **`shoplab-infra` (PR 4 — Condicional, solo si el pool calibrado cambia respecto a `2 / 10`)**: fija `SPRING_R2DBC_POOL_*` en `apps/<servicio>/base/kustomization.yaml` (manteniendo `SHOPLAB_PERSISTENCE_MODE=jdbc` hasta LAB-142).
6. **`shoplab-helpdesk` (PR 5 — Cierre de evidencia e informe final)**: publica `docs/rendimiento-jdbc-vs-r2dbc.md`, los artefactos curados en `load-tests/results/reference/benchmark-jdbc-r2dbc/`, actualiza `docs/observabilidad.md`, `docs/capacidad-chat.md`, `README.md` y (si cambia el pool) `infra/docker-compose.yml`, y confirma `make up` funcionando sin pasadas extra.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: trazabilidad con las historias de usuario de `spec.md` (`[US1]` a `[US4]`).

---

## Repositorio 1 (PR 1): `shoplab-helpdesk` — Entorno aislado de benchmark, suite k6 y dashboard `ShopLab · R2DBC Pool`

### Phase 1: Entorno aislado `shoplab-bench` y stub OpenAI-compatible (US1) 🎯 MVP

**Goal**: disponer de un stack Docker Compose totalmente aislado (PostgreSQL propio efímero en puerto aleatorio, Prometheus efímero `5s`, stub OpenAI-compatible sin Ollama) que nunca toque la base ni el clúster del usuario.

**Independent Test**: `python3 -m unittest discover -s shoplab-helpdesk/load-tests/stub -p 'test_*.py'` y `docker compose -f shoplab-helpdesk/infra/docker-compose.benchmark.yml config -q` en verde.

- [ ] T001 [P] [US1] Crear primero las pruebas unitarias `shoplab-helpdesk/load-tests/stub/test_openai_stub.py` (Principio IV: test-first) cubriendo `GET /health`, `POST /v1/embeddings` (resolución exacta desde `embeddings-fixture.json` y respaldo determinista L2-normalizado de 1 024 dimensiones para textos nuevos) y `POST /v1/chat/completions` (streaming SSE `chunked` con `TTFT`, cadencia configurable, `finish_reason: "stop"` y `[DONE]`), y luego implementar `shoplab-helpdesk/load-tests/stub/openai_stub.py` en Python 3.12 (`asyncio`, biblioteca estándar, `contracts/benchmark-pool-and-alerts.md` §1).
- [ ] T002 [P] [US1] Crear `shoplab-helpdesk/load-tests/benchmark/embeddings-fixture.json` (vectores reales `bge-m3` de 1 024 dimensiones precalculados para las consultas RAG de `prompts.json` y `benchmark-hybrid.js`, más el volcado/semilla reproducible del corpus `data/kb` en `shoplab-helpdesk/load-tests/benchmark/corpus/`) y un generador determinista de lote grande sintético Markdown en `shoplab-helpdesk/load-tests/benchmark/corpus/generate_batch.py` (sin PII) para E3 (`contracts/benchmark-pool-and-alerts.md` §1 y `research.md` D3/D6).
- [ ] T003 [P] [US1] Crear `shoplab-helpdesk/infra/observability/prometheus/prometheus.benchmark.yml` (`scrape_interval: 5s`, objetivos internos `bench-gateway:8080`, `bench-chat:8080`, `bench-retrieval:8080`) y `shoplab-helpdesk/infra/docker-compose.benchmark.yml` (`name: shoplab-bench`, red `bench-net`, `bench-postgres` efímero con volumen anónimo y puertos aleatorios `127.0.0.1::PORT`, `bench-stub`, `bench-ingest:v0.26.0`, `bench-retrieval:v0.7.0`, `bench-chat:v0.7.0`, `bench-gateway:v0.2.0`, `bench-prometheus:v3.16.0`, variables `BENCH_PERSISTENCE_MODE`, `BENCH_R2DBC_POOL_*`, `BENCH_HIKARI_MAX_POOL_SIZE` y `MANAGEMENT_ENDPOINTS_WEB_EXPOSURE_INCLUDE=health,prometheus,threaddump` exclusivamente aquí, `contracts/benchmark-pool-and-alerts.md` §2).

### Phase 2: Scripts k6, orquestador con guardias de RAM/errores y agregador comparativo (US1, US4)

**Goal**: implementar los scripts k6 de E0–E3 reutilizando `lib/sse.js` y `prompts.json` de LAB-97, el orquestador con aislamiento, pre-flight, confirmación obligatoria para carga pesada y muestreo de `boundedElastic-*`, y el agregador de informes con puerta del `10 %`.

**Independent Test**: pruebas unitarias del agregador (`test_benchmark_report.py`), `bash -n shoplab-helpdesk/load-tests/scripts/*.sh`, y pasada ligera `make benchmark-r2dbc BENCH_SCENARIO=bench-smoke` en `r2dbc` y `jdbc` cerrando `AC-1`, `AC-2` y `AC-3`.

- [ ] T004 [P] [US1] Crear `shoplab-helpdesk/load-tests/k6/benchmark-chat.js` (perfiles `bench-smoke`, `chat-50` y `chat-200` con escalado por fases `50 → 100 → 200`, multi-turno con `conversationId` pre-generado, validación SSE con `shoplab-helpdesk/load-tests/k6/lib/sse.js`, métricas `chat_ttft_ms`, `chat_turn_duration_ms`, `bench_error_rate` y disyuntor `abortOnFail`), `shoplab-helpdesk/load-tests/k6/benchmark-hybrid.js` (perfil `hybrid-burst` sobre `GET /api/knowledge/search?searchMode=hybrid` y `GET /api/knowledge/products/search?searchMode=hybrid`) y `shoplab-helpdesk/load-tests/k6/benchmark-index-search.js` (perfil `index-while-search` con dos escenarios k6 paralelos: subida de lote grande `POST /api/documents` + búsquedas `hybrid` sostenidas, `data-model.md` §1).
- [ ] T005 [P] [US1] [US4] Crear primero `shoplab-helpdesk/load-tests/scripts/test_benchmark_report.py` (Principio IV: test-first: agregación de `summary.json`, cálculo de deltas `%`, extracción de `boundedElastic-*` desde JSON `/actuator/threaddump` y desde `/proc/1/task/*/comm`, detección de `aborted` y evaluación de la puerta de regresión `> 10 %`) y luego implementar `shoplab-helpdesk/load-tests/scripts/benchmark_report.py` (`data-model.md` §5).
- [ ] T006 [US1] Crear `shoplab-helpdesk/load-tests/scripts/run-benchmark.sh`: exigir `CONFIRM_HEAVY=1` en cualquier escenario distinto de `bench-smoke`, comprobar RAM libre del host antes de arrancar, levantar `shoplab-helpdesk/infra/docker-compose.benchmark.yml` con nombre de proyecto `shoplab-bench`, resolver puertos aleatorios con `docker compose port`, sembrar/restaurar el corpus idéntico en `bench-postgres`, ejecutar pre-flight (`UP`, modo `jdbc`/`r2dbc` real, calentamiento SSE con `sources`+`token`+`done`), lanzar k6 (`grafana/k6:1.1.0`) junto al vigilante de RAM (`BENCH_MIN_FREE_RAM_GB=2.0`, `BENCH_MAX_DOCKER_MEM_PCT=85`) y el muestreador de `/actuator/threaddump` (respaldo `/proc/1/task/*/comm`), recopilar series temporales de `bench-prometheus`, generar `summary.json`/`metrics-timeseries.json`/`report.md` en `shoplab-helpdesk/load-tests/results/runs/<run-id>/`, y limpiar `shoplab-bench` en `trap EXIT INT TERM` (`contracts/benchmark-pool-and-alerts.md` §3).
- [ ] T007 [US1] Añadir el target `benchmark-r2dbc` en `shoplab-helpdesk/Makefile`, añadir `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_CHAT_PERSISTENCE_MODE:-r2dbc}` en `services.chat-service.environment` de `shoplab-helpdesk/infra/docker-compose.yml` (paridad con `retrieval-service` sin cambiar el defecto `r2dbc`), y documentar el uso, aislamiento y `ask` obligatorio en `shoplab-helpdesk/load-tests/README.md`.

### Phase 3: Dashboard dedicado `ShopLab · R2DBC Pool`, CI estático y cierre de `AC-1..AC-3` (US2)

**Goal**: añadir el 7.º dashboard de Grafana sin tocar `jvm.json` ni los otros 5 existentes, verificar en vivo con `bench-smoke` las series `r2dbc_pool_*` / `hikaricp_connections_*` / `/actuator/threaddump` / `SHOW max_connections`, ampliar las comprobaciones estáticas de CI y abrir PR 1.

**Independent Test**: `bash shoplab-helpdesk/infra/observability/check-dashboards.sh` (7 dashboards), `kubectl kustomize shoplab-helpdesk/infra/observability` (7 `ConfigMap`) y `quickstart.md` §1 y §3 en verde.

- [ ] T008 [US1] [US2] Ejecutar `quickstart.md` §3 (`make benchmark-r2dbc BENCH_SCENARIO=bench-smoke` en `r2dbc` y en `jdbc`, sin carga pesada ni tocar el entorno del usuario) para cerrar en vivo los puntos `A comprobar` **AC-1** (nombres exactos y etiquetas de `r2dbc_pool_*` y `hikaricp_connections_*` en `chat-service:v0.7.0` y `retrieval-service:v0.7.0`), **AC-2** (formato de `/actuator/threaddump` y respaldo `/proc/1/task/*/comm`) y **AC-3** (`SHOW max_connections` y `SHOW superuser_reserved_connections`), ajustando si hace falta las consultas de `benchmark_report.py`.
- [ ] T009 [P] [US2] Crear `shoplab-helpdesk/infra/observability/dashboards/r2dbc-pool.json` (`uid: "shoplab-r2dbc-pool"`, `title: "ShopLab · R2DBC Pool"`, `schemaVersion: 41`, `editable: false`, `tags: ["shoplab"]`, variables `${datasource}` y `$application` con `includeAll: true`, 9 paneles según `data-model.md` §3 usando las series exactas confirmadas en T008 y el valor de `max_connections` confirmado en T008) y registrar `shoplab-dashboard-r2dbc-pool` en `shoplab-helpdesk/infra/observability/kustomization.yaml` (7 `ConfigMap` totales), confirmando que `shoplab-helpdesk/infra/observability/dashboards/{http,jvm,pods,health,llm-cost,chat-slos}.json` no cambian.
- [ ] T010 [P] [US1] [US2] Ampliar el job `observability` de `shoplab-helpdesk/.github/workflows/ci.yml` para validar de forma estática `docker compose -f infra/docker-compose.benchmark.yml config -q`, `embeddings-fixture.json`, sintaxis Bash/Python y las pruebas unitarias del stub y del agregador (`test_openai_stub.py`, `test_benchmark_report.py`), manteniendo k6 fuera de CI (FR-013).
- [ ] T011 [US1] [US2] Ejecutar toda la validación estática de `quickstart.md` §1 y el `bench-smoke` de `quickstart.md` §3; abrir PR 1 `feat(benchmark): [LAB-141] add isolated JDBC vs R2DBC benchmark suite and R2DBC pool dashboard` en `shoplab-helpdesk` y fusionarlo en `main`.

**Checkpoint (Merge 1)**: `ShopLab · R2DBC Pool` sincronizable por Argo CD (`shoplab-observability`), series `r2dbc_pool_*` confirmadas en vivo y suite aislada `shoplab-bench` lista en `shoplab-helpdesk/main`.

---

## Repositorio 2 (PR 2): `shoplab-infra` — Alertas `PrometheusRule/r2dbc-pool` y pruebas `promtool` (US2)

**Goal**: desplegar las 3 reglas de alerta de saturación y agotamiento del pool R2DBC (`R2dbcPoolHighUtilization`, `R2dbcPoolPendingRequests`, `R2dbcPoolExhausted`) en `shoplab-infra`, probarlas deterministamente con `promtool test rules` y documentarlas sin tocar `ServiceDown`, `chat-slos` ni los pins `SHOPLAB_PERSISTENCE_MODE=jdbc`.

**Independent Test**: `make check` y `make prom-rules` en `shoplab-infra` en verde sobre los 3 conjuntos (`service-down`, `chat-slos`, `r2dbc-pool`).

- [ ] T012 [US2] Crear worktree y rama `feature/LAB-141-r2dbc-pool-alerts` desde `origin/main` en `C:\Users\Leandro\orca\workspaces\shoplab-infra\LAB-141-r2dbc-pool-alerts` y escribir primero las pruebas unitarias `shoplab-infra/rules-tests/r2dbc-pool.test.yaml` (Principio IV: test-first) cubriendo disparo, recuperación, picos breves `< for`, reposo y ausencia de falsos positivos en modo `jdbc` / `max_allocated == 0` (`contracts/benchmark-pool-and-alerts.md` §5.2); ejecutar `make prom-rules` confirmando que fallan antes de crear el manifiesto.
- [ ] T013 [US2] Crear `shoplab-infra/k8s/base/alerts/r2dbc-pool-prometheusrule.yaml` (`PrometheusRule/r2dbc-pool`, grupo `r2dbc-pool`, usando las series exactas `r2dbc_pool_*` confirmadas en T008) y registrarlo en `shoplab-infra/k8s/base/alerts/kustomization.yaml`, manteniendo intactos `shoplab-infra/k8s/base/alerts/prometheusrule.yaml` y `shoplab-infra/k8s/base/alerts/chat-slos-prometheusrule.yaml`.
- [ ] T014 [P] [US2] Actualizar `shoplab-infra/docs/observability.md` indicando 7 `ConfigMap` de dashboards en `monitoring` y documentando `PrometheusRule/r2dbc-pool` y su prueba en `rules-tests/r2dbc-pool.test.yaml`.
- [ ] T015 [US2] Ejecutar `make check` y `make prom-rules` en `shoplab-infra` (`quickstart.md` §2); abrir PR 2 `feat(observability): [LAB-141] add R2DBC pool exhaustion PrometheusRule alerts and promtool tests` en `shoplab-infra` y fusionarlo en `main` tras T011.

**Checkpoint (Merge 2)**: alertas de pool agotado desplegadas vía Argo CD en `shoplab-dev` y verificadas por CI con `promtool`.

---

## Fase de medición local (entre Merge 2 y PR 3 — **`ask` obligatorio antes de cada carga pesada**)

**Goal**: medir en el mismo hardware y corpus las pasadas `jdbc` y `r2dbc` de E1a, E1b, E2 y E3 en el stack aislado `shoplab-bench`, calibrar el tamaño del pool R2DBC si los datos muestran contención/pendientes, y opcionalmente ejecutar Nivel 2 (`<= 6 VUs` contra Ollama real) solo si el usuario lo aprueba mediante `ask`.

**Independent Test**: `shoplab-helpdesk/load-tests/results/reference/benchmark-jdbc-r2dbc/comparison.json` generado con pares completos `jdbc`/`r2dbc` para E1a, E1b, E2 y E3, evaluación automática de la puerta del `10 %` y cero impacto en el entorno del usuario.

- [ ] T016 [US1] **Pedir autorización explícita (`ask`) al usuario** indicando los escenarios pesados a ejecutar (`chat-50`, `chat-200`, `hybrid-burst`, `index-while-search`), el aislamiento en `shoplab-bench` (sin Ollama ni tocar su base/clúster) y la RAM libre disponible; una vez aprobado, ajustar tamaño de lote E3 (`AC-4`) y tiempos del stub (`AC-5`) en una prueba piloto breve, y ejecutar la matriz completa en `shoplab-helpdesk` (`quickstart.md` §4) primero en `BENCH_MODE=jdbc` y luego en `BENCH_MODE=r2dbc` sobre el mismo corpus restaurado (pool `10 vs 10`).
- [ ] T017 [US1] [US3] Si en E1b, E2 o E3 aparecen pendientes sostenidos (`r2dbc_pool_pending_connections > 0`) o contención en `retrieval-service` (factor `2×` de `hybrid`), **pedir confirmación (`ask`)** para un barrido acotado de `BENCH_R2DBC_POOL_MAX_SIZE` (p. ej. `15`, `20`) respetando el presupuesto `max_connections` y cerrar **AC-7** (tamaño óptimo por defecto y por servicio).
- [ ] T018 [US1] *(Opcional, **AC-6**)* **Preguntar (`ask`) al usuario** si desea ejecutar la comprobación acotada de **Nivel 2** contra Ollama real (`<= 6 VUs`, reutilizando `multi-turn` de LAB-97 en `jdbc` vs `r2dbc`, sin parar su clúster salvo autorización explícita); si la aprueba, ejecutarla y archivar sus resultados; si decide omitirla por restricción del equipo, dejar constancia explícita en el informe.

---

## Repositorio 3 (PR 3): `shoplab-service-template` — Pool R2DBC calibrado y documentado (US3)

**Goal**: fijar en la plantilla de servicios el tamaño del pool R2DBC respaldado por la comparativa y documentar la regla de presupuesto frente a `max_connections` del PostgreSQL compartido.

**Independent Test**: `./mvnw -B -ntp verify` en `shoplab-service-template` en verde (si cambia `application.yml`).

- [ ] T019 [US3] Crear worktree y rama `chore/LAB-141-r2dbc-pool-sizing` desde `origin/main` en `C:\Users\Leandro\orca\workspaces\shoplab-service-template\LAB-141-r2dbc-pool-sizing`: si T017 recomienda cambiar `initial-size`, `max-size` o `max-acquire-time`, actualizar `shoplab-service-template/src/main/resources/application.yml` y verificar `./mvnw -B -ntp verify`; en todos los casos, documentar en `shoplab-service-template/README.md` el tamaño fijado/confirmado por LAB-141, el factor `2×` de búsquedas híbridas y la fórmula de presupuesto frente a `max_connections` del PostgreSQL compartido; abrir PR 3 `chore(template): [LAB-141] tune R2DBC pool defaults and document max_connections budget` en `shoplab-service-template` y fusionarlo en `main`.

---

## Repositorio 2 (PR 4 — Condicional): `shoplab-infra` — Ajuste `SPRING_R2DBC_POOL_*` en `dev` (US3)

- [ ] T020 [US3] *(Solo si T017 cambia el pool respecto a `initial-size: 2` / `max-size: 10` para algún servicio)* En `shoplab-infra/apps/<servicio>/base/kustomization.yaml` (`chat-service`, `retrieval-service`, `eval-service`, `catalog-service` según corresponda), añadir las variables `SPRING_R2DBC_POOL_*` sin alterar `SHOPLAB_PERSISTENCE_MODE=jdbc` (LAB-142); pasar `make check` y abrir PR 4 `chore(persistence): [LAB-141] configure tuned R2DBC pool sizes in dev` en `shoplab-infra`.

---

## Repositorio 1 (PR 5): `shoplab-helpdesk` — Informe final, artefactos curados y verificación en `dev` (US2, US3, US4)

**Goal**: publicar el informe comparativo definitivo con tablas, presupuesto `max_connections` y conclusión de la puerta del `10 %`, actualizar la documentación cruzada y verificar `make up` funcionando sin pasadas extra.

**Independent Test**: `quickstart.md` §1 y §6 en verde (`make up OPTIONAL_COMPONENTS=grafana`), todos los `A comprobar` resueltos en `docs/rendimiento-jdbc-vs-r2dbc.md` y cero residuos en `load-tests/results/runs/` en git.

- [ ] T021 [P] [US4] Archivar los artefactos curados (`summary.json`, `k6-raw-summary.json`, `report.md`, `comparison.json`, sin `conversation-ids.txt`) en `shoplab-helpdesk/load-tests/results/reference/benchmark-jdbc-r2dbc/` y redactar `shoplab-helpdesk/docs/rendimiento-jdbc-vs-r2dbc.md` con las 6 secciones obligatorias de `contracts/benchmark-pool-and-alerts.md` §6 (hardware, metodología de dos niveles, tablas `jdbc` vs `r2dbc` con delta `%`, Nivel 2, presupuesto `max_connections` verificado en `dev` y compose, y veredicto explícito frente a la puerta del `10 %` indicando si se habilita LAB-142 o si se debe abrir historia de seguimiento en Jira).
- [ ] T022 [P] [US2] [US3] [US4] Actualizar `shoplab-helpdesk/docs/observabilidad.md` (tabla de 7 dashboards con `ShopLab · R2DBC Pool` y sección de alertas `PrometheusRule/r2dbc-pool`), `shoplab-helpdesk/docs/capacidad-chat.md` (enlazar `docs/rendimiento-jdbc-vs-r2dbc.md` en §5), `shoplab-helpdesk/README.md` (enlazar `make benchmark-r2dbc` y `docs/rendimiento-jdbc-vs-r2dbc.md`), y —solo si T017 cambió el pool— añadir `SPRING_R2DBC_POOL_*` en `shoplab-helpdesk/infra/docker-compose.yml`.
- [ ] T023 [US2] [US3] [US4] Verificar en vivo `quickstart.md` §6 con `make up OPTIONAL_COMPONENTS=grafana` (sin pasadas extra): confirmar `SHOW max_connections` y `SHOW superuser_reserved_connections` en el `StatefulSet` `postgres` de `dev` (`AC-3`), comprobar que `ShopLab · R2DBC Pool` carga en Grafana y que las 3 reglas de `r2dbc-pool` aparecen activas e inactivas (0 disparos) en Prometheus (`/api/v1/rules`) y Grafana Alerting; comprobar `git status` sin `load-tests/results/runs/*`, marcar las tareas completadas en `shoplab-helpdesk/specs/LAB-141-jdbc-vs-r2dbc-benchmark/tasks.md` y abrir PR 5 `docs(benchmark): [LAB-141] record JDBC vs R2DBC benchmark report and pool sizing` en `shoplab-helpdesk`.

---

## Dependencies & Execution Order

- **PR 1 (`shoplab-helpdesk`)**: `T001`, `T002`, `T003`, `T004`, `T005` en paralelo → `T006` → `T007` → `T008` (cierra `AC-1..AC-3`) → `T009` + `T010` en paralelo → `T011` (Merge 1).
- **PR 2 (`shoplab-infra`)**: `T011 (Merge 1) → T012 → T013` (`T014` en paralelo con `T013`) → `T015` (Merge 2).
- **Medición local (con `ask`)**: `T011 → T016 → T017` (`T018` opcional tras `T016`).
- **PR 3 (`shoplab-service-template`)**: `T017 → T019` (Merge 3).
- **PR 4 (`shoplab-infra`, condicional)**: `T015 + T017 → T020` (Merge 4).
- **PR 5 (`shoplab-helpdesk`)**: `T015 + T017 + T019 (+ T020 si aplica) → T021 + T022` en paralelo → `T023` (Merge 5).

## Implementation Strategy

- **MVP técnico (PR 1 + PR 2)**: entrega el stack aislado `shoplab-bench` con stub OpenAI-compatible y guardias de seguridad, la suite k6 de los cuatro escenarios, el 7.º dashboard `ShopLab · R2DBC Pool` y las alertas `PrometheusRule/r2dbc-pool` probadas con `promtool`.
- **Evidencia empírica y calibración (T016–T023)**: ejecuta la comparativa `jdbc` frente a `r2dbc` con autorización explícita (`ask`), calibra y fija el pool R2DBC en la plantilla y en `dev`, documenta el presupuesto frente a `max_connections` y cierra el informe con veredicto sobre la puerta del `10 %` antes de LAB-142.
