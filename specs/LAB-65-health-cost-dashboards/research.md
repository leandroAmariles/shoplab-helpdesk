# Research: Paneles de salud y coste (LAB-65)

## Hallazgos en el código actual (verificado en `origin/main`)

### D1. Métricas HTTP y de dominio existentes hoy

Se inspeccionaron `shoplab-helpdesk` y los repositorios hermanos en `origin/main`:

| Servicio / Repo | Endpoint Prometheus | Métricas clave verificadas |
|---|---|---|
| `shoplab-gateway` | `/actuator/prometheus` (8080) | `http_server_requests_seconds_*`, `spring_cloud_gateway_requests_seconds_*` |
| `shoplab-chat-service` | `/actuator/prometheus` (8083) | `http_server_requests_seconds_*`, `chat_response_seconds_*`, `chat_first_token_seconds_*`, `chat_context_retrieval_seconds_*`, `chat_rerank_duration_seconds_*`, `chat_turns_total` |
| `shoplab-retrieval-service` | `/actuator/prometheus` (8082) | `http_server_requests_seconds_*`, `catalog_sync_duration_seconds_*`, `catalog_search_duration_seconds_*` |
| `shoplab-eval-service` | `/actuator/prometheus` (8084) | `http_server_requests_seconds_*` |
| `shoplab-catalog-service` | `/actuator/prometheus` (8085) | `http_server_requests_seconds_*` |
| `shoplab-ingest` | `/metrics` (8000) | `ingest_requests_total{outcome}`, `ingest_duration_seconds_*` |
| `shoplab-ml-service` | `/metrics` (no scrapeado aún en `prometheus.yml`) | Métricas Prometheus FastAPI |
| `shoplab-rerank-service` | `/metrics` (no scrapeado aún en `prometheus.yml`) | `rerank_request_duration_seconds_*`, `rerank_service_errors_total` |

Todos los servicios Java exponen la etiqueta `application` (configurada en `LAB-102`).

### D2. Estado de Kafka y lag de consumidores (Aplazado a F4)

- **Resultado de la auditoría**: No existe Kafka en ningún repositorio.
  - `shoplab-helpdesk/infra/docker-compose.yml` línea 26: `# kafka reservado, sin servicios todavia (F4).`
  - `shoplab-helpdesk/README.md`: perfil `kafka` reservado para F4.
  - Ninguno de los servicios (`gateway`, `chat-service`, `retrieval-service`, `eval-service`, `catalog-service`, `ingest`, `ml-service`, `rerank-service`) tiene dependencias, productores ni consumidores Kafka (únicamente `ArchitectureTests` prohíbe `org.apache.kafka..` en el dominio).
  - `shoplab-infra` no tiene manifiestos de Kafka, Strimzi, Redpanda ni `kafka-exporter`.
- **Decisión**: El criterio «lag de consumidores Kafka» queda **aplazado a F4** y fuera del alcance de LAB-65. No se despliega Kafka/exporter ni se añaden paneles vacíos de `kafka_consumergroup_lag`.

### D3. Origen de tokens y coste por día (Verificación en `ghcr.io/berriai/litellm:1.110.2`)

- **Resultado de la auditoría**:
  - `shoplab-chat-service` registra `TokenUsage` y lo envía a **Langfuse por OTLP**, pero `MicrometerChatMetrics` **no** exporta contadores de tokens ni de coste a Prometheus.
  - `litellm` (`ghcr.io/berriai/litellm:1.110.2` en compose; `v1.109.1` en `shoplab-infra`) centraliza el 100 % de las llamadas a chat y embeddings (`chat-service`, `retrieval-service`, `eval-service`, `ingest`) y ya tiene configurados los precios de referencia (`input_cost_per_token`, `output_cost_per_token`) en `infra/litellm/config.yaml`.
  - Actualmente `infra/litellm/config.yaml` solo tiene `callbacks: shoplab_callbacks.shoplab_logger` (que escribe JSON a stdout). No tiene habilitado el callback `prometheus` de LiteLLM, ni `prometheus.yml` ni `shoplab-infra` recogen `litellm:4000/metrics`.
- **Evidencia verificada en el contenedor `ghcr.io/berriai/litellm:1.110.2` (`ef798594ca3d`)**:
  - **Sin licencia enterprise**: Inspeccionado `/app/.venv/lib/python3.13/site-packages/litellm/integrations/prometheus.py` dentro de `ghcr.io/berriai/litellm:1.110.2`, no existe ningún bloqueo ni validación de licencia enterprise/premium para exportar métricas Prometheus (la única referencia a `premium` es el comentario en la línea 520: `# Always initialize label_filters, even for non-premium users`).
  - **Métricas exactas expuestas por `PrometheusLogger`**:
    - `litellm_proxy_total_requests_metric` (Counter)
    - `litellm_proxy_failed_requests_metric` (Counter)
    - `litellm_request_total_latency_metric` (Histogram)
    - `litellm_llm_api_latency_metric` (Histogram)
    - `litellm_llm_api_time_to_first_token_metric` (Histogram)
    - `litellm_spend_metric` (Counter — gasto USD calculado con `input_cost_per_token` / `output_cost_per_token` de `infra/litellm/config.yaml`)
    - `litellm_total_tokens_metric` (Counter)
    - `litellm_input_tokens_metric` (Counter)
    - `litellm_output_tokens_metric` (Counter)
  - **Autenticación de `/metrics`**: Inspeccionado `/app/.venv/lib/python3.13/site-packages/litellm/proxy/middleware/prometheus_auth_middleware.py`, por defecto LiteLLM exige autenticación en `/metrics` salvo que se configure explícitamente en `infra/litellm/config.yaml`:
    ```yaml
    litellm_settings:
      require_auth_for_metrics_endpoint: false
    ```
    Al no estar `/metrics` publicado por el Ingress, desactivar la auth en `/metrics` permite que Prometheus (compose y `ServiceMonitor` en k8s) recoja las métricas sin token Bearer.
- **Decisión**: Habilitar el callback `prometheus` y `require_auth_for_metrics_endpoint: false` en `infra/litellm/config.yaml` (manteniendo `shoplab_callbacks.shoplab_logger`), añadir el job `litellm` en `infra/observability/prometheus/prometheus.yml` y añadir `k8s/base/litellm/servicemonitor.yaml` en `shoplab-infra`.

### D4. Separación respecto a LAB-134 y LAB-97

- **LAB-134** (en paralelo): añade un panel de pool R2DBC al dashboard base de LAB-102 (`http.json` / `jvm.json`). LAB-65 **no** modifica `http.json`, `jvm.json` ni `pods.json` para evitar conflictos.
- **LAB-97** (posterior): define SLOs, alertas de burn-rate y pruebas de carga con k6. LAB-65 **no** añade reglas en `k8s/base/alerts/prometheusrule.yaml` ni scripts k6.
