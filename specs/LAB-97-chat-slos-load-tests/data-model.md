# Data Model & Metrics Catalog: SLOs y pruebas de carga del chat (LAB-97)

Catálogo de SLIs en Prometheus, paneles de `ShopLab · Chat SLOs`, métricas de k6 y esquemas de los artefactos de resultados por ejecución.

## 1. Catálogo de SLOs del chat (4 objetivos)

| ID | SLO | SLI Prometheus (namespace `shoplab-dev`) | SLI k6 (cliente E2E) | Umbral inicial | Ventana / `for` | Severidad | Dependencia de hardware |
|---|---|---|---|---|---|---|---|
| `ttft_p95` | Tiempo al primer token (p95) | `histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_first_token_seconds_bucket{namespace="shoplab-dev"}[5m])))` | `p(95)` de `chat_ttft_ms` (solo turnos con `sources`) | `<= 4.0 s` | `5m` / `for: 5m` | `warning` | **A comprobar** |
| `turn_latency_p95` | Latencia por turno completado (p95) | `histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_response_seconds_bucket{namespace="shoplab-dev",outcome="completed"}[5m])))` | `p(95)` de `chat_turn_duration_ms` (turnos con `event: done`) | `<= 20.0 s` | `5m` / `for: 5m` | `warning` | **A comprobar** |
| `error_rate` | Tasa de error del chat | `sum(rate(shoplab_chat_response_seconds_count{namespace="shoplab-dev",outcome="error"}[5m])) / (sum(rate(shoplab_chat_response_seconds_count{namespace="shoplab-dev",outcome!="cancelled"}[5m])) > 0)` | `rate` de `chat_error_rate` (HTTP != 200, timeout, `event: error` o sin `event: done`) | `<= 2 %` (`0.02`) | `5m` / `for: 5m` | `critical` | Parcial (**A comprobar** punto de saturación) |
| `cost_per_conversation` | Coste medio de referencia por conversación (`N = 3` turnos) | `3 * (sum(increase(litellm_spend_metric_total{namespace="shoplab-dev",api_key_alias=~"chat-.*"}[15m])) / (sum(increase(shoplab_chat_turns_total{namespace="shoplab-dev"}[15m])) > 0))` | `(spend_after - spend_before) / total_conversations` (exacto de la corrida) | `<= $0.005 USD` | `15m` / `for: 10m` | `warning` | No (**A comprobar** distribución real de tokens) |

Notas sobre las fórmulas:

- **Guarda de tráfico mínimo en las 4 alertas**: `>= 5` eventos en la ventana (`increase(...[5m]) >= 5` o `[15m] >= 5`) para evitar ruido de muestra pequeña, `NaN` en reposo y el comportamiento inicial de `increase()` (LAB-65 D6).
- **Retención en `dev`**: todas las ventanas (`5m` y `15m`) están muy por debajo de la retención de `6h` de Prometheus en `dev`.
- **Techo de 30 s del histograma de Micrometer**: `publishPercentileHistogram()` fija por defecto un cubo finito máximo de `30 s` (`le="30.0"`). Ningún umbral de Prometheus o Grafana debe superar `30 s` (el umbral rojo del panel 3 se fija en `>= 28 s`, no `35 s`); si el hardware local superara `30 s`, k6 lo reportará con precisión en cliente, pero elevar el techo de Prometheus requeriría modificar `shoplab-chat-service` (fuera de alcance).
- **Matiz del denominador de coste**: `shoplab_chat_turns_total` incluye `small_talk`/`no_context` (coste `0`, diluyen ligeramente la media) y excluye turnos fallidos que consumieron tokens antes de fallar; aceptado como coste de referencia sin tocar `chat-service`.
- **Dashboard portable (compose y `dev`)**: en `chat-slos.json` las consultas **no fijan `namespace="shoplab-dev"`** para que funcionen igual en Docker Compose (`--profile observability`, sin etiqueta `namespace`) y en el clúster `dev` (un solo `chat-service` y un solo `litellm`). Las alertas `PrometheusRule` de `shoplab-infra` sí acotan `namespace="shoplab-dev"`, coherente con `ServiceDown`. En compose no hay alertas (`ALERTS` devuelve `0`).

## 2. Paneles del dashboard `ShopLab · Chat SLOs` (`chat-slos.json`)

| # | Panel | Tipo | Expresión PromQL | Unidad / Umbrales |
|---|---|---|---|---|
| 1 | Alertas SLO activas | `stat` | `count(ALERTS{alertname=~"Chat.*SLOBreach",alertstate="firing"}) or vector(0)` | `short` (`0` verde, `>= 1` rojo) |
| 2 | TTFT p95 actual (5m) | `stat` | `histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_first_token_seconds_bucket[5m])))` | `s` (`< 4` verde, `>= 4` amarillo, `>= 8` rojo) |
| 3 | Latencia p95 por turno (5m) | `stat` | `histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_response_seconds_bucket{outcome="completed"}[5m])))` | `s` (`< 20` verde, `>= 20` amarillo, `>= 28` rojo; techo histograma Micrometer `30 s`) |
| 4 | Tasa de error actual (5m) | `stat` | `(sum(rate(shoplab_chat_response_seconds_count{outcome="error"}[5m])) or vector(0)) / (sum(rate(shoplab_chat_response_seconds_count{outcome!="cancelled"}[5m])) > 0)` | `percentunit` (`< 0.02` verde, `>= 0.02` rojo) |
| 5 | Coste medio por conversación (`N = 3`, 15m) | `stat` | `3 * (sum(increase(litellm_spend_metric_total{api_key_alias=~"chat-.*"}[15m])) / (sum(increase(shoplab_chat_turns_total[15m])) > 0))` | `currencyUSD`, `decimals: 4` (`< 0.005` verde, `>= 0.005` rojo) |
| 6 | Serie temporal TTFT (p50 y p95) vs SLO | `timeseries` | `histogram_quantile(0.50, ...)` y `histogram_quantile(0.95, ...)` sobre `shoplab_chat_first_token_seconds_bucket[5m]` | `s`, línea de umbral en `4 s` |
| 7 | Serie temporal latencia por turno (p50 y p95) vs SLO | `timeseries` | `histogram_quantile(0.50, ...)` y `histogram_quantile(0.95, ...)` sobre `shoplab_chat_response_seconds_bucket{outcome="completed"}[5m]` | `s`, línea de umbral en `20 s` |
| 8 | Serie temporal tasa de error del chat vs SLO | `timeseries` | misma expresión de panel 4 | `percentunit`, línea de umbral en `0.02` |
| 9 | Serie temporal coste por conversación (`N = 3`) vs SLO | `timeseries` | misma expresión de panel 5 | `currencyUSD`, `decimals: 4`, línea de umbral en `0.005` |
| 10 | Diagnóstico: tasa de turnos por tipo (`kind`) | `timeseries` | `sum by (kind) (rate(shoplab_chat_turns_total[5m])) * 60` | `turnos/min` (`with_context`, `no_context`, `small_talk`) |
| 11 | Diagnóstico: errores 5xx del gateway en ruta `chat` | `timeseries` | `sum by (status) (rate(spring_cloud_gateway_requests_seconds_count{routeId="chat",status=~"5.."}[5m]))` | `reqps` (complementa `ServiceDown` y detecta fallos antes de `chat-service`) |

Descripciones obligatorias en los paneles de `chat-slos.json`:

- En paneles de coste: indicar explícitamente `N = 3 turnos/conversación`, precios de referencia de LiteLLM (`infra/litellm/config.yaml`), exclusión de `retrieval-*` y límite de 6 h de retención en `dev` (LAB-65).
- En paneles de TTFT y latencia: indicar que los umbrales iniciales están sujetos a calibración según el hardware local (ver `docs/capacidad-chat.md`).

## 3. Métricas personalizadas de k6 (`load-tests/k6/chat-load.js`)

| Métrica k6 | Tipo | Significado |
|---|---|---|
| `chat_ttft_ms` | `Trend` (ms) | `res.timings.waiting` en turnos `with_context` completados (recibieron `event: sources` y `event: done`) |
| `chat_turn_duration_ms` | `Trend` (ms) | `res.timings.duration` en turnos completados con `event: done` |
| `chat_error_rate` | `Rate` | Proporción de peticiones fallidas (HTTP != 200, timeout, `event: error` mid-stream o ausencia de `event: done`) |
| `chat_sse_midstream_errors` | `Counter` | Fallos recibidos como `event: error` después de abrir HTTP `200` |
| `chat_budget_exceeded_errors` | `Counter` | Respuestas `429` (`SLHD_CHAT_00007`, disyuntor inmediato) |
| `chat_no_context_turns` | `Counter` | Turnos de pregunta de política/producto respondidos sin `event: sources` (señal de base sin sembrar o umbral alto) |
| `chat_tokens_fragments` | `Trend` | Número de fragmentos reportados en `event: done` (`fragments`) |
| `chat_turns_completed` | `Counter` | Total de turnos completados correctamente |

## 4. Esquema de `load-tests/k6/prompts.json`

Archivo JSON versionado con preguntas sintéticas públicas sobre `data/kb/` y catálogo Olist (sin datos reales ni PII):

```json
{
  "version": "1.0",
  "singleTurn": [
    {
      "id": "policy-returns-01",
      "category": "policy",
      "expectSources": true,
      "message": "¿Cuál es el plazo para devolver un pedido en ShopLab?"
    },
    {
      "id": "policy-shipping-01",
      "category": "policy",
      "expectSources": true,
      "message": "¿Cuánto tarda un envío estándar y cómo puedo rastrearlo?"
    },
    {
      "id": "product-catalog-01",
      "category": "product",
      "expectSources": true,
      "message": "¿Tienen productos de electrónica disponibles en stock?"
    },
    {
      "id": "smalltalk-01",
      "category": "small_talk",
      "expectSources": false,
      "message": "Hola, ¿qué puedes hacer?"
    }
  ],
  "multiTurn": [
    {
      "id": "conv-returns-3t",
      "turns": [
        "¿Cuál es la política de devoluciones?",
        "¿Y cuánto tarda el reembolso?",
        "¿Puedo cambiar el producto en lugar de pedir reembolso?"
      ]
    }
  ]
}
```

## 5. Esquema de `summary.json` por ejecución

Cada corrida en `load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/summary.json` (y copia curada en `load-tests/results/reference/`) sigue este esquema estable:

```json
{
  "schemaVersion": "1.0",
  "runId": "20261229-143000-baseline",
  "timestampUtc": "2026-12-29T14:30:00Z",
  "profile": "baseline",
  "target": {
    "mode": "cluster",
    "baseUrl": "http://shoplab.localtest.me:8080",
    "prometheusUrl": "http://localhost:9090"
  },
  "environment": {
    "hostCpu": "A rellenar por run-chat-load.sh",
    "hostRamGb": 32,
    "gpu": "none | <modelo NVIDIA>",
    "chatModel": "llama3.2:3b",
    "embedModel": "bge-m3",
    "persistenceMode": "jdbc | r2dbc | unknown",
    "chatServiceImage": "ghcr.io/leandroamariles/chat-service:v0.6.0",
    "k6Image": "grafana/k6:1.1.0"
  },
  "loadConfig": {
    "maxVus": 2,
    "duration": "5m",
    "turnsPerConversation": 3,
    "stateless": true,
    "cleanupApplied": false,
    "promScrapeWaitSeconds": 65
  },
  "metrics": {
    "turnsTotal": 48,
    "turnsCompleted": 48,
    "conversationsTotal": 16,
    "throughputTurnsPerMin": 9.6,
    "ttftMs": { "p50": 0, "p95": 0, "p99": 0, "max": 0 },
    "turnDurationMs": { "p50": 0, "p95": 0, "p99": 0, "max": 0 },
    "errorRate": 0.0,
    "sseMidstreamErrors": 0,
    "budgetExceededErrors": 0,
    "cost": {
      "source": "prometheus:litellm_spend_metric_total{api_key_alias=~\"chat-.*\"}",
      "valid": true,
      "warning": null,
      "initialSeriesAbsent": false,
      "includesConcurrentChatTraffic": true,
      "scrapeWaitSeconds": 65,
      "spendBeforeUsd": 0.0,
      "spendAfterUsd": 0.0,
      "runTotalUsd": 0.0,
      "perTurnUsd": 0.0,
      "perConversationUsd": 0.0,
      "referenceTurnsPerConversation": 3,
      "tokensDelta": { "input": 0, "output": 0, "total": 0 }
    }
  },
  "sloEvaluation": {
    "ttft_p95": { "target": "<= 4000 ms", "actual": 0, "pass": true },
    "turn_latency_p95": { "target": "<= 20000 ms", "actual": 0, "pass": true },
    "error_rate": { "target": "<= 0.02", "actual": 0, "pass": true },
    "cost_per_conversation": { "target": "<= 0.005 USD", "actual": 0, "pass": true },
    "overallPass": true,
    "aborted": false,
    "abortReason": null
  }
}
```
