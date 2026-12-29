# Tasks: SLOs y pruebas de carga del chat

**Input**: Design documents from `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/slos-alerts-and-k6.md](contracts/slos-alerts-and-k6.md), [quickstart.md](quickstart.md)

**Convención de rutas**: toda ruta empieza por el nombre del repositorio (`shoplab-helpdesk/...` o `shoplab-infra/...`).

**Repositorios afectados y orden de merge**:
1. **`shoplab-helpdesk`** (PR de implementación inicial: dashboard `ShopLab · Chat SLOs`, suite k6 + resultados y estructura de documentación): al fusionarse en `main`, Argo CD (`shoplab-observability`) despliega el 6.º dashboard al clúster `dev` y `make load-test` queda listo.
2. **`shoplab-infra`** (PR de alertas `PrometheusRule/chat-slos`, soporte multi-regla en `scripts/prom-rules.sh` y pruebas `promtool`): se fusiona tras `shoplab-helpdesk` para que el dashboard citado en las anotaciones de alerta ya exista en Grafana.
3. **Verificación en `dev` (`make up OPTIONAL_COMPONENTS=grafana`) y cierre de capacidad** (en `shoplab-helpdesk`, y ajuste puntual en `shoplab-infra` solo si la calibración del hardware real modifica algún umbral `A comprobar`).

**Sin `requests.http`**: LAB-97 no añade ni modifica ningún endpoint HTTP de los servicios de aplicación.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes).
- **[Story]**: trazabilidad con las historias de usuario de `spec.md` (`[US1]` a `[US4]`).

---

## Phase 1: `shoplab-helpdesk` — Dashboard `ShopLab · Chat SLOs` (US1) 🎯 MVP

**Goal**: añadir el 6.º dashboard versionado para los 4 SLOs del chat reutilizando exclusivamente las métricas existentes de LAB-65 / `chat-service`, sin tocar ninguno de los 5 dashboards previos.

**Independent Test**: `bash shoplab-helpdesk/infra/observability/check-dashboards.sh` y `kubectl kustomize shoplab-helpdesk/infra/observability` generan 6 `ConfigMap` con `grafana_dashboard: "1"`.

- [X] T001 [P] [US1] Crear `shoplab-helpdesk/infra/observability/dashboards/chat-slos.json` (`uid: "shoplab-chat-slos"`, `title: "ShopLab · Chat SLOs"`, `schemaVersion: 41`, `editable: false`, `tags: ["shoplab"]`, variable `${datasource}`) con los 11 paneles, expresiones PromQL, `decimals: 4` en paneles `currencyUSD`, umbral rojo del panel 3 en `>= 28 s` (dentro del techo de `30 s` de Micrometer) y descripciones definidos en `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/data-model.md` §2 y `contracts/slos-alerts-and-k6.md` §1.
- [X] T002 [US1] Registrar `shoplab-dashboard-chat-slos` (`dashboards/chat-slos.json`) en `shoplab-helpdesk/infra/observability/kustomization.yaml` (6 `ConfigMap` totales), confirmando que `shoplab-helpdesk/infra/observability/dashboards/{http,jvm,pods,health,llm-cost}.json` no cambian.

---

## Phase 2: `shoplab-helpdesk` — Suite de pruebas de carga k6 y resultados por ejecución (US2)

**Goal**: implementar la suite k6 ejecutable con `make load-test` contra el clúster local (`make up`) y compose (`make up-all`), con perfiles acotados, validación SSE completa, disyuntores `abortOnFail`, guardado de resultados por ejecución y limpieza segura de `chat.conversation_turn`.

**Independent Test**: validar JSON y sintaxis (`python3 -m json.tool`, `bash -n`) y ejecutar `make load-test LOAD_PROFILE=smoke` contra `make up`, comprobando la carpeta generada en `shoplab-helpdesk/load-tests/results/runs/<run-id>/` y 0 residuos en `chat.conversation_turn`.

- [X] T003 [P] [US2] Crear la estructura base `shoplab-helpdesk/load-tests/results/.gitkeep`, `shoplab-helpdesk/load-tests/results/runs/.gitkeep` y `shoplab-helpdesk/load-tests/results/reference/.gitkeep`, y añadir en `shoplab-helpdesk/.gitignore` la exclusión de `load-tests/results/runs/*` con excepción `!load-tests/results/runs/.gitkeep` (`contracts/slos-alerts-and-k6.md` §4).
- [X] T004 [P] [US2] Crear `shoplab-helpdesk/load-tests/k6/prompts.json` con el corpus sintético público (categorías `policy`, `product`, `small_talk` y escenarios `multiTurn` de `N = 3` turnos) alineado con los documentos de `shoplab-helpdesk/data/kb/` y el catálogo Olist, sin datos personales ni PII (`data-model.md` §4).
- [X] T005 [P] [US2] Crear `shoplab-helpdesk/load-tests/k6/lib/sse.js` implementando `parseSseResponse(body)` para extraer eventos `sources`, `token`, `done` (`fragments`, `turnId`) y `error` (`code`, `message`) tolerando `\r\n` y detectando errores mid-stream sobre HTTP `200` (`contracts/slos-alerts-and-k6.md` §3.2).
- [X] T006 [US2] Crear `shoplab-helpdesk/load-tests/k6/chat-load.js` usando `shoplab-helpdesk/load-tests/k6/lib/sse.js` y `shoplab-helpdesk/load-tests/k6/prompts.json`: implementar los 4 perfiles (`smoke`, `baseline`, `ramp`, `multi-turn`), métricas personalizadas (`chat_ttft_ms` solo en turnos `with_context`, `chat_turn_duration_ms`, `chat_error_rate`, `chat_sse_midstream_errors`, `chat_budget_exceeded_errors`, `chat_no_context_turns`, `chat_tokens_fragments`, `chat_turns_completed`), `options.thresholds` conteniendo **únicamente** los disyuntores `abortOnFail` (presupuesto `429 SLHD_CHAT_00007` y techo de error excesivo, sin thresholds «informativos» que provoquen exit code `99`), `X-Request-Id` correlado, lectura en solo lectura del pool pre-generado `/run/conversation-ids.txt` vía `SharedArray` e índice `exec.scenario.iterationInTest` en `multi-turn` (sin escritura de ficheros desde VUs) y exportación `handleSummary` a `k6-raw-summary.json` (`contracts/slos-alerts-and-k6.md` §3.3–3.4).
- [X] T007 [P] [US2] Crear `shoplab-helpdesk/load-tests/scripts/cleanup-load-turns.sh` para eliminar de `chat.conversation_turn` (PostgreSQL `chat` local; `chat.feedback` cae por `ON DELETE CASCADE`) exclusivamente los UUIDs listados en el archivo `conversation-ids.txt` pre-generado de una corrida `multi-turn`, validando formato UUID canónico antes de ejecutar `DELETE ... WHERE conversation_id = ANY(...::uuid[])` y fallando de forma segura si el archivo está ausente o mal formado (`contracts/slos-alerts-and-k6.md` §3.5).
- [X] T008 [US2] Crear `shoplab-helpdesk/load-tests/scripts/run-chat-load.sh`: validar `CHAT_BASE_URL` contra la lista permitida local (salvo `ALLOW_REMOTE_TARGET=1`, que desactiva `LOAD_CLEANUP=0`), fijar `K6_IMAGE=grafana/k6:1.1.0` (nunca `:latest`), en `multi-turn` pre-generar `K6_MAX_CONVERSATIONS` UUIDs v4 en `<run-dir>/conversation-ids.txt` y registrar `trap cleanup_on_exit EXIT INT TERM` antes de lanzar k6; ejecutar pre-flight (`up{job=~"gateway|chat-service|litellm"} == 1` en Prometheus en `cluster`, `/actuator/health` en `compose`, más 1 turno de calentamiento verificando `event: sources` + `token` + `done`), esperar `PROM_SCRAPE_WAIT_SECONDS` (`65 s` en `cluster`, `35 s` en `compose`) antes del snapshot inicial y de nuevo tras finalizar k6 antes del snapshot final (tratando serie ausente como `0` y detectando `spend_after < spend_before`), traducir destino Docker (`--add-host=shoplab.localtest.me:host-gateway` en `cluster` para Docker Desktop y `http://host.docker.internal:8080` en `compose`), capturar el código de salida de k6 sin abortar bajo `set -e` y generar siempre `summary.json` (`data-model.md` §5, con evaluación de los 4 SLOs) y `report.md` en `shoplab-helpdesk/load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/`.
- [X] T009 [US2] Añadir el target `load-test` y sus variables documentadas (`LOAD_PROFILE`, `LOAD_TARGET`, `CHAT_BASE_URL`, `ALLOW_REMOTE_TARGET`, `PROMETHEUS_URL`, `PROM_SCRAPE_WAIT_SECONDS`, `K6_IMAGE`, `K6_RUNNER`, `LOAD_CLEANUP`, `K6_MAX_CONVERSATIONS`, `MAX_VUS`) en `shoplab-helpdesk/Makefile`, y redactar `shoplab-helpdesk/load-tests/README.md` con ejemplos de uso, perfiles, matiz de `compose` (`--profile observability`, sin alertas), nota de Linux nativo (`--network host` / `K6_RUNNER=local`) y garantías de aislamiento de datos y Ollama.

---

## Phase 3: `shoplab-helpdesk` — Documentación inicial, CI estático y PR 1 (US1, US2, US4)

**Goal**: dejar el marco documental de SLOs y análisis GPU/cloud listo (con las celdas dependientes del hardware marcadas como `A comprobar`), añadir las comprobaciones estáticas ligeras en CI (sin ejecutar k6 en CI) y fusionar el PR de `shoplab-helpdesk` antes de `shoplab-infra`.

**Independent Test**: todos los comandos de `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/quickstart.md` §1 pasan en verde y el workflow de CI en GitHub Actions pasa sin ejecutar k6.

- [X] T010 [P] [US4] Crear `shoplab-helpdesk/docs/capacidad-chat.md` con las 5 secciones obligatorias de `contracts/slos-alerts-and-k6.md` §5: definición formal de los 4 SLOs (incluyendo techo de `30 s` de Micrometer, matiz del denominador de coste y ausencia de receptores externos en Alertmanager), metodología con espera de scrape y aislamiento de datos, plantilla de resultados locales (marcada `A comprobar` hasta la corrida en `dev` de Phase 5), análisis comparativo cuantitativo/cualitativo de GPU dedicada y modelo cloud (detallando la configuración necesaria para `chat-cloud`, incluida `SHOPLAB_CHAT_GATEWAY_PRIMARY_MODEL=chat-cloud` por el prefijo `ollama_chat/` de `infra/litellm/config.yaml`) y delimitación explícita respecto a LAB-141 y LAB-65.
- [X] T011 [P] [US1] [US2] Actualizar `shoplab-helpdesk/docs/observabilidad.md` (añadir `ShopLab · Chat SLOs` a la tabla de 6 dashboards, enlazar `docs/capacidad-chat.md`, documentar las alertas `PrometheusRule/chat-slos` y aclarar explícitamente que Alertmanager no tiene receptores externos y que en compose no hay alertas) y `shoplab-helpdesk/README.md` (añadir `make load-test` y enlace a `docs/capacidad-chat.md`).
- [X] T012 [US1] [US2] Ampliar `shoplab-helpdesk/.github/workflows/ci.yml` en el job `observability` (añadiendo el filtro `load-tests/**`) para ejecutar únicamente validaciones estáticas rápidas cuando cambien los artefactos de carga: validez JSON de `load-tests/k6/prompts.json` y `bash -n load-tests/scripts/*.sh` (sin ejecutar k6 ni Ollama en CI, FR-011).
- [ ] T013 [US1] [US2] Ejecutar la validación estática completa de `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/quickstart.md` §1 (incluyendo `check-dashboards.sh`, `kubectl kustomize infra/observability` con 6 `ConfigMap`, validación de `prompts.json` y scripts, y Trivy si aplica) **y una ejecución real `make load-test LOAD_PROFILE=smoke` contra `make up`** (no depende de `shoplab-infra`) comprobando la generación de `summary.json`, `k6-raw-summary.json`, `report.md` y coste de Prometheus no nulo; abrir PR `feat(observability): [LAB-97] add chat SLO dashboard, k6 load suite and capacity docs` en `shoplab-helpdesk` y fusionarlo en `main`.

**Checkpoint (Merge 1)**: `ShopLab · Chat SLOs` sincronizable por Argo CD (`shoplab-observability`) y suite `make load-test` disponible en `shoplab-helpdesk/main`.

---

## Phase 4: `shoplab-infra` — Alertas `PrometheusRule/chat-slos` y pruebas `promtool` (US3)

**Goal**: desplegar las 4 reglas de alerta de ruptura de SLO del chat como `PrometheusRule` en `shoplab-infra`, adaptar `prom-rules.sh` para fusionar múltiples `PrometheusRule`, cubrir todos los escenarios con `promtool test rules` y documentarlo.

**Independent Test**: `make check` y `make prom-rules` en `shoplab-infra` pasan al 100 % sin modificar `ServiceDown` ni `rules-tests/service-down.test.yaml`.

- [X] T014 [US3] En `shoplab-infra/scripts/prom-rules.sh`, actualizar la extracción de reglas con `yq` `4.53.6` (`yq eval 'select(.kind == "PrometheusRule") | .spec' "$rendered" | yq eval-all '. as $item ireduce ({}; . *+ $item)' - > "$tmp/rules.yaml"`) y comprobar `.groups | length > 0` para soportar múltiples recursos `PrometheusRule` en el overlay `dev` (`contracts/slos-alerts-and-k6.md` §2.3).
- [X] T015 [US3] Crear primero las pruebas unitarias `shoplab-infra/rules-tests/chat-slos.test.yaml` (Principio IV: test-first) cubriendo los 6 grupos de escenarios de `contracts/slos-alerts-and-k6.md` §2.4 (disparo y picos breves `< for` de los 4 SLOs, bajo tráfico `< 5` muestras, cancelaciones sin errores, aislamiento frente a gasto de `retrieval-dev` durante `make seed`, y reposo); ejecutar `make prom-rules` y confirmar que fallan antes de crear el manifiesto.
- [X] T016 [US3] Crear `shoplab-infra/k8s/base/alerts/chat-slos-prometheusrule.yaml` (`PrometheusRule/chat-slos`, grupo `chat-slos`, 4 alertas `ChatFirstTokenLatencySLOBreach`, `ChatTurnLatencySLOBreach`, `ChatErrorRateSLOBreach`, `ChatCostPerConversationSLOBreach` según `contracts/slos-alerts-and-k6.md` §2.1) y añadirlo a `shoplab-infra/k8s/base/alerts/kustomization.yaml`, dejando `shoplab-infra/k8s/base/alerts/prometheusrule.yaml` intacto.
- [X] T017 [P] [US3] Actualizar `shoplab-infra/docs/observability.md` indicando 6 `ConfigMap` de dashboards en `monitoring`, documentando `PrometheusRule/chat-slos`, su visualización en Grafana Alerting (`OPTIONAL_COMPONENTS=grafana`), la ausencia de receptores externos en Alertmanager (coherente con LAB-102) y su validación con `make prom-rules`.
- [ ] T018 [US3] Ejecutar `make check` y `make prom-rules` en `shoplab-infra` (`quickstart.md` §2), abrir PR `feat(observability): [LAB-97] add chat SLO PrometheusRule alerts and promtool tests` en `shoplab-infra` y fusionarlo en `main` tras T013.

**Checkpoint (Merge 2)**: alertas SLO desplegadas vía Argo CD en `shoplab-dev` y validadas en CI con `promtool`.

---

## Phase 5: Verificación en `dev`, medición de capacidad local y calibración final (US1–US4)

**Goal**: validar todo extremo a extremo contra el clúster local (`make up OPTIONAL_COMPONENTS=grafana`), archivar la corrida de referencia, completar las cifras medidas (`A comprobar`) en `docs/capacidad-chat.md` y recalibrar umbrales si el hardware local lo exige.

**Independent Test**: todos los pasos de `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/quickstart.md` §3–§6 completados con evidencia trazable.

- [ ] T019 [US1] [US3] Con `make up OPTIONAL_COMPONENTS=grafana` funcionando (y `make seed` aplicado si el entorno es nuevo), verificar en `shoplab-helpdesk`/`dev` que `ShopLab · Chat SLOs` carga en Grafana (`http://localhost:3000`), que las 4 reglas del grupo `chat-slos` aparecen en Prometheus (`/api/v1/rules`) y Grafana (*Alerting → Alert rules*) con 0 alertas disparadas en reposo (SC-003).
- [ ] T020 [US2] Ejecutar `make load-test` contra el clúster local con los perfiles `smoke`, `baseline`, `ramp` y `multi-turn` (`LOAD_CLEANUP=1`), verificando que cada corrida genera `shoplab-helpdesk/load-tests/results/runs/<run-id>/{summary.json,k6-raw-summary.json,report.md}`, que el coste de Prometheus (tras `PROM_SCRAPE_WAIT_SECONDS`) queda registrado con `cost.valid = true`, que `grafana/k6:1.1.0` enruta correctamente hacia `http://shoplab.localtest.me:8080` y que `chat.conversation_turn` vuelve exactamente al mismo conteo de filas tras `multi-turn` (también probado ante interrupción controlada) (SC-004).
- [ ] T021 [US3] Ejecutar la verificación reproducible de disparo de alerta SLO en `dev` definida en `shoplab-helpdesk/specs/LAB-97-chat-slos-load-tests/quickstart.md` §5: aplicar la `PrometheusRule` temporal independiente `chat-slos-smoke-test` en `monitoring` (no gestionada por Argo CD para no pelear con `selfHeal`, misma PromQL de latencia por turno, umbral `> 0.01`, `for: 1m`), lanzar tráfico sano (`make load-test LOAD_PROFILE=baseline BASELINE_DURATION=2m`), confirmar `ChatLatencySLOSmokeTest` en `firing` en Prometheus (`/api/v1/alerts`), Alertmanager (`/api/v2/alerts`) y Grafana Alerting (`http://localhost:3000/alerting/list`), y eliminar `kubectl -n monitoring delete prometheusrule chat-slos-smoke-test` verificando que las 4 reglas reales de `chat-slos` siguen intactas e inactivas (SC-005).
- [ ] T022 [US4] Archivar los artefactos agregados (`summary.json`, `k6-raw-summary.json`, `report.md`, sin `conversation-ids.txt`) de las corridas de referencia (`baseline`, `ramp`, `multi-turn`) en `shoplab-helpdesk/load-tests/results/reference/<YYYY-MM-DD>-<profile>/` y completar en `shoplab-helpdesk/docs/capacidad-chat.md` el hardware exacto, versiones de servicios, modo de persistencia activo y valores medidos sustituyendo cada marca `A comprobar` por la medición real y su conclusión de calibración (SC-006).
- [ ] T023 [US1] [US3] [US4] Si la calibración de T022 ajusta algún umbral numérico de SLO, sincronizar el cambio en `shoplab-infra/k8s/base/alerts/chat-slos-prometheusrule.yaml` + `shoplab-infra/rules-tests/chat-slos.test.yaml` (re-ejecutar `make check` y PR en `shoplab-infra`) y en `shoplab-helpdesk/infra/observability/dashboards/chat-slos.json`; abrir PR final `docs(observability): [LAB-97] record measured local chat capacity and reference k6 results` en `shoplab-helpdesk`.

---

## Dependencies & Execution Order

- **Phase 1 (`shoplab-helpdesk` dashboard)**: `T001 → T002`.
- **Phase 2 (`shoplab-helpdesk` k6)**: `T003`, `T004`, `T005`, `T007` en paralelo; `T004 + T005 → T006`; `T003 + T006 + T007 → T008 → T009`.
- **Phase 3 (`shoplab-helpdesk` docs + CI + PR 1)**: `T010` y `T011` en paralelo con Phase 2; `T002 + T009 + T010 + T011 + T012 → T013` (PR 1 en `shoplab-helpdesk`).
- **Phase 4 (`shoplab-infra` alertas + PR 2)**: `T014 → T015 → T016`; `T017` en paralelo con `T016`; `T013 (merge PR 1) + T016 + T017 → T018` (PR 2 en `shoplab-infra`).
- **Phase 5 (verificación `dev` y capacidad)**: `T018 (merge PR 2) → T019 → T020 → T021 → T022 → T023`.

## Implementation Strategy

- **MVP (US1 + US2 + US3)**: completar Phase 1–4 entrega el dashboard `ShopLab · Chat SLOs`, la suite k6 reproducible con guardado por ejecución y las 4 alertas `PrometheusRule` probadas con `promtool` en CI.
- **Cierre de evidencia (US4)**: Phase 5 ejecuta la medición real en el clúster local (`make up OPTIONAL_COMPONENTS=grafana`), archiva la corrida de referencia y cierra `docs/capacidad-chat.md` con los números reales del hardware local y su calibración.
