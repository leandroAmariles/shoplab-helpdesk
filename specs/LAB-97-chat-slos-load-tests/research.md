# Research: SLOs y pruebas de carga del chat (LAB-97)

Comprobaciones realizadas el 2026-12-29 leyendo `origin/main` de `shoplab-helpdesk`, `shoplab-infra` y `shoplab-chat-service`, junto con la evidencia de `specs/LAB-65-health-cost-dashboards/`.

## D1. Inventario de métricas ya disponibles (LAB-65 + `chat-service`)

No hace falta instrumentar código nuevo: todas las métricas necesarias para los cuatro SLOs del chat ya existen en Prometheus tras LAB-65.

| Fuente | Métrica Prometheus | Etiquetas relevantes | Uso en LAB-97 | Evidencia en código |
|---|---|---|---|---|
| `shoplab-chat-service` | `shoplab_chat_first_token_seconds_bucket` / `_count` | `namespace`, `application="chat-service"`, `le` | SLI de **TTFT p95** (mide recuperación + tiempo hasta el primer token del modelo; excluye `small_talk` y respuestas `fixed-message` sin contexto) | `MicrometerChatMetrics.java` L35–38; `StreamChatUseCase.java` L199–203 |
| `shoplab-chat-service` | `shoplab_chat_response_seconds_bucket` / `_count` | `namespace`, `application="chat-service"`, `outcome` (`completed`, `error`, `cancelled`), `le` | SLI de **latencia p95 por turno** (`outcome="completed"`) y SLI de **tasa de error** (`outcome="error"` sobre `outcome!="cancelled"`) | `MicrometerChatMetrics.java` L56–63; `StreamChatUseCase.java` L127–131 |
| `shoplab-chat-service` | `shoplab_chat_turns_total` | `namespace`, `application="chat-service"`, `kind` (`small_talk`, `with_context`, `no_context`) | Denominador del **coste medio de referencia por turno** (y volumen de turnos en dashboard) | `MicrometerChatMetrics.java` L66–72; `StreamChatUseCase.java` L172, L441 |
| `litellm` (LAB-65) | `litellm_spend_metric_total` | `namespace`, `api_key_alias` (`chat-dev`, `chat-local`, `retrieval-dev`, …), `requested_model` (`chat`, `chat-fallback`, `chat-cloud`, `embeddings`) | Numerador del **coste por conversación** en Prometheus y cálculo exacto del coste de cada corrida k6 | `specs/LAB-65-health-cost-dashboards/research.md` D3; `infra/litellm/config.yaml` |
| `shoplab-gateway` (LAB-65) | `spring_cloud_gateway_requests_seconds_bucket` / `_count` | `routeId="chat"`, `status`, `le` | Panel diagnóstico de apoyo en `ShopLab · Chat SLOs` (5xx y p95 de la ruta `chat` en el gateway, sin doble conteo en la alerta de tasa de error) | `specs/LAB-65-health-cost-dashboards/contracts/dashboards-and-metrics.md` §5 |

- **Hallazgo clave sobre tasa de error**: en `StreamChatUseCase.java` L112–131, los errores de validación `400` (`validate(command)`) salen antes del `onErrorResume` y no contaminan `outcome="error"`, mientras que los errores pre-stream (`503` modelo/recuperación/memoria, `429` presupuesto, `500`) **y** los errores a mitad del stream SSE (`event: error` sobre HTTP `200`) **sí** se registran en `shoplab_chat_response_seconds_count{outcome="error"}`. Usar `http_server_requests{status=~"5.."}` dejaría invisibles los errores mid-stream; por eso la métrica de dominio `shoplab_chat_response_seconds_count` es el SLI principal correcto.
- **Series perezosas y techo de 30 s en Micrometer**: `shoplab_chat_response_seconds_count{outcome="error"}` no existe hasta que ocurre el primer error. En alertas (`> umbral`) un vector vacío no dispara (correcto); en paneles de Grafana se usa `(… or vector(0))` condicionado al denominador `> 0` para mostrar `0 %` con tráfico sano. Además, `Timer.builder(...).publishPercentileHistogram()` sin `maximumExpectedValue` explícito fija un techo finito de **`30 s`** (`le="30.0"` antes de `+Inf`): cualquier umbral de Prometheus/Grafana por encima de `30 s` es inalcanzable sin tocar `shoplab-chat-service` (fuera de alcance). Por eso los umbrales visuales y de alerta de latencia se mantienen `<= 28 s`, mientras k6 mide latencias superiores en cliente sin techo.

## D2. Medición de TTFT y errores SSE con `grafana/k6` estándar

Verificado en `ChatController.java` L33–45 y `StreamChatUseCase.java` L185–212:

- `ChatController` devuelve `ResponseEntity<Flux<ServerSentEvent<Object>>>` con `Cache-Control: no-cache` y `X-Accel-Buffering: no`.
- En `StreamChatUseCase.events()`, el evento `sources` se retiene deliberadamente hasta el instante en que el modelo entrega su **primer fragmento** (`List.of(sources.get(), token)`), para que un fallo previo siga respondiendo error HTTP JSON en lugar de abrir un stream vacío.
- **Consecuencia para k6**: en el cliente HTTP estándar de `grafana/k6` (`http.post()`), `res.timings.waiting` (TTFB) coincide con la llegada del primer bloque SSE (`sources` + primer `token`), y `res.timings.duration` mide la duración completa del turno hasta `event: done`. Analizando `res.body` en un módulo ligero `load-tests/k6/lib/sse.js`, k6 distingue además:
  - turnos con contexto (`event: sources` presente) frente a `small_talk` o `no_context`, registrando `chat_ttft_ms` solo en turnos con contexto para mantener coherencia 1:1 con `shoplab_chat_first_token_seconds`;
  - errores mid-stream (`event: error` o ausencia de `event: done` con HTTP `200`).
- **Alternativa descartada**: compilar una imagen personalizada `xk6-sse`. Añade mantenimiento de Dockerfile/Go sin beneficio real para `POST /api/chat`.

## D3. Coste por conversación en Prometheus sin romper ADR-0042 ni tocar `shoplab-chat-service` (decidido por el coordinador)

- **Restricción**: ADR-0042 excluye etiquetas de alta cardinalidad y de identificación del llamante en `/metrics/` de LiteLLM (no existe `conversation_id` en Prometheus). `chat-service` publica `shoplab_chat_turns_total`, no un contador de conversaciones distintas.
- **Decisión**:
  1. En **Prometheus, dashboard y alerta**: coste medio de referencia por conversación de `N` turnos (`N = 3` por defecto, documentado y configurable en la regla/panel, alineado con el escenario `multi-turn` de k6: pregunta inicial + 2 seguimientos):
     `3 * (sum(increase(litellm_spend_metric_total{namespace="shoplab-dev", api_key_alias=~"chat-.*"}[15m])) / sum(increase(shoplab_chat_turns_total{namespace="shoplab-dev"}[15m])))`
     con guarda `sum(increase(shoplab_chat_turns_total{namespace="shoplab-dev"}[15m])) >= 5`.
  2. **Por qué se excluye `retrieval-*` (embeddings) y matiz del denominador en la alerta PromQL**: `litellm_spend_metric_total` no tiene etiqueta `operation`, por lo que `api_key_alias=~"retrieval-.*"` mezcla embeddings de búsqueda en chat con la indexación masiva de documentos y la sincronización de ~32 000 productos (`make seed`). Incluirlo provocaría falsas alertas de coste del chat durante cada `make seed`. Además, con los precios de referencia de `infra/litellm/config.yaml` (`bge-m3`: `$0.0000001/token`, consulta ~30 tokens ≈ `$0.000003` frente a `llama3.2:3b` ~1 500 in + 250 out tokens ≈ `$0.000375`), el embedding de consulta supone `< 1 %` del coste del turno. Por otro lado, `shoplab_chat_turns_total` incluye `small_talk` y `no_context` (coste `0`, diluyen ligeramente la media) y excluye turnos fallidos que consumieron tokens antes de fallar; es una aproximación aceptada como coste de referencia sin tocar `chat-service` y se documenta explícitamente en `docs/capacidad-chat.md`.
  3. En **resultados por ejecución de k6**: `run-chat-load.sh` espera `PROM_SCRAPE_WAIT_SECONDS` (`>= 2` intervalos de recogida + `5 s` de margen: `65 s` en `dev` donde `ServiceMonitor/litellm` tiene `interval: 30s`, `35 s` en compose donde `scrape_interval: 15s`) tras el calentamiento antes de leer `snapshot_before` y de nuevo tras finalizar k6 antes de leer `snapshot_after` de `sum(litellm_spend_metric_total{api_key_alias=~"chat-.*"})`. Trata un resultado vacío como `0`, marca `cost.valid = false` si el contador retrocede por reinicio de `litellm`, y documenta que el delta incluye cualquier otro tráfico simultáneo de `chat-*` durante la ventana (además del comando `jq` de `docs/gateway-de-modelos.md` para desglose exacto por `conversation_id` en `multi-turn`).
- **Alternativa descartada**: añadir `shoplab_chat_conversations_total` en `shoplab-chat-service` (introduciría un 3.º repo, release y despliegue solo para una media en ventana que ya se aproxima limpiamente con `N` turnos).

## D4. Alertas como `PrometheusRule` en `shoplab-infra` y soporte multi-regla en `prom-rules.sh` (decidido por el coordinador)

- En `shoplab-infra/terraform/modules/platform/monitoring.tf`, Prometheus y Alertmanager están **siempre activos** con `ruleSelectorNilUsesHelmValues = false`, mientras que **Grafana es opcional** (`OPTIONAL_COMPONENTS=grafana`, apagada por defecto por LAB-150 debido al límite de 8,8 GiB del nodo Floci).
- Las alertas definidas como `PrometheusRule` evalúan siempre en Prometheus, llegan a Alertmanager y aparecen automáticamente en Grafana (*Alerting → Alert rules*) al activar Grafana, además de validarse sin clúster en CI con `make prom-rules` (`promtool check rules` y `promtool test rules`).
- **Trampa detectada en `shoplab-infra/scripts/prom-rules.sh` L21**:
  ```bash
  yq eval --no-doc 'select(.kind == "PrometheusRule") | .spec' "$rendered" > "$tmp/rules.yaml"
  ```
  Con un segundo recurso `PrometheusRule` (`k8s/base/alerts/chat-slos-prometheusrule.yaml`, `metadata.name: chat-slos`), esa línea concatena dos bloques `groups:` en el mismo documento YAML, haciendo fallar a `promtool check rules`.
- **Solución limpia** (verificada para `mikefarah/yq` `4.53.6`, fijada en `shoplab-infra/versions.env`):
  ```bash
  yq eval 'select(.kind == "PrometheusRule") | .spec' "$rendered" \
    | yq eval-all '. as $item ireduce ({}; . *+ $item)' - > "$tmp/rules.yaml"
  ```
  Fusiona los arrays `groups` de todas las `PrometheusRule` del overlay `dev` en un único `rules.yaml` válido, manteniendo `rules-tests/service-down.test.yaml` sin cambios y permitiendo añadir `rules-tests/chat-slos.test.yaml`.
- **Verificación de disparo en `dev` sin pelear con Argo CD `selfHeal: true` ni `abortOnFail`**: todas las Application de `dev` tienen `selfHeal: true` (detener `litellm` o editar `PrometheusRule/chat-slos` se revierte solo), `POST /api/chat` no admite pedir un modelo inexistente y k6 aborta a `> 25 %` de error tras `60 s` (antes de `for: 5m`). Por tanto, las 4 reglas reales se validan exhaustivamente con `promtool test rules`, y el disparo en vivo en `dev` se verifica aplicando manualmente una `PrometheusRule` temporal independiente (`chat-slos-smoke-test`, no gestionada por Argo CD, misma expresión de `ChatTurnLatencySLOBreach`, umbral `> 0.01`, `for: 1m`), lanzando tráfico sano (`make load-test`) y borrándola al verificar el ciclo `inactive → pending → firing`. Además, Alertmanager no tiene receptores externos (LAB-102 / ADR-0009): las alertas se consultan en Prometheus, Alertmanager y Grafana Alerting.

## D5. Dashboard dedicado `ShopLab · Chat SLOs` (decidido por el coordinador)

- Vive en `shoplab-helpdesk/infra/observability/dashboards/chat-slos.json` (`uid: "shoplab-chat-slos"`, `title: "ShopLab · Chat SLOs"`), registrado en `infra/observability/kustomization.yaml` (pasa de 5 a 6 `ConfigMap`s).
- Cumple ADR-0009 (una única copia montada en compose y sincronizada en `dev` por Argo CD `shoplab-observability`) y `check-dashboards.sh` (`${datasource}`, `editable: false`, `schemaVersion: 41`, `tags: ["shoplab"]`).
- No toca `http.json`, `jvm.json`, `pods.json`, `health.json` ni `llm-cost.json`.
- Incluye los cuatro SLIs con líneas de umbral visual (`thresholds`), paneles de estado resumido (`stat`), alertas disparadas (`ALERTS{alertname=~"Chat.*SLOBreach",alertstate="firing"}`) y diagnósticos de apoyo (tasa de turnos por `kind` y errores 5xx del gateway en `routeId="chat"`).

## D6. Umbrales iniciales de SLO y qué queda marcado como `A comprobar`

No hay objetivos de negocio predefinidos. Se proponen objetivos iniciales razonados a partir de los timeouts reales del sistema (`chat-service` `request-timeout: 60s`, `litellm` `stream_timeout: 30s`, `retrieval` `timeout: 15s`, precios de referencia en `infra/litellm/config.yaml`) y el hardware de desarrollo:

| SLO | Umbral inicial (clúster local) | Razonamiento | Estado | Referencia GPU / Cloud |
|---|---|---|---|---|
| **TTFT p95** | `<= 4.0 s` (`for: 5m`, `warning`) | Incluye embedding `bge-m3` + búsqueda pgvector + primer token de `llama3.2:3b` en Ollama local; muy por debajo del `stream_timeout` de 30 s, sensible a colas en Ollama | **A comprobar** (depende de CPU vs GPU local y paralelismo de Ollama) | `<= 1.5 s` |
| **Latencia p95 por turno** | `<= 20.0 s` (`for: 5m`, `warning`) | Para ~150–300 tokens de salida en `llama3.2:3b` local (~10–25 tok/s en CPU, >60 tok/s en GPU) y con holgura frente al `request-timeout` de 60 s | **A comprobar** (depende de tokens/s del hardware local) | `<= 8.0 s` |
| **Tasa de error** | `<= 2 %` (`0.02`, `for: 5m`, `critical`) | En operación normal con KB sembrada los fallos deben ser ~0 %; 2 % tolera algún fallo transitorio en local sin ruido pero avisa de saturación/timeouts | Parcial (**A comprobar** punto de saturación en `ramp`) | `<= 1 %` |
| **Coste por conversación (`N=3`)** | `<= $0.005 USD` (`for: 10m`, `warning`) | Un turno típico (~1 500 tokens entrada + ~250 salida) con precios de referencia (`$0.15/1M` in, `$0.60/1M` out) cuesta ~$0.000375 → 3 turnos ≈ `$0.001125`. `$0.005` da margen ~4,4× frente a prompts largos y detecta fugas de contexto, cambios de modelo más caro o bucles | **A comprobar** distribución real de tokens de la corrida local | Depende del tarifario del modelo cloud (tabla en `docs/capacidad-chat.md`) |

Todos los valores marcados **`A comprobar`** se validan en la primera ejecución real en hardware local y, si el hardware lo exige, se recalibran de forma explícita y trazable en `docs/capacidad-chat.md` y `chat-slos-prometheusrule.yaml`.

## D7. Ubicación, ejecución, red Docker y protección de datos / Ollama

- **Ubicación**: `shoplab-helpdesk/load-tests/` (`k6/`, `scripts/`, `results/runs/` ignorado en git, `results/reference/` versionado para las corridas que respaldan `docs/capacidad-chat.md`).
- **Comando e imagen fija**: `make load-test` (con `LOAD_PROFILE=smoke|baseline|ramp|multi-turn`, `LOAD_TARGET=cluster|compose`, `K6_IMAGE=grafana/k6:1.1.0` —línea estable 1.x fija, nunca `:latest`—, `LOAD_CLEANUP=1`).
- **Lista permitida de `CHAT_BASE_URL`**: `run-chat-load.sh` solo permite hosts locales (`localhost`, `127.0.0.1`, `shoplab.localtest.me`, `host.docker.internal`). Apuntar a otro host exige `ALLOW_REMOTE_TARGET=1` explícito y desactiva automáticamente la limpieza contra el PostgreSQL local (`LOAD_CLEANUP=0`).
- **Red en Docker contra `cluster` (`make up`) y `compose` (`make up-all`)**:
  - En `cluster`, el túnel `forward.sh` publica el Ingress en `127.0.0.1:8080` (`Host: shoplab.localtest.me`) y Prometheus en `127.0.0.1:9090`. El Ingress solo enruta `/api` a `gateway` y `/` a `frontend` (`k8s/base/ingress/ingress.yaml`), por lo que `/actuator/health` por Ingress caería en `frontend`; el pre-flight de `cluster` verifica `up{job=~"gateway|chat-service|litellm"} == 1` en Prometheus más el turno de calentamiento en `/api/chat`. Al ejecutar `grafana/k6:1.1.0` en Docker sobre Windows/macOS (Docker Desktop), `run-chat-load.sh` pasa `--add-host=shoplab.localtest.me:host-gateway` (**A comprobar** en D9). En **Linux nativo**, `kubectl port-forward` escucha en `127.0.0.1` y un contenedor con `host-gateway` no lo alcanza: requiere `--network host` o `K6_RUNNER=local`.
  - En `compose`, dentro de Docker `http://localhost:8080` apunta al propio contenedor k6; `run-chat-load.sh` traduce el destino dentro del contenedor a `http://host.docker.internal:8080` (con `--add-host=host.docker.internal:host-gateway`). Además, `make up-all` no levanta Prometheus: medir coste en compose exige `--profile observability`, y en compose no hay Alertmanager ni reglas `PrometheusRule`.
- **Protección de datos reales sin escritura de ficheros desde k6 (verificado en `V2__conversation_turns.sql`, `V3__answer_feedback.sql` y `ConversationId.java`)**:
  - `prompts.json` usa únicamente preguntas sintéticas sobre las políticas públicas de `data/kb/` y catálogo Olist; nunca PII.
  - `smoke`, `baseline` y `ramp` omiten `conversationId` → `StreamChatUseCase.finish()` L261 no escribe en `chat.conversation_turn`.
  - `multi-turn`: los VUs de k6 no pueden escribir archivos y `handleSummary` corre en otro runtime sin el estado de los VUs. Por eso `run-chat-load.sh` pre-genera antes de arrancar k6 el archivo `<run-dir>/conversation-ids.txt` con un pool acotado de UUIDs v4 canónicos en minúsculas (coherente con `ConversationId.java` y columna `conversation_id uuid NOT NULL` de `V2__conversation_turns.sql`), lo monta en solo lectura en k6 (`SharedArray` + `exec.scenario.iterationInTest`) y registra un `trap EXIT INT TERM` que ejecuta `cleanup-load-turns.sh` (`DELETE FROM chat.conversation_turn WHERE conversation_id = ANY(...::uuid[])`, con cascada automática en `chat.feedback` por `V3__answer_feedback.sql`) incluso ante `abortOnFail` o `Ctrl-C`.
- **Protección de Ollama, presupuesto LiteLLM (`$5.00 USD / 1d`) y códigos de salida de k6**:
  - Pre-flight: comprueba targets en Prometheus (`gateway`, `chat-service`, `litellm`), ejecuta 1 turno de calentamiento verificando `event: sources` + `token` + `done`, y espera `PROM_SCRAPE_WAIT_SECONDS` antes de tomar el snapshot inicial de coste.
  - Concurrencia conservadora acotada por defecto (`smoke`: 1 VU / 5 turnos; `baseline`: 2 VUs / 5 min con pausa 2–4 s; `ramp`: 1 → 2 → 4 → 6 VUs con techo configurable `MAX_VUS=6`, **A comprobar**; `multi-turn`: 2 VUs × conversaciones de 3 turnos durante 5 min).
  - En k6 no existen thresholds «informativos»: cualquier threshold incumplido devuelve exit code `99`. Por ello `options.thresholds` contiene **solo** los disyuntores `abortOnFail` (presupuesto `429 SLHD_CHAT_00007` y techo de error `25 %` / `50 %`), mientras `run-chat-load.sh` captura el código de salida de k6 (`|| k6_exit=$?`) para evaluar los 4 SLOs, escribir siempre `summary.json`/`report.md` y ejecutar la limpieza en el `trap`.
- **Nota sobre cambio a modelo cloud (análisis de `docs/capacidad-chat.md`)**: en `infra/litellm/config.yaml` L13 el despliegue `chat` lleva el prefijo fijo `ollama_chat/`, mientras `chat-service` fija `spring.ai.openai.chat.model: chat` y `shoplab.chat.gateway.primary-model: ${SHOPLAB_CHAT_GATEWAY_PRIMARY_MODEL:chat}` (`application.yml` L19 y L28). Pasar a `chat-cloud` no requiere cambios de código Java, pero sí configuración en `infra`/compose (`SPRING_AI_OPENAI_CHAT_MODEL=chat-cloud` y `SHOPLAB_CHAT_GATEWAY_PRIMARY_MODEL=chat-cloud`, o reemplazar la ruta `chat` en `infra/litellm/config.yaml`).

## D8. Delimitación estricta respecto a LAB-65 y LAB-141

- **LAB-65** (prerequisito integrado): aporta `/metrics/` de LiteLLM (ADR-0042), histogramas de `gateway` y `catalog-service`, y `health.json` / `llm-cost.json`. LAB-97 los reutiliza sin tocarlos ni duplicar métricas.
- **LAB-141** (futura comparativa JDBC vs R2DBC tras LAB-137 y LAB-139): mide el efecto de la migración a R2DBC en pools de conexiones, hilos `boundedElastic`, cancelación de consultas SQL y latencia de persistencia/búsqueda. LAB-97 mide la **capacidad y SLOs del chat extremo a extremo** en el estado actual (donde el cuello de botella dominante es Ollama) y registra en `summary.json` y `docs/capacidad-chat.md` el modo de persistencia y tags desplegados solo como metadato de reproducibilidad, sin comparar `jdbc` vs `r2dbc`.

## D9. Lo que queda marcado como `A comprobar` hasta la ejecución en hardware real

1. Valores reales de TTFT p50/p95/p99, latencia por turno p50/p95/p99, throughput (turnos/min) y punto de saturación en VUs de la máquina local (CPU vs GPU NVIDIA con `docker-compose.gpu.yml`) en el clúster `make up OPTIONAL_COMPONENTS=grafana`.
2. Distribución real de tokens de entrada/salida por turno y coste real por conversación con el corpus `prompts.json` en `llama3.2:3b`.
3. Validación en vivo de que `grafana/k6:1.1.0` descarga limpio, pasa Trivy sin hallazgos bloqueantes y alcanza `http://shoplab.localtest.me:8080/api/chat` vía `--add-host=shoplab.localtest.me:host-gateway` en Docker Desktop sobre Windows (nota: en Linux nativo se usa `--network host` o `K6_RUNNER=local`).
4. Validación en vivo de `PrometheusRule/chat-slos` en Prometheus, Alertmanager y Grafana Alerting (`OPTIONAL_COMPONENTS=grafana`), incluyendo el disparo controlado mediante `PrometheusRule/chat-slos-smoke-test` (no gestionada por Argo CD) y su limpieza posterior.
5. Recalibración (si los números locales lo exigen, recordando el techo de `30 s` del histograma por defecto de Micrometer) de los umbrales iniciales de TTFT, latencia por turno o `MAX_VUS` en `ramp`.
