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

> **Nota**: El lag de consumidores Kafka (`kafka_consumergroup_lag`) queda aplazado a F4 y fuera del alcance de LAB-65.

## 2. Métricas de Tokens y Coste (`ShopLab · LLM & Cost`)

Fuente: `litellm` (`/metrics`, puerto `4000`), verificada en `ghcr.io/berriai/litellm:1.110.2` (`litellm/integrations/prometheus.py`).

| Panel | Métrica / Expresión PromQL | Ventana | Desglose |
|---|---|---|---|
| Tokens totales por día | `sum(increase(litellm_total_tokens_metric[24h]))` | 24 h | Global y por `model` / `model_group` |
| Tokens de entrada vs. salida por día | `sum by (model) (increase(litellm_input_tokens_metric[24h]))`, `sum by (model) (increase(litellm_output_tokens_metric[24h]))` | 24 h | Por `model` y consumidor (`user_api_key_alias`) |
| Coste de referencia por día (USD) | `sum by (model) (increase(litellm_spend_metric[24h]))` | 24 h | Total, por `model` y por consumidor |
| Tasa de peticiones al gateway | `sum by (model) (rate(litellm_proxy_total_requests_metric[5m]))` | 5 m | Por `model` y código de estado |
| Latencia p95 del gateway LLM | `histogram_quantile(0.95, sum by (model, le) (rate(litellm_request_total_latency_metric_bucket[5m])))` | 5 m | Por `model` |
| Errores del gateway | `sum by (model) (rate(litellm_proxy_failed_requests_metric[5m]))` | 5 m | Por `model` |
