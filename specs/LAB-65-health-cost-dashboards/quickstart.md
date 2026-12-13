# Quickstart de Validación (LAB-65)

Los comandos son de Bash (Git Bash en Windows) y desde la raíz de cada repositorio.

## 1. Validación estática en `shoplab-helpdesk`

```bash
bash infra/observability/check-dashboards.sh
kubectl kustomize infra/observability | grep -c "^kind: ConfigMap"        # 5
docker compose -f infra/docker-compose.yml --profile observability config -q
(cd infra/litellm && uv run pytest)
```

## 2. Validación en vivo (Docker Compose)

`make up` de este repositorio levanta las aplicaciones en el clúster; la validación local usa compose directamente. Sin
`make forward` activo (publica los mismos puertos).

```bash
docker compose -f infra/docker-compose.yml --profile observability up -d --wait

# SC-002: todos los targets en UP
curl -s http://localhost:9090/api/v1/targets \
  | python -c "import json,sys;[print(t['labels']['job'],t['health']) for t in json.load(sys.stdin)['data']['activeTargets']]"

# SC-003: dos peticiones iguales separadas por 30 s (clave local de marcador)
embed() {
  curl -s -o /dev/null -w '%{http_code}\n' http://localhost:4000/v1/embeddings \
    -H 'Authorization: Bearer sk-shoplab-retrieval-local' -H 'Content-Type: application/json' \
    -d '{"model":"embeddings","input":"hola"}'
}
embed
# En Grafana (http://localhost:3000, ShopLab · LLM & Cost): los paneles acumulados ya muestran valores
sleep 30; embed
# Los paneles «últimas 24 h» muestran valores

# SC-004: serie por día (paso 1d) hasta la próxima medianoche UTC
end=$(( ($(date +%s) / 86400 + 1) * 86400 ))
curl -s -G http://localhost:9090/api/v1/query_range \
  --data-urlencode 'query=sum by (requested_model) (increase(litellm_total_tokens_metric_total[1d]))' \
  --data-urlencode "start=$(( end - 86400 ))" --data-urlencode "end=$end" --data-urlencode 'step=1d'

# SC-005: tráfico por el gateway durante más de 1 minuto y p95 en ShopLab · Health
for i in $(seq 1 20); do curl -s -o /dev/null http://localhost:8080/api/catalog/categories; sleep 5; done

# SC-006: ninguna etiqueta excluida (debe imprimir 0) y puerto solo en loopback
curl -s http://localhost:4000/metrics/ \
  | grep -cE '[{,](hashed_api_key|client_ip|user_agent|user|user_email|end_user|api_base|route)="'
curl -s -m 5 http://<IP-de-red-de-la-máquina>:4000/health/liveliness || echo "rechazada, correcto"
```

`/metrics` sin barra final responde con una redirección: usar `/metrics/`.

## 3. Validación en `shoplab-infra`

```bash
# Con shoplab-helpdesk en main actualizado junto a este repositorio
bash scripts/sync-litellm-files.sh
make check
```

## 4. Verificación en `dev` (tras fusionar)

```bash
make up OPTIONAL_COMPONENTS=grafana     # Grafana no se instala por defecto (LAB-150)
kubectl -n monitoring get pods -l app.kubernetes.io/name=prometheus
curl -s http://localhost:9090/api/v1/targets \
  | python -c "import json,sys;[print(t['health']) for t in json.load(sys.stdin)['data']['activeTargets'] if t['labels']['job']=='litellm']"
```

Hacer dos preguntas al chat separadas por más de 30 s y abrir los dos dashboards en http://localhost:3000. Se ven como
mucho las últimas 6 h.
