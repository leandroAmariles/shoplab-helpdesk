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

### D2. Estado de Kafka y lag de consumidores

- **Resultado de la auditoría**: No existe Kafka en ningún repositorio.
  - `shoplab-helpdesk/infra/docker-compose.yml` línea 26: `# kafka reservado, sin servicios todavia (F4).`
  - `shoplab-helpdesk/README.md`: perfil `kafka` reservado para F4.
  - Ninguno de los servicios (`gateway`, `chat-service`, `retrieval-service`, `eval-service`, `catalog-service`, `ingest`, `ml-service`, `rerank-service`) tiene dependencias, productores ni consumidores Kafka (únicamente `ArchitectureTests` prohíbe `org.apache.kafka..` en el dominio).
  - `shoplab-infra` no tiene manifiestos de Kafka, Strimzi, Redpanda ni `kafka-exporter`.
- **Decisión**: No desplegar Kafka ni `kafka-exporter` en LAB-65 (pertenece a F4, principio YAGNI). Incluir en `ShopLab · Health` el panel «Lag de consumidores Kafka» usando la métrica estándar `kafka_consumergroup_lag` con descripción explícita de que permanecerá sin datos hasta F4.

### D3. Origen de tokens y coste por día

- **Resultado de la auditoría**:
  - `shoplab-chat-service` registra `TokenUsage` y lo envía a **Langfuse por OTLP**, pero `MicrometerChatMetrics` **no** exporta contadores de tokens ni de coste a Prometheus.
  - `litellm` (`ghcr.io/berriai/litellm:1.110.2` en compose; `v1.109.1` en `shoplab-infra`) centraliza el 100 % de las llamadas a chat y embeddings (`chat-service`, `retrieval-service`, `eval-service`, `ingest`) y ya tiene configurados los precios de referencia (`input_cost_per_token`, `output_cost_per_token`) en `infra/litellm/config.yaml`.
  - Actualmente `infra/litellm/config.yaml` solo tiene `callbacks: shoplab_callbacks.shoplab_logger` (que escribe JSON a stdout). No tiene habilitado el callback `prometheus` de LiteLLM, ni `prometheus.yml` ni `shoplab-infra` recogen `litellm:4000/metrics`.
- **Decisión**: Habilitar el callback `prometheus` en `infra/litellm/config.yaml` (manteniendo `shoplab_callbacks.shoplab_logger`), añadir el job `litellm` en `infra/observability/prometheus/prometheus.yml` y añadir `k8s/base/litellm/servicemonitor.yaml` en `shoplab-infra`.
  - *Nota de verificación al implementar*: confirmar contra `ghcr.io/berriai/litellm:1.110.2` los nombres exactos y etiquetas de las métricas en `http://localhost:4000/metrics` (en LiteLLM >= 1.x suelen ser `litellm_input_tokens_metric`, `litellm_output_tokens_metric`, `litellm_total_tokens_metric`, `litellm_spend_metric`, `litellm_proxy_total_requests_metric`, `litellm_request_total_latency_metric_bucket` o equivalentes de `litellm/proxy/hooks/prometheus.py`).

### D4. Separación respecto a LAB-134 y LAB-97

- **LAB-134** (en paralelo): añade un panel de pool R2DBC al dashboard base de LAB-102 (`http.json` / `jvm.json`). LAB-65 **no** modifica `http.json`, `jvm.json` ni `pods.json` para evitar conflictos.
- **LAB-97** (posterior): define SLOs, alertas de burn-rate y pruebas de carga con k6. LAB-65 **no** añade reglas en `k8s/base/alerts/prometheusrule.yaml` ni scripts k6.
