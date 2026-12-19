# Data Model & Metrics Catalog: Paneles de salud y coste (LAB-65)

Columna **Probada**: «sí» si esa forma de consulta se ejecutó contra Prometheus `v3.16.0` y devolvió datos
(`research.md` D3 a D6); «no» si solo se derivó de ella.

## 1. Salud (`ShopLab · Health`)

| Panel | Expresión PromQL | Probada |
|---|---|---|
| Disponibilidad | `max by (job) (up{job=~"gateway\|chat-service\|retrieval-service\|eval-service\|catalog-service\|ingest\|litellm"})` | sí |
| p95 HTTP por servicio Java | `histogram_quantile(0.95, sum by (application, le) (rate(http_server_requests_seconds_bucket{uri!~"/actuator.*"}[5m])))` | sí |
| p95 por ruta del gateway | `histogram_quantile(0.95, sum by (routeId, le) (rate(spring_cloud_gateway_requests_seconds_bucket[5m])))` | sí |
| p95 de ingesta | `histogram_quantile(0.95, sum by (le) (rate(ingest_duration_seconds_bucket[5m])))` | sí |
| p95 de respuesta del chat | `histogram_quantile(0.95, sum by (le, outcome) (rate(shoplab_chat_response_seconds_bucket[5m])))` | no |
| p95 del primer token del chat | `histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_first_token_seconds_bucket[5m])))` | no |
| Errores 5xx por segundo | `sum by (application) (rate(http_server_requests_seconds_count{uri!~"/actuator.*",status=~"5.."}[5m]))` | no |
| Porcentaje de errores 5xx | ver 1.1 | sí |
| Errores de ingesta | `sum by (outcome) (rate(ingest_requests_total{outcome!="ok"}[5m]))` | sí |

### 1.1 Porcentaje de errores (unidad `percentunit`)

```promql
(
  sum by (application) (rate(http_server_requests_seconds_count{uri!~"/actuator.*",status=~"5.."}[5m]))
  or sum by (application) (rate(http_server_requests_seconds_count{uri!~"/actuator.*"}[5m])) * 0
)
/ (sum by (application) (rate(http_server_requests_seconds_count{uri!~"/actuator.*"}[5m])) > 0)
```

- El segundo término da `0` a los servicios sin 5xx. No usar `or vector(0)`: no tiene la etiqueta `application` y esos
  servicios desaparecen del resultado.
- El `> 0` del divisor evita `NaN` cuando no hubo peticiones.

## 2. Tokens y coste (`ShopLab · LLM & Cost`)

Fuente: `/metrics/` de `litellm`. Rango por defecto del dashboard: `now-24h`.

| Panel | Expresión PromQL | Probada |
|---|---|---|
| Tokens, últimas 24 h (total) | `sum(increase(litellm_total_tokens_metric_total[24h]))` | sí |
| Tokens de entrada / salida, 24 h por modelo | `sum by (requested_model) (increase(litellm_input_tokens_metric_total[24h]))` y `…output…` | sí |
| Tokens, 24 h por consumidor | `sum by (api_key_alias) (increase(litellm_total_tokens_metric_total[24h]))` | sí |
| Tokens por día (barras, `interval: 1d`) | `sum by (requested_model) (increase(litellm_total_tokens_metric_total[1d]))` | sí |
| Coste USD, últimas 24 h por modelo | `sum by (requested_model) (increase(litellm_spend_metric_total[24h]))` | sí |
| Coste USD, 24 h por consumidor | `sum by (api_key_alias) (increase(litellm_spend_metric_total[24h]))` | sí |
| Coste USD por día (barras, `interval: 1d`) | `sum by (requested_model) (increase(litellm_spend_metric_total[1d]))` | no |
| Tokens acumulados desde el arranque | `sum by (requested_model) (litellm_total_tokens_metric_total)` | sí |
| Coste acumulado desde el arranque | `sum by (requested_model) (litellm_spend_metric_total)` | no |
| Peticiones por segundo | `sum by (requested_model, status_code) (rate(litellm_proxy_total_requests_metric_total[5m]))` | sí |
| p95 del gateway de modelos | `histogram_quantile(0.95, sum by (model_group, le) (rate(litellm_request_total_latency_metric_bucket[5m])))` | sí |
| Errores | `sum by (requested_model, exception_status) (rate(litellm_proxy_failed_requests_metric_total[5m]))` | sí |
| Fallbacks desde el arranque | `sum by (requested_model, fallback_model) (litellm_deployment_successful_fallbacks_total)` | no |

Descripciones obligatorias en los paneles:

- **24 h y por día**: «En `dev` Prometheus guarda 6 h: este panel muestra como mucho las últimas 6 h. La primera petición
  de cada modelo y consumidor tras arrancar el gateway no se cuenta.»
- **Por día**: «Cada barra suma las 24 h anteriores a su marca (UTC). El día en curso puede no tener barra hasta que
  cierre: se ve en “últimas 24 h”.»
- **Acumulados**: «Vuelve a cero al reiniciar el gateway.»
- **Por modelo**: «El consumo atendido por el respaldo aparece como `chat-fallback`.»

## 3. Etiquetas disponibles de LiteLLM

| Etiqueta | Contenido | Dónde |
|---|---|---|
| `requested_model` | nombre lógico pedido (`chat`, `embeddings`, `judge`, `chat-fallback`, `other`) | contadores de tokens, gasto, peticiones |
| `model` | modelo del proveedor (`llama3.2:3b`) | tokens, gasto, latencia; no en `litellm_proxy_*` |
| `model_group` | grupo lógico del despliegue | histograma de latencia y métricas de despliegue |
| `api_key_alias` | consumidor (`chat-local`, `retrieval-dev`, …) | todas las de petición |
| `status_code`, `exception_status`, `exception_class` | resultado | peticiones y errores |

Las etiquetas excluidas y el porqué están en `research.md` D4.
