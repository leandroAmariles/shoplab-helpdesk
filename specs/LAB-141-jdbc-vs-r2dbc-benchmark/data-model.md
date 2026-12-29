# Data Model & Metrics Catalog: Comparativa JDBC vs R2DBC (LAB-141)

**Feature**: `specs/LAB-141-jdbc-vs-r2dbc-benchmark/spec.md` | **Fecha**: 2026-12-29

Este documento define el catálogo de escenarios, métricas, paneles de Grafana, presupuesto de conexiones frente a `max_connections` y esquemas JSON de resultados. No se crean ni modifican tablas ni migraciones en PostgreSQL.

---

## 1. Matriz de escenarios de benchmark

Cada escenario del Nivel 1 se ejecuta primero con `SHOPLAB_PERSISTENCE_MODE=jdbc` (línea base) y luego con `SHOPLAB_PERSISTENCE_MODE=r2dbc` sobre el mismo estado inicial del PostgreSQL efímero de `shoplab-bench` y con los artefactos `chat-service:v0.7.0` y `retrieval-service:v0.7.0`.

| ID | Perfil | Nivel | Objetivo HTTP | Carga y concurrencia | Memoria / DB ejercitada | Disyuntor y guardias |
| --- | --- | --- | --- | --- | --- | --- |
| **E0** | `bench-smoke` | Nivel 1 (stub) | `POST /api/chat` + `GET /api/knowledge/search?searchMode=hybrid` | 2 VUs, 10 iteraciones (~30 s) | Verifica `sources`+`token`+`done`, `threaddump`, `r2dbc_pool_*` / `hikaricp_*` y aislamiento | Error `> 0 %` falla el pre-flight |
| **E1a** | `chat-50` | Nivel 1 (stub, **`ask` obligatorio**) | `POST /api/chat` (SSE) | **50 streams SSE simultáneos** (escalón `10 → 25 → 50`, meseta `2 min` a 50 VUs, think time `0–0,5 s`, stream stub `~1,5–2 s`) | Conversaciones multi-turno (`conversationId`, 3 turnos) + RAG `hybrid` (`chat` + `retrieval` + `pgvector` HNSW + GIN) | Error `> 25 %` tras `30 s` o RAM libre `< 2 GB` / Docker `> 85 %` |
| **E1b** | `chat-200` | Nivel 1 (stub, **`ask` obligatorio**) | `POST /api/chat` (SSE) | **200 streams SSE simultáneos** (escalado por fases `50 → 100 → 200`, `90 s` por escalón, meseta `2 min` a 200 VUs) | Igual que E1a a 4× concurrencia; estresa Netty, hilos `boundedElastic` (JDBC) y pools de `chat` y `retrieval` | Igual que E1a; si corta en fase intermedia registra el techo alcanzado |
| **E2** | `hybrid-burst` | Nivel 1 (stub, **`ask` obligatorio**) | `GET /api/knowledge/search?searchMode=hybrid` y `GET /api/knowledge/products/search?searchMode=hybrid` | Ráfaga en fases `20 → 50 → 100` VUs (`60 s` por escalón, `A comprobar` techo seguro) | `retrieval-service`: doble conexión simultánea por búsqueda (`2×`, ADR-0038/0041), `SET LOCAL`, HNSW + GIN | Error `> 25 %` tras `30 s` o guardia RAM |
| **E3** | `index-while-search` | Nivel 1 (stub, **`ask` obligatorio**) | Paralelo: `POST /api/documents` (lote grande sintético) + `GET /api/knowledge/search?searchMode=hybrid` | Escritura concurrente de lote grande (`40` docs Markdown sintéticos `~50 KB`, **`A comprobar`**) + `20–40` VUs en búsqueda `hybrid` sostenida (`2–3 min`) | Contención lectura/escritura en `retrieval.document`, `retrieval.chunk` (HNSW) y `retrieval.chunk_lexical` (GIN) + pool de `retrieval-service` | Error `> 25 %` tras `30 s` o guardia RAM |
| **E4** | `ollama-sanity` *(opcional)* | Nivel 2 (Ollama real, **`A comprobar`**, **`ask` obligatorio**) | `POST /api/chat` (reutilizando `multi-turn` de LAB-97) | `2` a `<= 6 VUs`, `3–5 min` | Comprobación extremo a extremo con LiteLLM + Ollama real (`llama3.2:3b`, `bge-m3`) sin superar el límite de LAB-97 | Mismos disyuntores de LAB-97 + guardia RAM |

---

## 2. Catálogo de métricas recolectadas por corrida

| Categoría | Métrica | Fuente en modo `jdbc` | Fuente en modo `r2dbc` | Agregación en informe |
| --- | --- | --- | --- | --- |
| **Latencia cliente** | Duración total (`p50`, `p95`, `p99`, `max`) | k6 (`bench_duration_ms` / `chat_turn_duration_ms`) | Igual | Tabla por escenario + delta `%` |
| **Primer token (TTFT)** | Tiempo hasta primer bloque SSE (`p50`, `p95`, `p99`) | k6 (`chat_ttft_ms`, solo E1a/E1b/E4 con `sources`) | Igual | Tabla por escenario + delta `%` |
| **Errores y caudal** | Tasa de error HTTP+SSE y req/s (o turnos/min) | k6 (`bench_error_rate`, `http_reqs`) | Igual | Tabla por escenario + comprobación `< 1 %` |
| **Hilos JVM vivos** | `jvm_threads_live_threads` | Prometheus (`chat-service`, `retrieval-service`) | Igual | Media y pico en ventana |
| **Hilos `boundedElastic`** | Conteo de hilos `boundedElastic-*` (total y `RUNNABLE`) | Muestreo `/actuator/threaddump` cada `5 s` (respaldo `/proc/1/task/*/comm`) **`A comprobar`** | Igual | Media y pico en ventana |
| **Conexiones del pool en uso** | Activas / adquiridas | `hikaricp_connections_active` **`A comprobar`** | `r2dbc_pool_acquired_connections` **`A comprobar`** | Media y pico por servicio |
| **Conexiones del pool ociosas / asignadas / máximo** | Capacidad del pool | `hikaricp_connections_idle`, `hikaricp_connections_max` **`A comprobar`** | `r2dbc_pool_idle_connections`, `r2dbc_pool_allocated_connections`, `r2dbc_pool_max_allocated_connections` **`A comprobar`** | Pico y `%` saturación |
| **Conexiones pendientes** | Peticiones esperando conexión | `hikaricp_connections_pending` **`A comprobar`** | `r2dbc_pool_pending_connections` **`A comprobar`** | Media, pico y `%` tiempo `> 0` |
| **CPU** | Uso de CPU de proceso y contenedor | `process_cpu_usage`, `system_cpu_usage` + `docker stats` | Igual | Media y pico por servicio |
| **Memoria** | Heap JVM, RSS contenedor y RAM libre host | `jvm_memory_used_bytes{area="heap"}` / `jvm_memory_max_bytes`, `docker stats`, RAM libre host | Igual | Pico por servicio + mínimo libre host |

---

## 3. Paneles del dashboard dedicado `ShopLab · R2DBC Pool` (`r2dbc-pool.json`)

- **Archivo**: `shoplab-helpdesk/infra/observability/dashboards/r2dbc-pool.json`
- **Metadatos**: `uid: "shoplab-r2dbc-pool"`, `title: "ShopLab · R2DBC Pool"`, `schemaVersion: 41`, `editable: false`, `tags: ["shoplab"]`, `refresh: "30s"`, `timezone: "utc"`
- **Variables**:
  1. `datasource`: tipo `datasource`, `query: "prometheus"`.
  2. `application`: tipo `query`, `label_values(r2dbc_pool_acquired_connections, application)`, `includeAll: true`, `multi: true`, por defecto `All`.

| ID | Tipo | Grid (`x,y,w,h`) | Título | Consulta PromQL (series `r2dbc_pool_*` marcadas **`A comprobar`** en vivo) | Umbrales / unidad |
| --- | --- | --- | --- | --- | --- |
| 1 | `stat` | `0,0,6,5` | Alertas de pool R2DBC activas | `count(ALERTS{alertname=~"R2dbcPool.*",alertstate="firing"}) or vector(0)` | `short`; verde `0`, rojo `>= 1` |
| 2 | `stat` | `6,0,6,5` | Conexiones R2DBC asignadas (total) | `sum(r2dbc_pool_allocated_connections) or vector(0)` | `short`; amarillo `>= 75`, rojo `>= 88` (sobre `max_connections = 100`, **`A comprobar`**) |
| 3 | `stat` | `12,0,6,5` | Presupuesto máximo configurado (todos los servicios) | `sum(r2dbc_pool_max_allocated_connections) or vector(0)` | `short`; amarillo `>= 80`, rojo `>= 90` (límite seguro `< 97` útiles, **`A comprobar`**) |
| 4 | `stat` | `18,0,6,5` | Peticiones pendientes totales | `sum(r2dbc_pool_pending_connections) or vector(0)` | `short`; verde `0`, amarillo `>= 1`, rojo `>= 5` |
| 5 | `timeseries` | `0,5,12,8` | Saturación del pool por servicio (%) | `sum by (application, instance) (r2dbc_pool_acquired_connections{application=~"$application"}) / (sum by (application, instance) (r2dbc_pool_max_allocated_connections{application=~"$application"}) > 0)` | `percentunit`; umbral `0.70` amarillo, `0.85` rojo |
| 6 | `timeseries` | `12,5,12,8` | Peticiones pendientes de conexión | `sum by (application, instance) (r2dbc_pool_pending_connections{application=~"$application"})` | `short`; umbral `1` rojo |
| 7 | `timeseries` | `0,13,12,8` | Conexiones adquiridas frente a máximo del pool | A: `sum by (application, instance) (r2dbc_pool_acquired_connections{application=~"$application"})`; B: `sum by (application, instance) (r2dbc_pool_max_allocated_connections{application=~"$application"})` | `short` |
| 8 | `timeseries` | `12,13,12,8` | Conexiones asignadas y ociosas | A: `sum by (application, instance) (r2dbc_pool_allocated_connections{application=~"$application"})`; B: `sum by (application, instance) (r2dbc_pool_idle_connections{application=~"$application"})` | `short` |
| 9 | `timeseries` | `0,21,24,8` | Presupuesto acumulado frente a `max_connections` del PostgreSQL compartido | A: `sum by (application) (r2dbc_pool_allocated_connections)` (apilado); B: `sum(r2dbc_pool_max_allocated_connections)` (límite pools); C: `vector(97)` (conexiones útiles, **`A comprobar`** tras `SHOW max_connections`) | `short`; línea roja en techo útil |

---

## 4. Modelo de presupuesto de conexiones frente a `max_connections`

Valores iniciales de partida antes de la medición empírica (**`A comprobar`** en vivo con `SHOW max_connections;` y `SHOW superuser_reserved_connections;`):

| Consumidor | `max-size` actual | Réplicas en `dev` (estacionario) | Réplicas pico en rollout (`maxSurge: 1`) | Conexiones estacionarias máx. | Conexiones pico rollout | Notas |
| --- | --- | --- | --- | --- | --- | --- |
| `chat-service` | `10` | `1` | `2` | `10` | `20` | Memoria + feedback |
| `retrieval-service` | `10` | `1` | `2` | `10` | `20` | **Factor `2×`** por búsqueda híbrida (ADR-0038/0041) |
| `eval-service` | `10` | `1` | `2` | `10` | `20` | Tráfico bajo/admin; candidato a reducir si `retrieval` sube |
| `catalog-service` | `10` | `1` | `2` | `10` | `20` | Lecturas de catálogo y MCP |
| Flyway (arranque) | `1` transitoria | — | `1` por despliegue | `0` | `1–4` | `DriverManagerDataSource` privado, se cierra tras migrar |
| `mlflow` *(solo compose `--profile mlops`)* | `~4` | `0` en `dev` | `0` | `0` (`4` compose) | `0` (`4` compose) | Solo si se levanta `make mlops` |
| Superusuario + admin/psql | — | — | — | `3 + 5 = 8` | `8` | `superuser_reserved_connections = 3` (**`A comprobar`**) |
| **Total** | — | **4 pods** | **hasta 8 pods** | **48 / 100** | **89–92 / 100** | Regla: suma estacionaria `<= 70 %` y pico rollout `< max_connections - superuser` |

Fórmula de presupuesto que documentará `docs/rendimiento-jdbc-vs-r2dbc.md`:
$$\sum_{s \in \text{servicios}} (\text{max\_size}_s \times \text{réplicas\_máx}_s) + \text{margen\_flyway\_admin} \le \text{max\_connections} - \text{superuser\_reserved\_connections}$$

---

## 5. Esquemas JSON de resultados de benchmark

### 5.1 Por corrida (`load-tests/results/runs/<run-id>/summary.json`)

```json
{
  "schemaVersion": "1.0",
  "runId": "20261229-183000-bench-r2dbc-chat-50",
  "timestampUtc": "2026-12-29T18:30:00Z",
  "tier": "tier1-stub",
  "scenario": "chat-50",
  "persistenceMode": "r2dbc",
  "poolConfig": {
    "chat": { "initialSize": 2, "maxSize": 10, "maxAcquireTime": "5s" },
    "retrieval": { "initialSize": 2, "maxSize": 10, "maxAcquireTime": "5s" }
  },
  "environment": {
    "hostCpu": "AMD Ryzen 9 9900X",
    "hostRamGb": 31.0,
    "hostMinFreeRamGb": 12.4,
    "dockerCpus": 24,
    "dockerMemGb": 15.2,
    "chatServiceImage": "ghcr.io/leandroamariles/chat-service:v0.7.0",
    "retrievalServiceImage": "ghcr.io/leandroamariles/retrieval-service:v0.7.0",
    "postgresImage": "pgvector/pgvector:0.8.7-pg16",
    "postgresMaxConnections": 100,
    "k6Image": "grafana/k6:1.1.0",
    "stubConfig": { "ttftMs": 120, "tokenCount": 24, "tokenIntervalMs": 60 }
  },
  "clientMetrics": {
    "requestsTotal": 0,
    "requestsSucceeded": 0,
    "errorRate": 0.0,
    "throughputPerSec": 0.0,
    "latencyMs": { "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0 },
    "ttftMs": { "p50": 0.0, "p95": 0.0, "p99": 0.0, "max": 0.0 }
  },
  "services": {
    "chat-service": {
      "threadsLive": { "avg": 0.0, "max": 0.0 },
      "boundedElasticThreads": { "avg": 0.0, "max": 0, "runnableMax": 0, "source": "actuator-threaddump" },
      "pool": { "activeAvg": 0.0, "activeMax": 0.0, "idleAvg": 0.0, "pendingAvg": 0.0, "pendingMax": 0.0, "allocatedMax": 0.0, "maxConfigured": 10 },
      "cpu": { "processAvg": 0.0, "processMax": 0.0 },
      "memory": { "heapUsedMaxBytes": 0, "heapMaxBytes": 0, "containerRssMaxBytes": 0 }
    },
    "retrieval-service": { "...": "misma estructura" }
  },
  "guards": {
    "aborted": false,
    "abortReason": null
  }
}
```

### 5.2 Comparativa agregada (`load-tests/results/reference/benchmark-jdbc-r2dbc/comparison.json`)

Agrupa pares `(jdbcRunId, r2dbcRunId)` por escenario, calcula `deltaPct = ((r2dbc - jdbc) / jdbc) * 100` para `latencyMs.{p50,p95,p99}`, `ttftMs.{p50,p95,p99}`, `threadsLive.max`, `boundedElasticThreads.max`, `pool.activeMax`, `pool.pendingMax`, `cpu.processAvg` y `memory.heapUsedMaxBytes`, y evalúa la **puerta del 10 %**:
- `regressionOver10Pct`: `true` si cualquier percentil de latencia/TTFT (`p50`, `p95`, `p99`) en algún escenario empeora `> +10.0 %` (y con diferencia absoluta relevante `> 5 ms` para no disparar ruido de sub-milisegundo) o si la tasa de error aumenta `> 1 pp`;
- `verdict`: `"PASS_READY_FOR_LAB_142"` o `"BLOCKED_OPEN_FOLLOWUP_ISSUE"`.
