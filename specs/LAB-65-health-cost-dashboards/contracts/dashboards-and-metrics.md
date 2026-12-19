# Contracts: Dashboards, recogida de LiteLLM e histogramas (LAB-65)

## 1. Reglas de los dashboards (`infra/observability/dashboards/*.json`)

Todo dashboard nuevo debe pasar `bash infra/observability/check-dashboards.sh`:

1. `uid` y `title` únicos:
   - `health.json`: `"uid": "shoplab-health"`, `"title": "ShopLab · Health"`
   - `llm-cost.json`: `"uid": "shoplab-llm-cost"`, `"title": "ShopLab · LLM & Cost"`
2. Variable obligatoria en `templating.list`: `"name": "datasource"`, `"type": "datasource"`, `"query": "prometheus"`.
3. Ningún panel ni target fija un `datasource.uid` literal: siempre `"uid": "${datasource}"`.
4. `editable: false`, `schemaVersion: 41`, `tags: ["shoplab"]`.
5. `llm-cost.json`: `"timezone": "utc"`, para que las marcas de los paneles por día sean medianoches UTC.

Las consultas de cada panel son las de `data-model.md`.

## 2. Kustomization (`infra/observability/kustomization.yaml`)

Dos entradas nuevas en `configMapGenerator`, además de las tres de LAB-102:

```yaml
  - name: shoplab-dashboard-health
    files:
      - dashboards/health.json
  - name: shoplab-dashboard-llm-cost
    files:
      - dashboards/llm-cost.json
```

## 3. Gateway de modelos (`infra/litellm/config.yaml` y `infra/docker-compose.yml`)

```yaml
litellm_settings:
  callbacks: [shoplab_callbacks.shoplab_logger, prometheus]
  require_auth_for_metrics_endpoint: false
  prometheus_exclude_labels: [hashed_api_key, client_ip, user_agent, user, user_email, end_user, api_base, route]
  # el resto de claves de litellm_settings no cambia: turn_off_message_logging sigue en true
```

`general_settings.store_prompts_in_spend_logs` sigue en `false`.

```yaml
  litellm:
    ports:
      - "127.0.0.1:${LITELLM_PORT:-4000}:4000"
```

## 4. Recogida de LiteLLM

### Local (`infra/observability/prometheus/prometheus.yml`)

```yaml
  - job_name: litellm
    metrics_path: /metrics/
    static_configs:
      - targets: ["litellm:4000"]
```

### Clúster (`shoplab-infra/k8s/base/litellm/servicemonitor.yaml`)

```yaml
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: litellm
  labels:
    app.kubernetes.io/name: litellm
spec:
  selector:
    matchLabels:
      app.kubernetes.io/name: litellm
  endpoints:
    - port: http
      path: /metrics/
      interval: 30s
```

### Clúster (`shoplab-infra/k8s/base/litellm/networkpolicy.yaml`)

Un elemento más en `from` de `litellm-ingress` (los dos selectores en el mismo elemento: se cumplen ambos):

```yaml
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: monitoring
          podSelector:
            matchLabels:
              app.kubernetes.io/name: prometheus
```

## 5. Histogramas de latencia (`src/main/resources/application.yml`)

`shoplab-gateway`, bajo `management`:

```yaml
  metrics:
    tags:
      application: ${spring.application.name}
    distribution:
      percentiles-histogram:
        http.server.requests: true
        spring.cloud.gateway.requests: true
```

`shoplab-catalog-service`, bajo `management.metrics` (ya tiene `tags.application`):

```yaml
    distribution:
      percentiles-histogram:
        http.server.requests: true
```

Contrato observable en `/actuator/prometheus`:

| Servicio | Series que deben existir tras una petición |
|---|---|
| `gateway` | `http_server_requests_seconds_bucket`, `spring_cloud_gateway_requests_seconds_bucket`, etiqueta `application="gateway"` |
| `catalog-service` | `http_server_requests_seconds_bucket` |
