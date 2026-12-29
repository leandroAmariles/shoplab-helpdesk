# Quickstart de Validación (LAB-141)

Comandos de Bash (Git Bash en Windows) desde la raíz de cada repositorio. La comprobación de entorno es `make up` funcionando sin pasadas extra (y `make up OPTIONAL_COMPONENTS=grafana` para inspeccionar Grafana y Grafana Alerting).

> **Regla de aislamiento y seguridad**: el benchmark corre exclusivamente en el stack aislado `shoplab-bench` (`infra/docker-compose.benchmark.yml`, PostgreSQL propio efímero en puerto aleatorio, sin Ollama). **Nunca** usa `pgdata`, los contenedores `shoplab-*` ni detiene el clúster del usuario. **Toda ejecución pesada (`chat-50`, `chat-200`, `hybrid-burst`, `index-while-search`, `ollama-sanity`) exige confirmación explícita (`ask`) al usuario antes de pasar `CONFIRM_HEAVY=1`.**

## 1. Validación estática en `shoplab-helpdesk`

```bash
# 7 dashboards válidos y 7 ConfigMaps etiquetados (sin tocar los 6 previos, incluido jvm.json)
bash infra/observability/check-dashboards.sh
kubectl kustomize infra/observability | grep -c '^kind: ConfigMap'        # 7
kubectl kustomize infra/observability | grep -c 'grafana_dashboard: "1"'   # 7
git diff --name-only origin/main -- \
  infra/observability/dashboards/http.json \
  infra/observability/dashboards/jvm.json \
  infra/observability/dashboards/pods.json \
  infra/observability/dashboards/health.json \
  infra/observability/dashboards/llm-cost.json \
  infra/observability/dashboards/chat-slos.json                            # salida vacía

# Compose aislado, scripts y pruebas unitarias deterministas del stub y del agregador (sin Docker ni Ollama)
docker compose -f infra/docker-compose.benchmark.yml config -q
for s in load-tests/scripts/*.sh; do bash -n "$s"; done
python3 -m json.tool load-tests/benchmark/embeddings-fixture.json > /dev/null
python3 -m unittest discover -s load-tests/stub -p 'test_*.py'
python3 -m unittest discover -s load-tests/scripts -p 'test_*.py'
```

## 2. Validación estática en `shoplab-infra`

```bash
# Desde ../shoplab-infra: kustomize, kubeconform, políticas y promtool (check + test rules)
make check
make prom-rules

# Confirmar que ServiceDown, chat-slos y los pins SHOPLAB_PERSISTENCE_MODE=jdbc siguen intactos
git diff --name-only origin/main -- \
  k8s/base/alerts/prometheusrule.yaml \
  k8s/base/alerts/chat-slos-prometheusrule.yaml \
  rules-tests/service-down.test.yaml \
  rules-tests/chat-slos.test.yaml                                          # salida vacía
```

## 3. Verificación ligera `smoke` del stack aislado y cierre de puntos `A comprobar`

No requiere carga pesada ni detener el entorno del usuario:

```bash
# Smoke en r2dbc y en jdbc (verifica aislamiento, stub, sources+token+done, threaddump y series reales)
make benchmark-r2dbc BENCH_SCENARIO=bench-smoke BENCH_MODE=r2dbc BENCH_KEEP_STACK=1

# Inspeccionar en vivo las series exactas r2dbc_pool_* (AC-1) y /actuator/threaddump (AC-2)
CHAT_PORT=$(docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml port bench-chat 8080 | cut -d: -f2)
RET_PORT=$(docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml port bench-retrieval 8080 | cut -d: -f2)
curl -fsS "http://127.0.0.1:$CHAT_PORT/actuator/prometheus" | grep -E '^(r2dbc_pool_|jvm_threads_live_threads)'
curl -fsS "http://127.0.0.1:$RET_PORT/actuator/prometheus"  | grep -E '^(r2dbc_pool_|jvm_threads_live_threads)'
curl -fsS "http://127.0.0.1:$CHAT_PORT/actuator/threaddump" | python3 -c "import json,sys; t=json.load(sys.stdin)['threads']; print('boundedElastic:', sum(1 for x in t if x['threadName'].startswith('boundedElastic-')))"

# Verificar SHOW max_connections y superuser_reserved_connections en el PostgreSQL del benchmark (AC-3)
docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml exec -T bench-postgres \
  psql -U shoplab -d shoplab -tAc "SHOW max_connections; SHOW superuser_reserved_connections;"

# Limpiar stack efímero y repetir smoke en jdbc para confirmar hikaricp_connections_* (AC-1)
docker compose -p shoplab-bench -f infra/docker-compose.benchmark.yml down -v
make benchmark-r2dbc BENCH_SCENARIO=bench-smoke BENCH_MODE=jdbc
```

## 4. Ejecución de la comparativa pesada (SOLO tras `ask` explícito al usuario)

> **STOP**: pedir confirmación explícita al usuario (`ask`) indicando la carga a lanzar y el margen de RAM libre antes de ejecutar cualquiera de los comandos siguientes con `CONFIRM_HEAVY=1`.

```bash
# Nivel 1 — Línea base JDBC (pool 10) y repetición R2DBC (pool 10), mismo corpus restaurado entre pasadas
for MODE in jdbc r2dbc; do
  make benchmark-r2dbc BENCH_SCENARIO=chat-50            BENCH_MODE="$MODE" CONFIRM_HEAVY=1
  make benchmark-r2dbc BENCH_SCENARIO=chat-200           BENCH_MODE="$MODE" CONFIRM_HEAVY=1
  make benchmark-r2dbc BENCH_SCENARIO=hybrid-burst       BENCH_MODE="$MODE" CONFIRM_HEAVY=1
  make benchmark-r2dbc BENCH_SCENARIO=index-while-search BENCH_MODE="$MODE" CONFIRM_HEAVY=1
done

# Si los datos muestran pendientes en R2DBC, barrido acotado de pool (p. ej. max-size 15 o 20)
# make benchmark-r2dbc BENCH_SCENARIO=hybrid-burst BENCH_MODE=r2dbc BENCH_R2DBC_POOL_MAX_SIZE=15 CONFIRM_HEAVY=1

# Generar comparativa agregada y evaluación automática de la puerta del 10 %
python3 load-tests/scripts/benchmark_report.py compare \
  --runs-dir load-tests/results/runs \
  --output-dir load-tests/results/reference/benchmark-jdbc-r2dbc
```

*(Nivel 2 opcional con Ollama real a `<= 6 VUs`, marcado `A comprobar`: ejecutar únicamente si el usuario aprueba explícitamente con `ask`.)*

## 5. Validación en `shoplab-service-template` (si cambia el tamaño del pool)

```bash
# Desde el worktree de shoplab-service-template
./mvnw -B -ntp verify
```

## 6. Verificación de entorno en `dev` (`make up`)

```bash
# Entorno funcionando sin pasadas extra (con Grafana para revisar el 7.º dashboard y las alertas)
make up OPTIONAL_COMPONENTS=grafana

# Confirmar max_connections del PostgreSQL de dev (AC-3)
kubectl -n shoplab-dev exec statefulset/postgres -- \
  sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -tAc "SHOW max_connections; SHOW superuser_reserved_connections;"'

# Confirmar carga de las 3 reglas del grupo r2dbc-pool en Prometheus (0 disparadas en reposo / modo jdbc)
curl -fsS http://localhost:9090/api/v1/rules \
  | python3 -c "import json,sys; g=[g for g in json.load(sys.stdin)['data']['groups'] if g['name']=='r2dbc-pool']; print([(r['name'], r['state']) for grp in g for r in grp['rules']])"

# Comprobar en Grafana (http://localhost:3000):
# - Dashboards -> «ShopLab · R2DBC Pool» carga sin errores.
# - Alerting -> Alert rules -> grupo `r2dbc-pool` con 3 reglas inactivas en reposo.
```
