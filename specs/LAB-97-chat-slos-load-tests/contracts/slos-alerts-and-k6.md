# Contracts: SLOs, alertas, dashboard y suite k6 del chat (LAB-97)

## 1. Dashboard `ShopLab · Chat SLOs` (`shoplab-helpdesk`)

### 1.1 Reglas obligatorias de `infra/observability/dashboards/chat-slos.json`

Debe pasar `bash infra/observability/check-dashboards.sh`:

1. `"uid": "shoplab-chat-slos"`, `"title": "ShopLab · Chat SLOs"`.
2. Variable `datasource` (`type: "datasource"`, `query: "prometheus"`) en `templating.list`.
3. Ningún panel ni target fija `datasource.uid` literal: siempre `"uid": "${datasource}"`.
4. `editable: false`, `schemaVersion: 41`, `tags: ["shoplab"]`, `refresh: "30s"`, `time: { "from": "now-1h", "to": "now" }`.
5. Paneles y consultas exactas definidas en `data-model.md` §2.
6. No modificar `http.json`, `jvm.json`, `pods.json`, `health.json` ni `llm-cost.json`.

### 1.2 Registro en `infra/observability/kustomization.yaml`

Añadir una sexta entrada a `configMapGenerator` (total: 6 `ConfigMap` con `grafana_dashboard: "1"`):

```yaml
  - name: shoplab-dashboard-chat-slos
    files:
      - dashboards/chat-slos.json
```

---

## 2. Alertas `PrometheusRule` y validación (`shoplab-infra`)

### 2.1 `shoplab-infra/k8s/base/alerts/chat-slos-prometheusrule.yaml`

Manifiesto independiente (sin modificar `k8s/base/alerts/prometheusrule.yaml` de `ServiceDown`), registrado en `k8s/base/alerts/kustomization.yaml`:

```yaml
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: chat-slos
  labels:
    app.kubernetes.io/name: chat-slos
spec:
  groups:
    - name: chat-slos
      rules:
        - alert: ChatFirstTokenLatencySLOBreach
          expr: |
            histogram_quantile(
              0.95,
              sum by (le) (rate(shoplab_chat_first_token_seconds_bucket{namespace="shoplab-dev"}[5m]))
            ) > 4
            and
            sum(increase(shoplab_chat_first_token_seconds_count{namespace="shoplab-dev"}[5m])) >= 5
          for: 5m
          labels:
            severity: warning
            slo: ttft_p95
            service: chat-service
          annotations:
            summary: El tiempo al primer token (p95) del chat supera el SLO
            description: >-
              El p95 del tiempo al primer token del chat en shoplab-dev lleva más de 5 minutos por encima de 4 s
              (valor actual: {{ $value | humanizeDuration }}). Revisa el dashboard «ShopLab · Chat SLOs» y el estado de Ollama/LiteLLM.

        - alert: ChatTurnLatencySLOBreach
          expr: |
            histogram_quantile(
              0.95,
              sum by (le) (rate(shoplab_chat_response_seconds_bucket{namespace="shoplab-dev", outcome="completed"}[5m]))
            ) > 20
            and
            sum(increase(shoplab_chat_response_seconds_count{namespace="shoplab-dev", outcome="completed"}[5m])) >= 5
          for: 5m
          labels:
            severity: warning
            slo: turn_latency_p95
            service: chat-service
          annotations:
            summary: La latencia por turno (p95) del chat supera el SLO
            description: >-
              El p95 de duración de turnos completados del chat en shoplab-dev lleva más de 5 minutos por encima de 20 s
              (valor actual: {{ $value | humanizeDuration }}). Revisa el dashboard «ShopLab · Chat SLOs» y la carga de Ollama.

        - alert: ChatErrorRateSLOBreach
          expr: |
            (
              sum(rate(shoplab_chat_response_seconds_count{namespace="shoplab-dev", outcome="error"}[5m]))
              /
              (sum(rate(shoplab_chat_response_seconds_count{namespace="shoplab-dev", outcome!="cancelled"}[5m])) > 0)
            ) > 0.02
            and
            sum(increase(shoplab_chat_response_seconds_count{namespace="shoplab-dev", outcome!="cancelled"}[5m])) >= 5
          for: 5m
          labels:
            severity: critical
            slo: error_rate
            service: chat-service
          annotations:
            summary: La tasa de error del chat supera el SLO del 2 %
            description: >-
              La tasa de error de turnos del chat en shoplab-dev supera el 2 % desde hace más de 5 minutos
              (valor actual: {{ $value | humanizePercentage }}). Revisa «ShopLab · Chat SLOs», los logs de chat-service y LiteLLM.

        - alert: ChatCostPerConversationSLOBreach
          expr: |
            (
              3 * (
                sum(increase(litellm_spend_metric_total{namespace="shoplab-dev", api_key_alias=~"chat-.*"}[15m]))
                /
                (sum(increase(shoplab_chat_turns_total{namespace="shoplab-dev"}[15m])) > 0)
              )
            ) > 0.005
            and
            sum(increase(shoplab_chat_turns_total{namespace="shoplab-dev"}[15m])) >= 5
          for: 10m
          labels:
            severity: warning
            slo: cost_per_conversation
            service: chat-service
          annotations:
            summary: El coste de referencia por conversación del chat supera el SLO
            description: >-
              El coste medio estimado por conversación de 3 turnos en shoplab-dev supera $0.005 USD desde hace más de 10 minutos
              (valor actual: ${{ printf "%.5f" $value }} USD). Revisa «ShopLab · Chat SLOs» y «ShopLab · LLM & Cost».
```

> **Calibración (`A comprobar`) y techo de histograma**: si la medición real de capacidad en hardware local exige ajustar los umbrales de `4` s (TTFT) o `20` s (latencia por turno), se actualiza el número junto con `chat-slos.json`, `rules-tests/chat-slos.test.yaml` y `docs/capacidad-chat.md`. Por defecto Micrometer publica cubos finitos solo hasta `30 s` (`le="30.0"`), por lo que el umbral de Prometheus no puede superar `28–30 s` sin tocar `shoplab-chat-service`.

### 2.2 `shoplab-infra/k8s/base/alerts/kustomization.yaml`

```yaml
apiVersion: kustomize.config.k8s.io/v1beta1
kind: Kustomization
resources:
  - prometheusrule.yaml
  - chat-slos-prometheusrule.yaml
```

### 2.3 Actualización de `shoplab-infra/scripts/prom-rules.sh`

Sustituir la extracción de una sola `PrometheusRule` por una fusión compatible con `yq` `4.53.6` (`versions.env`):

```bash
yq eval 'select(.kind == "PrometheusRule") | .spec' "$rendered" \
  | yq eval-all '. as $item ireduce ({}; . *+ $item)' - > "$tmp/rules.yaml"
[ -s "$tmp/rules.yaml" ] && [ "$(yq eval '.groups | length' "$tmp/rules.yaml")" -gt 0 ] \
  || die "el overlay dev no contiene ninguna PrometheusRule"
```

### 2.4 Pruebas obligatorias en `shoplab-infra/rules-tests/chat-slos.test.yaml`

Mínimo de casos verificados con `promtool test rules` (`evaluation_interval: 30s`):

1. `TTFT p95 > 4s` sostenido con `>= 5` muestras → dispara `ChatFirstTokenLatencySLOBreach` tras `for: 5m`; pico `< 5m` no dispara; `< 5` muestras no dispara.
2. `Latencia p95 por turno > 20s` sostenido (`outcome="completed"`, `>= 5` muestras) → dispara `ChatTurnLatencySLOBreach` tras `for: 5m`; turnos sanos no disparan.
3. `Tasa de error > 2 %` sostenida (`>= 5` muestras no canceladas) → dispara `ChatErrorRateSLOBreach` (`severity: critical`) tras `for: 5m`; cancelaciones (`outcome="cancelled"`) sin errores no disparan; tasa `<= 2 %` no dispara.
4. `Coste por conversación (N=3) > $0.005 USD` sostenido (`api_key_alias="chat-dev"`, `>= 5` turnos en `15m`) → dispara `ChatCostPerConversationSLOBreach` tras `for: 10m`.
5. **Aislamiento de indexación/seed**: incremento elevado en `litellm_spend_metric_total{api_key_alias="retrieval-dev"}` con gasto de `chat-dev` normal → **NO** dispara `ChatCostPerConversationSLOBreach`.
6. **Clúster en reposo (0 muestras)** → 0 alertas disparadas.

---

## 3. Suite de pruebas de carga k6 y ejecución (`shoplab-helpdesk`)

### 3.1 Estructura de archivos

```text
shoplab-helpdesk/load-tests/
├── README.md
├── k6/
│   ├── chat-load.js
│   ├── prompts.json
│   └── lib/
│       └── sse.js
├── scripts/
│   ├── run-chat-load.sh
│   └── cleanup-load-turns.sh
└── results/
    ├── .gitkeep
    ├── runs/
    │   └── .gitkeep
    └── reference/
        └── .gitkeep
```

### 3.2 Contrato de `load-tests/k6/lib/sse.js`

Función pura `parseSseResponse(body)`:

- Recorre los bloques separados por `\n\n` (tolerando `\r\n`).
- Extrae eventos `sources`, `token`, `done` y `error` con su JSON `data:`.
- Devuelve `{ hasSources, tokenEvents, hasDone, doneFragments, turnId, hasError, errorCode, errorMessage }`.
- Un turno se considera **válido** si y solo si: `res.status === 200 && parsed.hasDone && !parsed.hasError && parsed.tokenEvents > 0`.

### 3.3 Perfiles de carga en `load-tests/k6/chat-load.js`

| Perfil (`LOAD_PROFILE`) | Objetivo | Concurrencia / Duración | `conversationId` | Pausa entre turnos |
|---|---|---|---|---|
| `smoke` | Verificar contrato SSE, conectividad y métricas en < 2 min | `1 VU`, `5` iteraciones (o `1m`) | Omitido (`stateless`) | `1s` |
| `baseline` | Medir comportamiento sostenido dentro de SLO | `2 VUs` constantes durante `5m` (`BASELINE_VUS`, `BASELINE_DURATION`) | Omitido (`stateless`) | `2s–4s` |
| `ramp` | Localizar el techo de concurrencia y punto de saturación en el hardware local (**A comprobar**) | Escalonado `1 → 2 → 4 → 6 VUs` (`2m` por escalón; tope configurable `MAX_VUS=6`) | Omitido (`stateless`) | `2s` |
| `multi-turn` | Ejercitar memoria conversacional y medir el coste de referencia por conversación de `N = 3` turnos | `2 VUs` constantes durante `5m`, cada iteración ejecuta una conversación completa de `3` turnos usando el UUID pre-generado en índice `exec.scenario.iterationInTest` del `SharedArray` leído de `CONVERSATION_IDS_FILE` (`/run/conversation-ids.txt` en Docker; la ruta de la carpeta de la corrida con `K6_RUNNER=local`) | Enviado (UUID v4 pre-generado por `run-chat-load.sh`) | `2s` entre turnos, `3s` entre conversaciones |

### 3.4 Disyuntores de seguridad (`thresholds` con `abortOnFail`) y evaluación de SLOs

- Timeout HTTP por petición k6: `65s` (ligeramente superior al `request-timeout: 60s` de `chat-service` para capturar el `503`/`event: error` del servidor antes de cortar en cliente).
- **Solo disyuntores en `options.thresholds`**: en k6 no existen thresholds «informativos» (cualquier umbral fallido hace salir a k6 con código `99`). Por tanto `options.thresholds` incluye **únicamente** los dos disyuntores de seguridad:
  - `chat_budget_exceeded_errors`: `['count == 0']` con `abortOnFail: true` (corte inmediato si aparece `429 SLHD_CHAT_00007`).
  - `chat_error_rate`: en `smoke` / `baseline` / `multi-turn`, `[{ threshold: 'rate < 0.25', abortOnFail: true, delayAbortEval: '60s' }]` (freno de seguridad para no colgar Ollama si el sistema está degradado); en `ramp`, `[{ threshold: 'rate < 0.50', abortOnFail: true, delayAbortEval: '90s' }]` para observar el inicio de la saturación sin colgar el host.
- **Evaluación de los 4 SLOs fuera de k6**: `run-chat-load.sh` evalúa los 4 objetivos (`chat_ttft_ms p(95) <= 4000`, `chat_turn_duration_ms p(95) <= 20000`, `chat_error_rate <= 0.02`, `cost_per_conversation <= 0.005 USD`) a partir de `k6-raw-summary.json` + delta de Prometheus y escribe `sloEvaluation` en `summary.json` y `report.md` sin interferir con el flujo de salida de k6 ni impedir la limpieza.

### 3.5 Comando de ejecución (`Makefile` + `load-tests/scripts/run-chat-load.sh`)

```bash
# Uso por defecto: perfil baseline contra el clúster local (`make up`)
make load-test

# Ejemplos
make load-test LOAD_PROFILE=smoke
make load-test LOAD_PROFILE=ramp MAX_VUS=6
make load-test LOAD_PROFILE=multi-turn LOAD_CLEANUP=1
make load-test LOAD_TARGET=compose LOAD_PROFILE=smoke   # coste solo si COMPOSE_PROFILES=observability make up-all
```

Variables configurables en `Makefile`:

- `LOAD_PROFILE ?= baseline` (`smoke`, `baseline`, `ramp`, `multi-turn`)
- `LOAD_TARGET ?= cluster` (`cluster` → `http://shoplab.localtest.me:8080`, `compose` → `http://localhost:8080` en host y `http://host.docker.internal:8080` dentro de Docker)
- `CHAT_BASE_URL` (sobrescribe la URL derivada de `LOAD_TARGET`; validada contra la lista permitida local `localhost`, `127.0.0.1`, `shoplab.localtest.me`, `host.docker.internal`)
- `ALLOW_REMOTE_TARGET ?= 0` (opt-in explícito para salir de la lista permitida local; si vale `1`, fuerza `LOAD_CLEANUP=0` con aviso)
- `PROMETHEUS_URL ?= http://localhost:9090`
- `PROM_SCRAPE_WAIT_SECONDS` (por defecto `65` en `cluster` —`2 × 30 s + 5 s`— y `35` en `compose` —`2 × 15 s + 5 s`—)
- `K6_IMAGE ?= grafana/k6:1.1.0` (versión fija línea 1.x; prohibido `:latest`)
- `K6_RUNNER ?= auto` (`docker`, `local` o `auto`: `docker` con `K6_IMAGE` si Docker responde; si no, el `k6` del PATH)
- `LOAD_CLEANUP ?= 1` (ejecuta `cleanup-load-turns.sh` vía `trap` tras `multi-turn`)
- `K6_MAX_CONVERSATIONS ?= 500` (tamaño del pool de UUIDs v4 pre-generados por `run-chat-load.sh` en `multi-turn`)

Secuencia obligatoria de `run-chat-load.sh`:

1. **Validación de objetivo y `trap` de limpieza**:
   - Comprueba que el host de `CHAT_BASE_URL` está en la lista permitida local (`localhost`, `127.0.0.1`, `shoplab.localtest.me`, `host.docker.internal`); si no, aborta salvo `ALLOW_REMOTE_TARGET=1` (en cuyo caso fuerza `LOAD_CLEANUP=0`).
   - Crea `load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/`.
   - En `multi-turn`, pre-genera `K6_MAX_CONVERSATIONS` UUIDs v4 canónicos en minúsculas en `<run-dir>/conversation-ids.txt` **antes** de lanzar k6 y registra `trap cleanup_on_exit EXIT INT TERM` para ejecutar `cleanup-load-turns.sh <run-dir>/conversation-ids.txt` si `LOAD_CLEANUP=1`, garantizando limpieza incluso ante `abortOnFail`, fallo o `Ctrl-C`.
2. **Pre-flight y calentamiento**:
   - Verifica `GET <PROMETHEUS_URL>/-/healthy` (obligatorio en `cluster`; en `compose`, sin Prometheus se avisa y el coste queda `valid=false`) y que en `cluster` los targets `up{job=~"gateway|chat-service|litellm"}` respondan `1` (el Ingress de `dev` enruta `/actuator/health` al frontend, no al gateway, por lo que no se usa `/actuator/health` en `cluster`; en `compose` sí comprueba `GET http://localhost:8080/actuator/health` y recuerda que Prometheus requiere `COMPOSE_PROFILES=observability make up-all`).
   - Ejecuta 1 petición de calentamiento a `POST <CHAT_BASE_URL>/api/chat` con una pregunta de política de `prompts.json` y **falla con mensaje claro** si no recibe `event: sources`, `event: token` y `event: done` (evita medir contra una base sin `make seed` o con Ollama caído).
   - **Espera `PROM_SCRAPE_WAIT_SECONDS`** (`65 s` en `cluster`, `35 s` en `compose`) para que el turno de calentamiento quede recogido por Prometheus antes del snapshot inicial.
3. **Snapshot inicial de Prometheus**:
   - Consulta instantánea de `sum(litellm_spend_metric_total{api_key_alias=~"chat-.*"})` y contadores de tokens (`input`, `output`, `total`). Si Prometheus devuelve vector vacío (serie aún inexistente), toma `0` y anota `initialSeriesAbsent: true`.
4. **Ejecución de k6 (capturando exit code sin cortar `set -e`)**:
   - En modo Docker:
     - Contra `cluster` (Windows/macOS con Docker Desktop): añade `--add-host=shoplab.localtest.me:host-gateway` y `--add-host=host.docker.internal:host-gateway`. En Linux nativo (donde `kubectl port-forward` escucha en `127.0.0.1`), usar `--network host` o `K6_RUNNER=local`.
     - Contra `compose`: traduce `http://localhost:8080` a `http://host.docker.internal:8080` dentro del contenedor (`--add-host=host.docker.internal:host-gateway`).
   - Monta `load-tests/k6` en solo lectura, `<run-dir>/conversation-ids.txt` en `/run/conversation-ids.txt:ro` (en `multi-turn`) y `<run-dir>` en `/results` para escribir `k6-raw-summary.json` vía `handleSummary` (`RESULTS_DIR` y `CONVERSATION_IDS_FILE` son variables, para que `K6_RUNNER=local` use rutas del host).
   - Ejecuta k6 capturando `k6_exit=0; docker run ... || k6_exit=$?` para que un aborto de disyuntor (`exit 99`) o señal no salte los pasos 5–6.
5. **Espera de scrape final, snapshot final y generación de informes**:
   - **Espera `PROM_SCRAPE_WAIT_SECONDS`** tras finalizar k6 para asegurar que todos los turnos finales fueron recogidos por Prometheus.
   - Toma `snapshot_after`. Si `spend_after < spend_before`, marca `cost.valid = false`, `cost.warning = "counter_reset_detected"`, `runTotalUsd = null` y `sloEvaluation.cost_per_conversation.pass = null`.
   - Genera `summary.json` (`data-model.md` §5) y `report.md` (incluyendo aviso explícito de que el delta de Prometheus abarca cualquier otro tráfico simultáneo de `chat-*`, y propagando estado `aborted: true` si `k6_exit == 99`).
6. **Cierre y limpieza garantizada**: el `trap` ejecuta `cleanup-load-turns.sh <run-dir>/conversation-ids.txt`, que valida cada UUID (`^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`) y ejecuta `DELETE FROM chat.conversation_turn WHERE conversation_id = ANY(...::uuid[])` contra la base `chat` del PostgreSQL local (`docker compose -f infra/docker-compose.yml exec -T postgres psql -U chat -d chat`; los UUID se generan con `python3 -c "import uuid"`; `chat.feedback` se borra en cascada por `ON DELETE CASCADE`, `V3__answer_feedback.sql`), sin tocar ninguna otra conversación.

---

## 4. Almacenamiento por ejecución y `.gitignore`

- Todas las corridas locales se guardan en `load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/` con `summary.json`, `k6-raw-summary.json`, `report.md` y (en `multi-turn`) `conversation-ids.txt`.
- `.gitignore` añade:
  ```gitignore
  # Resultados locales de pruebas de carga k6 (LAB-97); las corridas de referencia viven en load-tests/results/reference/
  load-tests/results/runs/*
  !load-tests/results/runs/.gitkeep
  ```
- Las corridas de referencia que respaldan `docs/capacidad-chat.md` se copian (sin `conversation-ids.txt` ni textos de prompts) a `load-tests/results/reference/<YYYY-MM-DD>-<profile>/` y se versionan en git.

---

## 5. Contrato del documento `docs/capacidad-chat.md`

Secciones obligatorias:

1. **SLOs del chat**: tabla formal con los 4 SLOs, fórmulas PromQL, SLIs en k6, umbrales iniciales (indicando cuáles nacieron `A comprobar`, su valor calibrado tras la medición y el techo de `30 s` de los histogramas por defecto de Micrometer), ventanas, severidad, matiz del denominador de coste (`small_talk`/`no_context` y turnos fallidos) y aclaración explícita de que Alertmanager no tiene receptores externos configurados en el laboratorio (las alertas se consultan en Prometheus, Alertmanager y Grafana Alerting).
2. **Entorno y metodología de medición**: hardware exacto (CPU, RAM, GPU/VRAM, memoria asignada a Docker, nodo Floci 8,8 GiB / 2 CPU), versiones de imágenes desplegadas, modelos (`llama3.2:3b`, `bge-m3`), modo de persistencia activo, espera de scrape de Prometheus (`PROM_SCRAPE_WAIT_SECONDS`), advertencia de tráfico simultáneo en el delta de coste y explicación de por qué se mide sin `conversationId` en `baseline`/`ramp` y con pre-generación + limpieza vía `trap` en `multi-turn`.
3. **Capacidad medida en hardware local**: tabla por perfil (`smoke`, `baseline`, `ramp` por escalón de VUs, `multi-turn`) trazable al `run-id` archivado en `load-tests/results/reference/`, indicando concurrencia máxima estable dentro de SLO, punto de saturación, TTFT p50/p95, latencia por turno p50/p95, tasa de error y coste de referencia por conversación.
4. **Qué cambiaría con GPU dedicada o con un modelo cloud**: tabla comparativa estructurada (Local CPU vs GPU dedicada local/VPS vs Modelo cloud vía `chat-cloud` en LiteLLM) cubriendo TTFT, latencia por turno, concurrencia simultánea, coste por conversación (USD real vs referencia), cuellos de botella que pasan a dominar (VRAM/batching, latencia de red, rate limits RPM/TPM, presupuesto diario) y cómo activar el modelo cloud sin cambiar código Java (aclarando que `LITELLM_CHAT_PRIMARY_MODEL` lleva el prefijo fijo `ollama_chat/` en `infra/litellm/config.yaml`, por lo que pasar a `chat-cloud` requiere configuración en `shoplab-infra`/compose: `CLOUD_PROVIDER_API_KEY`/`CLOUD_PROVIDER_MODEL` en LiteLLM más `SPRING_AI_OPENAI_CHAT_MODEL=chat-cloud` y `SHOPLAB_CHAT_GATEWAY_PRIMARY_MODEL=chat-cloud` en `chat-service`, o reescribir el despliegue `chat` en `config.yaml`).
5. **Frontera con LAB-141 y LAB-65**: aclaración explícita de que LAB-97 mide capacidad y SLOs extremo a extremo del chat (dominados por inferencia LLM) y que LAB-141 evaluará específicamente el impacto de la migración JDBC → R2DBC en `chat-service` y `retrieval-service`.
