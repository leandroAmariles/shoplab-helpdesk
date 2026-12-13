# Data Model & Metrics Catalog: Paneles de salud y coste (LAB-65)

## 1. Métricas de Salud (`ShopLab · Health`)

| Panel | Métrica Prometheus | Etiquetas clave | Expresión PromQL base |
|---|---|---|---|
| Disponibilidad por servicio | `up` | `job`, `instance` | `max by (job) (up{job=~"gateway\|chat-service\|retrieval-service\|eval-service\|catalog-service\|ingest\|litellm"})` |
| Latencia p95 HTTP (servicios Java) | `http_server_requests_seconds_bucket` | `application`, `le` | `histogram_quantile(0.95, sum by (application, le) (rate(http_server_requests_seconds_bucket[5m])))` |
| Latencia p95 Gateway | `spring_cloud_gateway_requests_seconds_bucket` | `routeId`, `le` | `histogram_quantile(0.95, sum by (routeId, le) (rate(spring_cloud_gateway_requests_seconds_bucket[5m])))` |
| Latencia p95 Ingesta (Python) | `ingest_duration_seconds_bucket` | `le` | `histogram_quantile(0.95, sum by (le) (rate(ingest_duration_seconds_bucket[5m])))` |
| Tasa de errores 5xx (%) | `http_server_requests_seconds_count` | `application`, `status` | `(sum by (application) (rate(http_server_requests_seconds_count{status=~"5.."}[5m])) or vector(0)) / sum by (application) (rate(http_server_requests_seconds_count[5m]))` |
| Errores de Ingesta | `ingest_requests_total` | `outcome` | `sum by (outcome) (rate(ingest_requests_total{outcome!="ok"}[5m]))` |
| Latencia p95 Chat (respuesta y primer token) | `chat_response_seconds_bucket`, `chat_first_token_seconds_bucket` | `outcome`, `le` | `histogram_quantile(0.95, sum by (le) (rate(chat_response_seconds_bucket[5m])))` |
| Lag de consumidores Kafka (preparado F4) | `kafka_consumergroup_lag` | `consumergroup`, `topic` | `max by (consumergroup, topic) (kafka_consumergroup_lag)` |

## 2. Métricas de Tokens y Coste (`ShopLab · LLM & Cost`)

Fuente: `litellm` (`/metrics`, puerto `4000`).

> **Nota**: Confirmar nombres exactos de métricas contra `ghcr.io/berriai/litellm:1.110.2` al activar el callback `prometheus` en `infra/litellm/config.yaml` (fase de implementación).

| Panel | Concepto | Ventana | Desglose |
|---|---|---|---|
| Tokens totales por día | Suma de tokens de entrada + salida (`increase(...[24h])`) | 24 h | Global y por `model` / `model_group` |
| Tokens de entrada vs. salida por día | `increase(litellm_input_tokens_metric[24h])`, `increase(litellm_output_tokens_metric[24h])` | 24 h | Por `model` y `user_api_key_alias` (consumidor) |
| Coste de referencia por día (USD) | `increase(litellm_spend_metric[24h])` | 24 h | Total, por `model` y por consumidor |
| Tasa de peticiones al gateway | `rate(litellm_proxy_total_requests_metric[5m])` | 5 m | Por `model` y `status_code` |
| Latencia p95 del gateway LLM | `histogram_quantile(0.95, ...)` sobre el histograma de latencia de LiteLLM | 5 m | Por `model` |
| Errores y fallbacks del gateway | Contadores de peticiones fallidas (`status_code=~"4..\|5.."` / `litellm_proxy_failed_requests_metric`) | 5 m | Por `model` y código |
