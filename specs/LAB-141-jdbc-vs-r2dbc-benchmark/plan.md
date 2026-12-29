# Implementation Plan: Comparativa de rendimiento JDBC frente a R2DBC bajo carga

**Branch**: `feature/LAB-141-jdbc-vs-r2dbc-benchmark` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-141-jdbc-vs-r2dbc-benchmark/spec.md`

## Summary

LAB-136, LAB-137, LAB-138, LAB-139 y LAB-140 dejaron los cuatro servicios Java migrados a R2DBC con vuelta atrás por `shoplab.persistence.mode=jdbc|r2dbc` (ADR-0041), y LAB-97 aportó la suite k6 y el patrón de dashboards/alertas. Falta la evidencia empírica exigida por ADR-0041 y LAB-141 antes de activar R2DBC en `dev` y retirar JDBC (LAB-142):

1. Medir en igualdad de hardware, corpus y carga los artefactos `v0.7.0` de `chat-service` y `retrieval-service` en modo `jdbc` (línea base) y en modo `r2dbc` en los cuatro escenarios (50 y 200 streams SSE con memoria/RAG, ráfaga `hybrid`, e indexado de lote grande concurrente con búsquedas `hybrid`), **sin modificar los repos Java** y **sin saturar la máquina local ni tocar la base o el clúster del usuario**.
2. Añadir un dashboard dedicado `ShopLab · R2DBC Pool` (`r2dbc-pool.json`, 7.º `ConfigMap`, sin tocar `jvm.json`) y las alertas `PrometheusRule/r2dbc-pool` en `shoplab-infra` con pruebas `promtool`.
3. Ajustar (o confirmar) el tamaño del pool R2DBC en `shoplab-service-template` (y vía `SPRING_R2DBC_POOL_*` en `shoplab-infra`/compose si cambia), documentando el presupuesto de conexiones frente a `max_connections` del PostgreSQL compartido.
4. Publicar el informe comparativo en `shoplab-helpdesk/docs/rendimiento-jdbc-vs-r2dbc.md` con artefactos curados y veredicto frente a la puerta de regresión del `10 %`.

Siguiendo las decisiones confirmadas por el coordinador (`msg_cd4da0980818`), el trabajo se distribuye en **tres repositorios** (`shoplab-helpdesk`, `shoplab-infra` y `shoplab-service-template`) y **cero cambios** en `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-eval-service` ni `shoplab-catalog-service`:

- **`shoplab-helpdesk`**: dashboard `infra/observability/dashboards/r2dbc-pool.json` + `infra/observability/kustomization.yaml` (7 `ConfigMap`), entorno aislado `infra/docker-compose.benchmark.yml`, stub OpenAI-compatible en `load-tests/stub/`, scripts k6 y orquestador con guardias de RAM/errores y `ask` obligatorio en `load-tests/`, comprobación estática en CI, informe `docs/rendimiento-jdbc-vs-r2dbc.md`, artefactos curados en `load-tests/results/reference/benchmark-jdbc-r2dbc/` y actualización de docs/compose.
- **`shoplab-infra`**: `PrometheusRule/r2dbc-pool` (`k8s/base/alerts/r2dbc-pool-prometheusrule.yaml` + `kustomization.yaml`), pruebas `promtool` (`rules-tests/r2dbc-pool.test.yaml`), `docs/observability.md` y, tras las mediciones, ajuste opcional de `SPRING_R2DBC_POOL_*` en `apps/<servicio>/base/kustomization.yaml` si el pool calibrado difiere del valor actual (`2` / `10`).
- **`shoplab-service-template`**: fijar el tamaño calibrado del pool R2DBC en `src/main/resources/application.yml` (si cambia respecto a `initial-size: 2`, `max-size: 10`, `max-acquire-time: 5s`) y documentar la decisión y el límite frente a `max_connections` en `README.md`.

## Technical Context

**Language/Version**: JavaScript ES6 para k6 (`grafana/k6:1.1.0`), Python 3.12 (stub OpenAI-compatible asíncrono con biblioteca estándar, recolector de métricas y generador de informes), Bash (orquestador de benchmark y siembra efímera), JSON (dashboard Grafana `schemaVersion: 41`, fixtures de embeddings `bge-m3`, resultados `summary.json`), YAML (Docker Compose aislado, Kustomize, `PrometheusRule`, `promtool` tests, `application.yml` de la plantilla), Markdown (informe y documentación).

**Primary Dependencies**: `grafana/k6:1.1.0` (versión fija), imágenes publicadas `ghcr.io/leandroamariles/chat-service:v0.7.0`, `ghcr.io/leandroamariles/retrieval-service:v0.7.0`, `ghcr.io/leandroamariles/gateway:v0.2.0`, `ghcr.io/leandroamariles/ingest:v0.26.0`, `pgvector/pgvector:0.8.7-pg16`, `prom/prometheus:v3.16.0`, `python:3.12-slim` (versión fijada por tag/digest para el stub en Compose), `kube-prometheus-stack` (en `dev`), `promtool` `3.15.0` y `yq` `4.53.6` (fijados en `shoplab-infra/versions.env`), `kubectl` / `kustomize`.

**Storage**: PostgreSQL efímero propio del proyecto `shoplab-bench` (volumen anónimo/temporal destruido al cerrar, **nunca** `pgdata` del usuario); resultados locales por corrida en `load-tests/results/runs/` (ignorado en git) y copias curadas de referencia en `load-tests/results/reference/benchmark-jdbc-r2dbc/`. Sin cambios de esquema ni migraciones Flyway.

**Testing**:
- `shoplab-helpdesk` (CI y local): `bash infra/observability/check-dashboards.sh` (7 dashboards), `kubectl kustomize infra/observability` (7 `ConfigMap`), `docker compose -f infra/docker-compose.benchmark.yml config -q`, `bash -n load-tests/scripts/*.sh`, pruebas unitarias Python del stub OpenAI-compatible y del agregador (`unittest` / `pytest`, deterministas sin Docker ni Ollama), sin ejecutar k6 en CI.
- `shoplab-infra`: `make check` y `make prom-rules` (`kustomize`, `kubeconform`, `policies`, `promtool check rules`, `promtool test rules` sobre `service-down.test.yaml`, `chat-slos.test.yaml` y `r2dbc-pool.test.yaml`).
- `shoplab-service-template`: `./mvnw -B -ntp verify` (si se actualiza `application.yml`).
- Entorno en vivo: `make up` funcionando sin pasadas extra (y `make up OPTIONAL_COMPONENTS=grafana` para verificar el 7.º dashboard y las alertas en Grafana Alerting).

**Target Platform**:
- Ejecución del benchmark Nivel 1: Docker Compose aislado (`infra/docker-compose.benchmark.yml`, proyecto `shoplab-bench`, sin Ollama, sin tocar `make up` ni `pgdata`).
- Ejecución del benchmark Nivel 2 (opcional, `<= 6 VUs`, `A comprobar`): solo previa confirmación `ask` al usuario, reutilizando la infraestructura con Ollama local sin saturar el equipo.
- Validación de observabilidad y alertas: clúster local `dev` (`make up OPTIONAL_COMPONENTS=grafana`).

**Project Type**: pruebas de rendimiento/benchmark, observabilidad (Grafana + PrometheusRule), calibración de plantilla y documentación técnica.

**Performance Goals**:
- Confirmar con datos que `r2dbc` mejora (o no empeora `> 10 %`) frente a `jdbc` en latencia p50/p95/p99 y TTFT en los cuatro escenarios (E1a, E1b, E2, E3), reduciendo hilos de `boundedElastic` y gestionando de forma predecible las conexiones del pool.
- Mantener la suma de conexiones máximas del ecosistema + margen operativo estrictamente por debajo del `max_connections` verificado del PostgreSQL compartido.

**Constraints**:
- Sin cambios en código Java de `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-eval-service` ni `shoplab-catalog-service`.
- Sin cambios en los 6 dashboards existentes (`http.json`, `jvm.json`, `pods.json`, `health.json`, `llm-cost.json`, `chat-slos.json`) ni en `ServiceDown` / `chat-slos`.
- Aislamiento estricto del benchmark: nunca usar la base ni los contenedores del usuario ni parar su clúster sin `ask`.
- Protección de hardware: nunca ejecutar 50/200 streams contra Ollama; escalado por fases, corte automático por RAM libre y tasa de error, y **`ask` obligatorio** antes de lanzar cualquier bloque de carga pesada.
- No ejecutar k6 en CI; no activar `r2dbc` en `dev` ni retirar JDBC (eso es LAB-142).

**Scale/Scope**: hasta 200 streams SSE simultáneos contra el stub OpenAI-compatible en local (Ryzen 9 9900X / 31 GB RAM / Docker 15,2 GB), ráfaga `hybrid` y lote grande de indexado concurrente; comprobación opcional con Ollama real acotada a `<= 6 VUs` (`A comprobar`).

## Constitution Check

*Evaluación pre-diseño y post-diseño contra `.specify/memory/constitution.md` (v1.2.0):*

| Principio | Estado | Notas |
|---|---|---|
| I. Modular Monolith First, Extract Later | N/A | No crea ni extrae microservicios ni añade Kafka; opera sobre la topología extraída vigente (ADR-0031/0035). |
| II. Hexagonal Architecture and Domain Purity | N/A | No modifica código Java de dominio ni adaptadores en los servicios de aplicación. |
| III. English Identifiers, Typed Errors | PASS | Identificadores de código, alertas (`R2dbcPool*`), claves JSON, scripts, servicios Compose y archivos en inglés; documentación, specs y títulos legibles de paneles en español. |
| IV. Test-First with Coverage Gate | PASS | Pruebas unitarias deterministas para el stub OpenAI-compatible, el agregador de informes y `rules-tests/r2dbc-pool.test.yaml` (`promtool test rules`) escritas antes o junto con la implementación; si cambia `shoplab-service-template`, `./mvnw -B -ntp verify` mantiene cobertura `>= 80 %`. Sin llamadas a LLM en CI. |
| V. Evaluation-Driven RAG | N/A | No modifica prompts, chunking, embeddings ni recuperación (la paridad RAG de LAB-28 ya se cerró en LAB-139). |
| VI. Observability and Safe AI Handling | PASS | Reutiliza métricas estándar (`r2dbc_pool_*`, `hikaricp_connections_*`, `jvm_threads_live_threads`, CPU/memoria) sin etiquetas de alta cardinalidad; `/actuator/threaddump` queda acotado exclusivamente al compose aislado de benchmark; corpus sintético/público sin PII ni secretos en git. |
| VII. Simplicity and Documented Decisions | PASS | Stub Python con biblioteca estándar (cero dependencias externas), sin modificar servicios Java, reutilizando `grafana/k6:1.1.0`, `sse.js`, `prom-rules.sh` y el patrón de dashboards/alertas de LAB-97 y ADR-0009/ADR-0041. |

*Post-design re-check*: sin violaciones ni desviaciones; no requiere un ADR nuevo porque aplica directamente ADR-0009 (dashboards/alertas), ADR-0038 (búsqueda híbrida) y ADR-0041 (comparativa de rendimiento antes de retirar JDBC).

## Project Structure

### Documentation (this feature)

```text
specs/LAB-141-jdbc-vs-r2dbc-benchmark/
├── spec.md                                 # Especificación funcional y decisiones del coordinador
├── checklists/
│   └── requirements.md                     # Checklist de calidad de la spec
├── plan.md                                 # Este plan de implementación
├── research.md                             # Hallazgos en repos, decisiones D1–D9 y lista A comprobar
├── data-model.md                           # Catálogo de escenarios, métricas, paneles, presupuesto y JSON
├── contracts/
│   └── benchmark-pool-and-alerts.md        # Contratos exactos del stub, compose aislado, k6, dashboard y alertas
├── quickstart.md                           # Guía de validación estática, benchmark aislado y verificación en dev
└── tasks.md                                # Desglose de tareas por repositorio y orden de merge
```

### Ficheros afectados (implementación)

#### Se crean o modifican

| Repositorio | Fichero | Cambio |
|---|---|---|
| `shoplab-helpdesk` | `infra/observability/dashboards/r2dbc-pool.json` | Nuevo: dashboard dedicado `ShopLab · R2DBC Pool` (`uid: shoplab-r2dbc-pool`) |
| `shoplab-helpdesk` | `infra/observability/kustomization.yaml` | Registrar `shoplab-dashboard-r2dbc-pool` (7 `ConfigMap` totales) |
| `shoplab-helpdesk` | `infra/docker-compose.benchmark.yml` | Nuevo: stack Compose totalmente aislado (`shoplab-bench`, PostgreSQL y Prometheus efímeros, puertos aleatorios, `threaddump` solo aquí, sin Ollama) |
| `shoplab-helpdesk` | `infra/observability/prometheus/prometheus.benchmark.yml` | Nuevo: configuración Prometheus dedicada del stack aislado (scrape `5s`, red interna `bench-net`) |
| `shoplab-helpdesk` | `load-tests/stub/openai_stub.py`, `load-tests/stub/test_openai_stub.py` | Nuevo: stub OpenAI-compatible ligero (`asyncio`, biblioteca estándar) + pruebas unitarias |
| `shoplab-helpdesk` | `load-tests/benchmark/embeddings-fixture.json`, `load-tests/benchmark/corpus/` | Nuevo: vectores `bge-m3` precalculados para las consultas RAG + generador/fixtures del lote grande E3 |
| `shoplab-helpdesk` | `load-tests/k6/benchmark-chat.js`, `load-tests/k6/benchmark-hybrid.js`, `load-tests/k6/benchmark-index-search.js` | Nuevo: scripts k6 para E1a (`chat-50`), E1b (`chat-200`), E2 (`hybrid-burst`) y E3 (`index-while-search`) reutilizando `lib/sse.js` y `prompts.json` |
| `shoplab-helpdesk` | `load-tests/scripts/run-benchmark.sh`, `load-tests/scripts/benchmark_report.py`, `load-tests/scripts/test_benchmark_report.py` | Nuevo: orquestador con aislamiento, pre-flight, guardias RAM/error, muestreo `boundedElastic` (`/actuator/threaddump` + respaldo `/proc`), agregador comparativo y pruebas unitarias |
| `shoplab-helpdesk` | `Makefile`, `load-tests/README.md`, `.github/workflows/ci.yml` | Target `benchmark-r2dbc`, documentación de uso/aislamiento y validación estática en CI (sin k6 en CI) |
| `shoplab-helpdesk` | `docs/rendimiento-jdbc-vs-r2dbc.md`, `load-tests/results/reference/benchmark-jdbc-r2dbc/` | Nuevo (tras ejecutar las mediciones con `ask`): informe comparativo final, presupuesto `max_connections`, puerta del 10 % y artefactos curados |
| `shoplab-helpdesk` | `infra/docker-compose.yml` | Exponer `${SHOPLAB_CHAT_PERSISTENCE_MODE:-r2dbc}` en `chat-service` (paridad con `retrieval-service`) y, si el benchmark cambia el pool, fijar `SPRING_R2DBC_POOL_*` |
| `shoplab-helpdesk` | `docs/observabilidad.md`, `docs/capacidad-chat.md`, `README.md` | Actualizar tabla a 7 dashboards, enlazar `PrometheusRule/r2dbc-pool` y `docs/rendimiento-jdbc-vs-r2dbc.md` |
| `shoplab-infra` | `k8s/base/alerts/r2dbc-pool-prometheusrule.yaml` | Nuevo: `PrometheusRule/r2dbc-pool` (alertas de saturación y pool agotado) |
| `shoplab-infra` | `k8s/base/alerts/kustomization.yaml` | Registrar `r2dbc-pool-prometheusrule.yaml` |
| `shoplab-infra` | `rules-tests/r2dbc-pool.test.yaml` | Nuevo: pruebas unitarias `promtool test rules` (disparo, recuperación, picos `< for`, reposo y servicios en `jdbc`) |
| `shoplab-infra` | `docs/observability.md` | Actualizar conteo a 7 `ConfigMap` y documentar `PrometheusRule/r2dbc-pool` |
| `shoplab-infra` | `apps/<servicio>/base/kustomization.yaml` *(condicional)* | Solo si los resultados cambian el tamaño del pool respecto a `2 / 10`: fijar `SPRING_R2DBC_POOL_*` en `dev` (manteniendo `SHOPLAB_PERSISTENCE_MODE=jdbc` hasta LAB-142) |
| `shoplab-service-template` | `src/main/resources/application.yml` *(condicional)* y `README.md` | Fijar el tamaño calibrado del pool R2DBC (si cambia respecto a `2 / 10 / 5s`) y documentar la decisión y el límite por servicio frente a `max_connections` |

#### No se tocan

- `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-gateway`
- `shoplab-helpdesk/infra/observability/dashboards/{http,jvm,pods,health,llm-cost,chat-slos}.json`
- `shoplab-infra/k8s/base/alerts/prometheusrule.yaml` (`ServiceDown`), `shoplab-infra/k8s/base/alerts/chat-slos-prometheusrule.yaml`, `shoplab-infra/rules-tests/{service-down,chat-slos}.test.yaml`
- `SHOPLAB_PERSISTENCE_MODE=jdbc` en `shoplab-infra/apps/*/base/kustomization.yaml` (permanece hasta LAB-142)

**Structure Decision**: mantener el stack aislado de benchmark, el stub OpenAI-compatible, los scripts k6, el 7.º dashboard de Grafana y el informe final en el repositorio paraguas `shoplab-helpdesk`; las alertas `PrometheusRule` (y el eventual ajuste `SPRING_R2DBC_POOL_*` en `dev`) en `shoplab-infra`; y el valor por defecto calibrado del pool R2DBC en `shoplab-service-template`.

## Pull requests y orden de merge

0. **PR 0 — `shoplab-helpdesk` (este PR de spec)**: `spec.md`, `plan.md`, `research.md`, `data-model.md`, `contracts/`, `quickstart.md`, `tasks.md`.
1. **PR 1 — `shoplab-helpdesk` (tooling de benchmark aislado + 7.º dashboard `ShopLab · R2DBC Pool`)**:
   - Antes de cerrar PR 1, verificar en vivo (con un `smoke` mínimo del stack `shoplab-bench`, sin carga pesada) los puntos **`A comprobar`**: inventario exacto de `r2dbc_pool_*` y `hikaricp_connections_*` en `chat-service:v0.7.0` y `retrieval-service:v0.7.0`, muestreo `/actuator/threaddump` para `boundedElastic-*`, y `SHOW max_connections`.
   - Al fusionar PR 1 en `main`, Argo CD (`shoplab-observability`) despliega `ShopLab · R2DBC Pool` en `dev` y la suite de benchmark queda disponible.
2. **PR 2 — `shoplab-infra` (alertas `PrometheusRule/r2dbc-pool` + `rules-tests/r2dbc-pool.test.yaml`)**:
   - Se fusiona tras PR 1 para que el dashboard `ShopLab · R2DBC Pool` citado en las anotaciones de alerta ya exista en Grafana y las series `r2dbc_pool_*` estén verificadas.
3. **Ejecución de la comparativa en local (con `ask` obligatorio antes de cada bloque pesado)**:
   - Ejecutar la matriz `jdbc` vs `r2dbc` (E1a, E1b escalado por fases, E2, E3) en `shoplab-bench` (y calibración de pool si aplica), más Nivel 2 opcional (`<= 6 VUs` contra Ollama real) solo si el usuario lo aprueba mediante `ask`.
4. **PR 3 — `shoplab-service-template` (pool R2DBC calibrado y documentado)**:
   - Fijar en `src/main/resources/application.yml` (si cambia respecto a `2 / 10 / 5s`) y documentar en `README.md` el tamaño de pool elegido y su presupuesto frente a `max_connections`; verificar `./mvnw -B -ntp verify`.
5. **PR 4 — `shoplab-infra` *(condicional, solo si cambia el pool en `dev`)***:
   - Añadir `SPRING_R2DBC_POOL_*` en `apps/<servicio>/base/kustomization.yaml` (manteniendo `SHOPLAB_PERSISTENCE_MODE=jdbc` hasta LAB-142); pasar `make check`.
6. **PR 5 — `shoplab-helpdesk` (cierre de evidencia, informe y docs)**:
   - Publicar `docs/rendimiento-jdbc-vs-r2dbc.md`, archivar `load-tests/results/reference/benchmark-jdbc-r2dbc/`, actualizar `docs/observabilidad.md`, `docs/capacidad-chat.md`, `README.md` y (si procede) `SPRING_R2DBC_POOL_*` en `infra/docker-compose.yml`; comprobar `make up` (y `OPTIONAL_COMPONENTS=grafana`) funcionando sin pasadas extra. Si algún escenario empeoró `> 10 %`, dejar documentado el bloqueo para abrir historia de seguimiento antes de LAB-142.

## Riesgos

- **Saturación de RAM o CPU local en 200 streams (E1b) o indexado concurrente (E3)**: mitigado aislando completamente de Ollama (stub ligero `~30 MB` RAM), escalando por fases (`50 → 100 → 200`), comprobando RAM libre antes de cada etapa, vigilando RAM/errores durante la ejecución con corte automático y exigiendo `ask` explícito al usuario antes de lanzar carga pesada.
- **Colisión de puertos o contaminación de la base del usuario**: mitigado con `name: shoplab-bench`, red dedicada, puertos efímeros aleatorios en `127.0.0.1` resueltos con `docker compose port` y volumen anónimo destruido al salir; `pgdata` y el clúster `make up` nunca se tocan.
- **Diferencia en nombres/etiquetas exactas de `r2dbc_pool_*` o `hikaricp_connections_*` (`A comprobar`)**: mitigado verificando el texto real de `/actuator/prometheus` en un arranque `smoke` del stack aislado antes de cerrar PR 1 y PR 2.
- **Contención artificial en `chat-service` o `retrieval-service` por `max-size: 10` con búsqueda híbrida (`2×` conexiones)**: no es un fallo de diseño sino precisamente lo que LAB-141 busca medir; el plan prevé tanto la comparativa justa `10 vs 10` como un barrido acotado de `max-size` en R2DBC respetando el techo `max_connections` del PostgreSQL compartido.
- **Sobrecarga del muestreo `/actuator/threaddump` a 200 streams**: un volcado completo de hilos cada 1 s puede introducir pausas safepoint de JVM. Mitigado muestreando a intervalo prudente (`5 s`, configurable) y midiendo en paralelo con `jvm_threads_live_threads` (Prometheus) y respaldo ligero `/proc/1/task/*/comm` (sin safepoint JVM).
- **Desincronización entre `embeddings-fixture.json` y el corpus sembrado**: mitigado verificando en el pre-flight del benchmark que la consulta de calentamiento devuelve `event: sources` + `token` + `done` (falla rápido si cae en `no_context`).

## Complexity Tracking

> Sin violaciones de la Constitución.
