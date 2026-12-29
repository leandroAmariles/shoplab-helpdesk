# Quickstart de Validación (LAB-97)

Comandos de Bash (Git Bash en Windows) desde la raíz de cada repositorio. La comprobación de entorno es `make up` funcionando (con `OPTIONAL_COMPONENTS=grafana` para inspeccionar el dashboard y Grafana Alerting).

## 1. Validación estática en `shoplab-helpdesk`

```bash
# Dashboards (6 válidos y 6 ConfigMaps etiquetados)
bash infra/observability/check-dashboards.sh
kubectl kustomize infra/observability | grep -c '^kind: ConfigMap'        # 6
kubectl kustomize infra/observability | grep -c 'grafana_dashboard: "1"'   # 6

# Integridad de los scripts y corpus de k6 (sin ejecutar contra LLM)
python3 -m json.tool load-tests/k6/prompts.json > /dev/null
bash -n load-tests/scripts/run-chat-load.sh
bash -n load-tests/scripts/cleanup-load-turns.sh

# Comprobar que los 5 dashboards previos no cambiaron
git diff --name-only main -- infra/observability/dashboards/http.json \
  infra/observability/dashboards/jvm.json \
  infra/observability/dashboards/pods.json \
  infra/observability/dashboards/health.json \
  infra/observability/dashboards/llm-cost.json                              # salida vacía
```

## 2. Validación estática en `shoplab-infra`

```bash
# Desde ../shoplab-infra: kustomize, kubeconform, políticas y promtool (check + test rules)
make check

# Confirmar explícitamente que ServiceDown no cambió y que las dos suites de promtool pasan
git diff --name-only main -- k8s/base/alerts/prometheusrule.yaml rules-tests/service-down.test.yaml   # salida vacía
make prom-rules
```

## 3. Validación en vivo en el clúster local (`dev`)

Con `make up OPTIONAL_COMPONENTS=grafana` funcionando y los datos sembrados (`make seed`, solo si el entorno es nuevo):

```bash
# 3.1 Confirmar que las 4 reglas del grupo chat-slos están cargadas en Prometheus y ninguna está disparada en reposo
curl -fsS http://localhost:9090/api/v1/rules \
  | python3 -c "import json,sys; g=[g for g in json.load(sys.stdin)['data']['groups'] if g['name']=='chat-slos']; print([(r['name'], r['state']) for grp in g for r in grp['rules']])"

# 3.2 Abrir Grafana en http://localhost:3000 (admin / admin)
# - Dashboards -> «ShopLab · Chat SLOs» carga sin errores.
# - Alerting -> Alert rules -> muestra el grupo `chat-slos` con las 4 reglas inactivas en reposo.
```

## 4. Ejecutar pruebas de carga k6 y verificar resultados por ejecución

```bash
# 4.1 Humo rápido (stateless: 0 filas escritas en chat.conversation_turn; incluye espera de scrape de Prometheus)
make load-test LOAD_PROFILE=smoke

# Comprobar la carpeta generada de esta ejecución
ls -la load-tests/results/runs/ | tail -n 5
# Debe contener summary.json, k6-raw-summary.json y report.md (con cost.valid=true y runTotalUsd > 0)

# 4.2 Línea base sostenida (stateless, 2 VUs x 5 min)
make load-test LOAD_PROFILE=baseline

# 4.3 Rampa escalonada para medir capacidad y punto de saturación (A comprobar en tu hardware)
make load-test LOAD_PROFILE=ramp MAX_VUS=6

# 4.4 Escenario multi-turno (N = 3 turnos/conversación) con pre-generación de UUIDs y limpieza automática vía trap
BEFORE=$(docker compose -f infra/docker-compose.yml exec -T postgres psql -U chat -d chat -tAc "SELECT count(*) FROM chat.conversation_turn;")
make load-test LOAD_PROFILE=multi-turn LOAD_CLEANUP=1
AFTER=$(docker compose -f infra/docker-compose.yml exec -T postgres psql -U chat -d chat -tAc "SELECT count(*) FROM chat.conversation_turn;")
echo "Filas antes=$BEFORE, despues=$AFTER (deben coincidir)"
```

> **Nota sobre `LOAD_TARGET=compose` y Linux nativo**: `make up-all` no levanta Prometheus (para medir coste: `COMPOSE_PROFILES=observability make up-all`) y en compose no existen alertas `PrometheusRule`. En Linux nativo contra `cluster`, `kubectl port-forward` escucha en `127.0.0.1` y un contenedor con `host-gateway` no lo alcanza: usar `K6_RUNNER=local` o `--network host`.

## 5. Verificar el disparo reproducible de alerta SLO en `dev` (sin interferir con Argo CD `selfHeal`)

`make load-test` bloquea la terminal: para ver `pending` hay que consultar desde una segunda. En hardware lento alguna regla
real puede estar `pending` o `firing` tras el `baseline`; eso es un dato de calibración, no un fallo de la prueba.

Las Application de `dev` tienen `selfHeal: true`, por lo que detener `litellm` o editar `PrometheusRule/chat-slos` se revertiría automáticamente. La verificación en vivo aplica una **`PrometheusRule` temporal independiente** (`chat-slos-smoke-test`, no gestionada por Argo CD, que Prometheus recoge automáticamente porque `ruleSelectorNilUsesHelmValues: false`), reutilizando exactamente la consulta PromQL de `ChatTurnLatencySLOBreach` con umbral bajo (`> 0.01`) y `for: 1m`:

```bash
# 5.1 Aplicar regla temporal no gestionada por Argo CD
kubectl -n monitoring apply -f - <<'EOF'
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: chat-slos-smoke-test
spec:
  groups:
    - name: chat-slos-smoke-test
      rules:
        - alert: ChatLatencySLOSmokeTest
          expr: |
            histogram_quantile(
              0.95,
              sum by (le) (rate(shoplab_chat_response_seconds_bucket{namespace="shoplab-dev", outcome="completed"}[5m]))
            ) > 0.01
            and
            sum(increase(shoplab_chat_response_seconds_count{namespace="shoplab-dev", outcome="completed"}[5m])) >= 5
          for: 1m
          labels:
            severity: warning
            slo: turn_latency_p95
            service: chat-service
          annotations:
            summary: Prueba controlada de disparo de alerta SLO del chat
            description: Regla temporal de validación LAB-97; eliminar al terminar.
EOF

# 5.2 Generar tráfico sano (>= 5 turnos) sin disparar abortOnFail
make load-test LOAD_PROFILE=baseline BASELINE_DURATION=2m

# 5.3 Confirmar transición a firing en Prometheus, Alertmanager y Grafana Alerting (http://localhost:3000/alerting/list)
curl -fsS http://localhost:9090/api/v1/alerts | python3 -c "import json,sys; print([a for a in json.load(sys.stdin)['data']['alerts'] if a['labels'].get('alertname')=='ChatLatencySLOSmokeTest'])"
curl -fsS http://localhost:9093/api/v2/alerts | python3 -c "import json,sys; print([a['labels']['alertname'] for a in json.load(sys.stdin)])"

# 5.4 Retirar siempre la regla temporal al terminar y comprobar que las 4 reglas reales siguen inactivas
kubectl -n monitoring delete prometheusrule chat-slos-smoke-test
curl -fsS http://localhost:9090/api/v1/rules \
  | python3 -c "import json,sys; print([(r['name'], r['state']) for g in json.load(sys.stdin)['data']['groups'] if g['name']=='chat-slos' for r in g['rules']])"
```

Comprobación opcional de coste por `conversation_id` en logs de LiteLLM (contrastando con `summary.json` en una corrida `multi-turn`, usando uno de los UUIDs pre-generados de `conversation-ids.txt`):

```bash
CONV_ID="$(head -n 1 load-tests/results/runs/<run-id>/conversation-ids.txt)"
kubectl -n shoplab-dev logs deploy/litellm \
  | jq -s --arg c "$CONV_ID" '
      map(select(.event=="llm_request" and .conversation_id==$c))
      | { turns: length,
          prompt_tokens: (map(.prompt_tokens // 0) | add),
          completion_tokens: (map(.completion_tokens // 0) | add),
          cost_usd: (map(.cost_usd // 0) | add) }'
```

## 6. Archivar corrida de referencia y cerrar `docs/capacidad-chat.md`

```bash
# Copiar solo los artefactos agregados (sin conversation-ids.txt) de las corridas medidas
mkdir -p load-tests/results/reference/<YYYY-MM-DD>-baseline
cp load-tests/results/runs/<run-id>/{summary.json,k6-raw-summary.json,report.md} \
  load-tests/results/reference/<YYYY-MM-DD>-baseline/
```

Actualizar `docs/capacidad-chat.md` con los valores medidos, recalibrar los umbrales inicialmente marcados `A comprobar` si procede y verificar que `git status` no incluye `load-tests/results/runs/*`.
