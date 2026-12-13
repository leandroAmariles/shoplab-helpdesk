# Quickstart de Validación (LAB-65)

## 1. Validación estática en `shoplab-helpdesk`

```bash
# Validar sintaxis y reglas de Grafana en todos los dashboards
bash infra/observability/check-dashboards.sh

# Validar renderizado de ConfigMaps para Argo CD
kustomize build infra/observability >/dev/null

# Validar configuración de Docker Compose con perfil observability
docker compose -f infra/docker-compose.yml --profile observability config -q
```

## 2. Validación en vivo (Docker Compose)

```bash
# Levantar entorno base + observabilidad
docker compose -f infra/docker-compose.yml --profile observability up -d --wait

# Verificar que LiteLLM expone /metrics y Prometheus lo recoge en estado UP
curl -s http://localhost:4000/metrics | head -n 20
curl -s http://localhost:9090/api/v1/targets | jq '.data.activeTargets[] | select(.labels.job=="litellm") | .health'

# Abrir Grafana: http://localhost:3000 -> Dashboards -> ShopLab · Health / ShopLab · LLM & Cost
```

## 3. Validación en `shoplab-infra`

```bash
# Sincronizar config de LiteLLM y validar Kustomize, políticas y reglas Prometheus
bash scripts/sync-litellm-files.sh
make check

# Despliegue en clúster local (única comprobación de entorno)
make up
```
