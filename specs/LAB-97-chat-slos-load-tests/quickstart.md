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
# 4.1 Humo rápido (< 2 min, stateless: 0 filas escritas en chat.conversation_turn)
make load-test LOAD_PROFILE=smoke

# Comprobar la carpeta generada de esta ejecución
ls -la load-tests/results/runs/ | tail -n 5
# Debe contener summary.json, k6-raw-summary.json y report.md

# 4.2 Línea base sostenida (stateless, 2 VUs x 5 min)
make load-test LOAD_PROFILE=baseline

# 4.3 Rampa escalonada para medir capacidad y punto de saturación (A comprobar en tu hardware)
make load-test LOAD_PROFILE=ramp MAX_VUS=6

# 4.4 Escenario multi-turno (N = 3 turnos/conversación) con limpieza automática de conversation_turn
BEFORE=$(docker compose -f infra/docker-compose.yml exec -T postgres psql -U chat -d chat -tAc "SELECT count(*) FROM chat.conversation_turn;")
make load-test LOAD_PROFILE=multi-turn LOAD_CLEANUP=1
AFTER=$(docker compose -f infra/docker-compose.yml exec -T postgres psql -U chat -d chat -tAc "SELECT count(*) FROM chat.conversation_turn;")
echo "Filas antes=$BEFORE, despues=$AFTER (deben coincidir)"
```

## 5. Verificar el disparo controlado de una alerta SLO en `dev`

Dos formas reproducibles sin modificar datos reales:

1. **Disparo por latencia o errores bajo saturación**: ejecutar `make load-test LOAD_PROFILE=ramp` superando la capacidad local de Ollama (o pausando temporalmente `litellm` / enviando un modelo inexistente durante la prueba controlada de tasa de error) y observar en `http://localhost:9090/alerts`, `http://localhost:9093` (Alertmanager) y `http://localhost:3000/alerting/list` (Grafana Alerting) cómo la alerta correspondiente pasa a `pending` y luego `firing`, y vuelve a `inactive` al restaurar el entorno.
2. **Comprobación de coste exacto por conversación en logs de LiteLLM** (para contrastar con `summary.json` en una corrida `multi-turn` con `LOAD_CLEANUP=0` temporal):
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
