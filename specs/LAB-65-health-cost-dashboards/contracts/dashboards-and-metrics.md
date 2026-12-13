# Contracts: Dashboards y Scrape de LiteLLM (LAB-65)

## 1. Reglas de los Dashboards (`infra/observability/dashboards/*.json`)

Todo dashboard nuevo debe pasar `bash infra/observability/check-dashboards.sh`:

1. `uid` único y no vacío:
   - `health.json`: `"uid": "shoplab-health"`, `"title": "ShopLab · Health"`
   - `llm-cost.json`: `"uid": "shoplab-llm-cost"`, `"title": "ShopLab · LLM & Cost"`
2. Variable `templating.list` obligatoria:
   - `"name": "datasource"`, `"type": "datasource"`, `"query": "prometheus"`
3. Ningún panel ni target puede fijar un `datasource.uid` literal: siempre `"uid": "${datasource}"`.
4. `editable: false`, `schemaVersion: 41`, `tags: ["shoplab"]`.

## 2. Kustomization (`infra/observability/kustomization.yaml`)

Se añaden dos entradas a `configMapGenerator` (manteniendo los 3 existentes de LAB-102):

```yaml
  - name: shoplab-dashboard-health
    files:
      - dashboards/health.json
  - name: shoplab-dashboard-llm-cost
    files:
      - dashboards/llm-cost.json
```

## 3. Scrape de LiteLLM en Prometheus

### Local (`shoplab-helpdesk/infra/observability/prometheus/prometheus.yml`)

```yaml
  - job_name: litellm
    metrics_path: /metrics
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
      path: /metrics
      interval: 30s
```

## 4. Callback de Prometheus en LiteLLM (`infra/litellm/config.yaml`)

En `litellm_settings`:
- Añadir `"prometheus"` a `callbacks` junto a `"shoplab_callbacks.shoplab_logger"` (formato lista YAML para conservar ambos callbacks).
- Añadir `require_auth_for_metrics_endpoint: false` para que Prometheus (compose y `ServiceMonitor` en k8s) pueda recoger `/metrics` sin token Bearer (`/metrics` no se publica en el Ingress).
- Mantener `turn_off_message_logging: true` y `store_prompts_in_spend_logs: false`.
