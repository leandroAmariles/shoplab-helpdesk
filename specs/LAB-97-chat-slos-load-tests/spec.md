# Feature Specification: SLOs y pruebas de carga del chat

**Feature Branch**: `feature/LAB-97-chat-slos-load-tests`

**Created**: 2026-12-29

**Status**: Draft

**Input**: Jira LAB-97 ("F6-14 SLOs y pruebas de carga del chat"): "Como negocio, quiero saber cuánta carga aguanta el chat y enterarme cuando se degrada. Criterios de aceptación: SLOs definidos: tiempo al primer token, latencia p95 por turno, tasa de error y coste por conversación; Prueba de carga con k6 contra el clúster local; resultados guardados por ejecución; Alertas en Grafana cuando se rompe un SLO; Documento con la capacidad medida en el hardware local y qué cambiaría con GPU o un modelo cloud. Funciona en local: sí; los números serán los de tu máquina. Depende de: LAB-65 (integrada y verificada en dev)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Definir y visualizar los 4 SLOs del chat sobre las métricas existentes (Priority: P1)

Como responsable de negocio u operador, quiero contar con una definición formal y un dashboard dedicado (`ShopLab · Chat SLOs`) para los cuatro SLOs del chat —tiempo al primer token (TTFT p95), latencia p95 por turno, tasa de error y coste de referencia por conversación— reutilizando las métricas ya publicadas por `chat-service` y `litellm` (LAB-65, ADR-0042), para evaluar de un vistazo si el chat cumple sus objetivos sin duplicar instrumentación ni modificar los paneles existentes.

**Why this priority**: Sin SLIs inequívocos, fórmulas PromQL validadas y umbrales explícitos, ni las pruebas de carga ni las alertas tienen un criterio objetivo de cumplimiento o degradación.

**Independent Test**: Validar el catálogo de SLOs y desplegar `infra/observability/dashboards/chat-slos.json` (pasando `bash infra/observability/check-dashboards.sh` y `kubectl kustomize infra/observability`), generar turnos de chat en local o en `dev` con `make up OPTIONAL_COMPONENTS=grafana` y comprobar que `ShopLab · Chat SLOs` muestra los cuatro SLIs con sus umbrales de referencia sin alterar `health.json`, `llm-cost.json`, `http.json`, `jvm.json` ni `pods.json`.

**Acceptance Scenarios**:

1. **Given** la especificación de SLOs y `docs/capacidad-chat.md`, **When** se consultan los cuatro SLOs del chat, **Then** cada uno define explícitamente su indicador (SLI en Prometheus y en cliente k6), la ventana de evaluación, el tráfico mínimo para evitar falsos positivos, el umbral inicial propuesto, si el umbral depende del hardware (`A comprobar` hasta la primera medición real) y su referencia esperada para GPU/cloud.
2. **Given** el stack de observabilidad activo (`make up OPTIONAL_COMPONENTS=grafana` o compose `--profile observability`) y tráfico reciente en `POST /api/chat`, **When** el operador abre `ShopLab · Chat SLOs`, **Then** visualiza los cuatro SLIs (TTFT p95 sobre `shoplab_chat_first_token_seconds_bucket`, latencia p95 por turno sobre `shoplab_chat_response_seconds_bucket{outcome="completed"}`, tasa de error sobre `shoplab_chat_response_seconds_count{outcome="error"}` y coste medio de referencia por conversación de `N = 3` turnos sobre `litellm_spend_metric_total{api_key_alias=~"chat-.*"}` y `shoplab_chat_turns_total`) con líneas de umbral y el estado de las alertas activas, además de paneles diagnósticos de apoyo (p. ej. 5xx del gateway en ruta `chat` y tasa de turnos).
3. **Given** los cinco dashboards previos (`http.json`, `jvm.json`, `pods.json`, `health.json`, `llm-cost.json`), **When** se añade `chat-slos.json`, **Then** ninguno de esos cinco archivos cambia y `kubectl kustomize infra/observability` genera 6 `ConfigMap` etiquetados con `grafana_dashboard: "1"`.
4. **Given** la política de privacidad y cardinalidad de ADR-0042 y LAB-65, **When** se calcula el SLO de coste por conversación en Prometheus, **Then** no se añade `conversation_id` ni ninguna etiqueta de alta cardinalidad a Prometheus y no se modifica `shoplab-chat-service`.

---

### User Story 2 - Ejecutar pruebas de carga reproducibles con k6 contra el clúster local y guardar resultados por ejecución (Priority: P1)

Como operador o desarrollador, quiero ejecutar una prueba de carga con k6 contra el clúster local (`make up`) mediante un único comando reproducible, con perfiles escalonados, sin alterar datos reales ni agotar Ollama o el presupuesto diario de LiteLLM, y conservando los resultados estructurados de cada ejecución en su propia carpeta, para medir de forma repetible cuánta carga soporta el chat antes de degradarse.

**Why this priority**: Es el mecanismo que produce la evidencia empírica de capacidad en el hardware local y permite validar en vivo el comportamiento de los SLOs bajo carga controlada.

**Independent Test**: Con el clúster local levantado (`make up OPTIONAL_COMPONENTS=grafana`) y datos sembrados (`make seed`), ejecutar `make load-test LOAD_PROFILE=smoke` (y posteriormente `baseline`, `ramp` y `multi-turn`) y verificar que genera `load-tests/results/runs/<run-id>/{summary.json,k6-raw-summary.json,report.md}`, mide TTFT, latencia por turno, tasa de error HTTP+SSE y coste exacto de la corrida, y no deja filas huérfanas en `chat.conversation_turn`.

**Acceptance Scenarios**:

1. **Given** el clúster local funcionando con `make up` y la base de conocimiento/catálogo sembrados (`make seed`), **When** se ejecuta `make load-test` con perfil `smoke`, `baseline`, `ramp` o `multi-turn`, **Then** el envoltorio realiza comprobaciones previas (salud del gateway, disponibilidad de Prometheus y 1 turno de calentamiento de Ollama), ejecuta k6 mediante imagen Docker con versión fija (`grafana/k6:<pin>`) o binario local y guarda todos los artefactos en `load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/`.
2. **Given** una respuesta SSE de `POST /api/chat`, **When** k6 recibe el flujo, **Then** registra como TTFT el tiempo hasta el primer bloque SSE (`timings.waiting`, que en `chat-service` coincide con la emisión conjunta de `sources` + primer `token`), como latencia del turno la duración completa hasta el cierre (`timings.duration`), y contabiliza como error tanto códigos HTTP distintos de `200` o timeouts como respuestas HTTP `200` que terminen con `event: error` o sin `event: done`.
3. **Given** una ejecución de carga, **When** se selecciona un perfil sin memoria (`smoke`, `baseline`, `ramp`), **Then** k6 omite `conversationId` para no escribir ninguna fila en `chat.conversation_turn`; **When** se ejecuta el perfil `multi-turn` (`N = 3` turnos por conversación), **Then** envía UUIDs sintéticos registrados en `conversation-ids.txt` y, al finalizar, el script de limpieza elimina únicamente esas filas en `chat.conversation_turn` (si `LOAD_CLEANUP=1`, valor por defecto), sin tocar otras conversaciones ni modificar `retrieval`, `catalog` ni `eval`.
4. **Given** una ejecución que sobrecarga Ollama o alcanza el presupuesto de LiteLLM (`429 SLHD_CHAT_00007`), **When** la tasa de error supera el disyuntor de seguridad (`> 25 %` tras la ventana de gracia de `60 s`) o aparece un `429` de presupuesto, **Then** k6 aborta de forma controlada (`abortOnFail`), guarda los resultados parciales obtenidos hasta ese instante y muestra un resumen claro del motivo de parada.
5. **Given** el final de una corrida, **When** el envoltorio consulta Prometheus antes y después de la ejecución, **Then** `summary.json` y `report.md` incluyen el coste exacto de referencia de la corrida (`litellm_spend_metric_total{api_key_alias=~"chat-.*"}`), el coste medio por turno y por conversación ejecutada, y la tabla comparativa de cada métrica frente a los cuatro SLOs.

---

### User Story 3 - Alertar en Prometheus/Alertmanager y visualizar en Grafana Alerting cuando se rompe un SLO (Priority: P1)

Como operador, quiero que existan reglas de alerta (`PrometheusRule`) en `shoplab-infra` para cada uno de los cuatro SLOs del chat, validadas automáticamente con `promtool` en CI, para enterarme de inmediato cuando el chat se degrada tanto en Prometheus/Alertmanager (siempre activos) como en Grafana Alerting (cuando se levanta con `OPTIONAL_COMPONENTS=grafana`).

**Why this priority**: Medir sin alertar obliga a mirar dashboards manualmente; las reglas en `shoplab-infra` cierran el ciclo operativo de detección reutilizando la arquitectura ya probada de `ServiceDown` (LAB-102).

**Independent Test**: En `shoplab-infra`, ejecutar `make check` (`prom-rules` incluido: `promtool check rules` y `promtool test rules` sobre `rules-tests/service-down.test.yaml` y `rules-tests/chat-slos.test.yaml`) y comprobar que todas las pruebas unitarias pasan; en `dev` (`make up OPTIONAL_COMPONENTS=grafana`), verificar que las 4 reglas aparecen cargadas en Prometheus (`/api/v1/rules`) y en Grafana (*Alerting → Alert rules*) y que no se disparan en reposo.

**Acceptance Scenarios**:

1. **Given** el repositorio `shoplab-infra`, **When** se añade `k8s/base/alerts/chat-slos-prometheusrule.yaml` (`PrometheusRule/chat-slos`, grupo `chat-slos`) con una regla por SLO (`ChatFirstTokenLatencySLOBreach`, `ChatTurnLatencySLOBreach`, `ChatErrorRateSLOBreach`, `ChatCostPerConversationSLOBreach`), **Then** `make check` (incluyendo `kustomize`, `kubeconform`, `policies` y `prom-rules`) pasa sin errores y `ServiceDown` sigue intacta y pasando `rules-tests/service-down.test.yaml`.
2. **Given** un escenario sintético en `rules-tests/chat-slos.test.yaml` donde cada SLI supera su umbral de forma sostenida durante su periodo `for` con tráfico suficiente (`>= 5` muestras en la ventana), **When** se ejecuta `promtool test rules`, **Then** cada alerta se dispara con las etiquetas (`severity`, `slo`, `service="chat-service"`) y anotaciones (`summary`, `description` citando `ShopLab · Chat SLOs`) esperadas.
3. **Given** el clúster en reposo (sin tráfico), con tráfico sano por debajo de los umbrales, con un pico breve menor que `for`, o con menos de 5 muestras en la ventana, **When** se evalúan las cuatro reglas, **Then** ninguna alerta se dispara (cero falsos positivos).
4. **Given** una ejecución simultánea de `make seed` o de indexación de documentos en `retrieval-service` que incrementa `litellm_spend_metric_total{api_key_alias="retrieval-dev"}`, **When** se evalúa `ChatCostPerConversationSLOBreach`, **Then** la alerta no se dispara porque solo mide el gasto atribuido a `api_key_alias=~"chat-.*"`.
5. **Given** el clúster local levantado con `make up OPTIONAL_COMPONENTS=grafana`, **When** se inspecciona Grafana (*Alerting → Alert rules*) y Prometheus (`/api/v1/rules`), **Then** las cuatro reglas de `chat-slos` aparecen visibles y activas sin configurar reglas Grafana-managed duplicadas.

---

### User Story 4 - Documentar la capacidad medida en hardware local y el impacto de GPU o modelo cloud (Priority: P2)

Como negocio o arquitecto de plataforma, quiero un documento versionado (`docs/capacidad-chat.md`) que registre la metodología, el hardware exacto, las versiones de servicios, los resultados medidos de la corrida de referencia (archivada en `load-tests/results/reference/`) y el análisis de qué cambiaría al pasar a una GPU dedicada o a un modelo cloud, dejando claramente separados los resultados de LAB-97 frente a la comparativa JDBC/R2DBC de LAB-141, para tomar decisiones fundadas de dimensionamiento y coste.

**Why this priority**: Los números sin contexto de hardware, configuración ni extrapolación a GPU/cloud no permiten a negocio estimar costes ni capacidad fuera de la máquina de desarrollo.

**Independent Test**: Revisar `docs/capacidad-chat.md` y la corrida de referencia en `load-tests/results/reference/` tras ejecutar la medición en el clúster local, confirmando que incluye hardware, versiones, tabla de capacidad por nivel de concurrencia, recalibración de umbrales `A comprobar`, comparativa estructurada local CPU / GPU dedicada / modelo cloud (TTFT, latencia, concurrencia, coste por conversación y cuellos de botella) y delimitación explícita respecto a LAB-141.

**Acceptance Scenarios**:

1. **Given** la ejecución de los perfiles `baseline`, `ramp` y `multi-turn` contra el clúster local (`make up OPTIONAL_COMPONENTS=grafana`), **When** se completa `docs/capacidad-chat.md`, **Then** documenta las especificaciones del equipo local (CPU, RAM, presencia o no de GPU/VRAM, Docker asignado, nodo Floci 8,8 GiB / 2 CPU), las versiones desplegadas (`chat-service`, `retrieval-service`, `gateway`, `litellm`, `ollama`, modelos `llama3.2:3b` y `bge-m3`, modo de persistencia activo) y la tabla de capacidad medida (VUs máximos estables dentro de SLO, punto de saturación, TTFT p50/p95, turno p50/p95, tasa de error y coste medio por conversación).
2. **Given** los resultados reales de la primera corrida local, **When** un umbral inicialmente marcado como `A comprobar` resulta demasiado estricto o laxo para el hardware real, **Then** el documento registra la calibración aplicada (o confirma el umbral inicial) y su trazabilidad al `run-id` archivado en `load-tests/results/reference/`.
3. **Given** la sección de escalado de `docs/capacidad-chat.md`, **When** negocio o ingeniería la consulta, **Then** detalla cuantitativamente (con supuestos explícitos y rangos) qué cambia en TTFT, latencia por turno, concurrencia simultánea, coste por conversación y cuellos de botella al mover la inferencia a: (a) GPU local/dedicada con Ollama/vLLM y (b) proveedor cloud vía `chat-cloud` en LiteLLM (`infra/litellm/config.yaml`), señalando qué límites se desplazan (p. ej. rate limits de proveedor, latencia de red, presupuesto real en USD y recursos del clúster).
4. **Given** las historias pendientes LAB-137, LAB-139 y LAB-141, **When** se lee `docs/capacidad-chat.md`, **Then** delimita explícitamente que LAB-97 mide la capacidad y SLOs extremo a extremo del chat en el estado actual (cuello de botella principal: inferencia LLM en Ollama) y que LAB-141 medirá específicamente la comparativa de persistencia JDBC vs R2DBC en `chat-service` y `retrieval-service`.

---

### Edge Cases

- **Sin tráfico o muestra insuficiente en Prometheus**: `histogram_quantile()` sobre `rate(...[5m])` sin muestras devuelve `NaN`, e `increase()` no cuenta el primer incremento al nacer una serie (LAB-65 D6). Todas las reglas de alerta exigen una guarda de tráfico mínimo (`>= 5` muestras en su ventana) para no producir falsos positivos ni `NaN` en alertas; los paneles de Grafana tratan 0 errores con tráfico como `0 %` en vez de `Sin datos`.
- **Diferencia entre TTFT del servidor y TTFT medido por k6**: `shoplab_chat_first_token_seconds` en `chat-service` mide solo turnos con recuperación que llaman al modelo (excluye `small_talk` y respuestas `fixed-message` sin contexto, `StreamChatUseCase.java` líneas 199-203). En k6, `prompts.json` etiqueta cada prompt (`policy`, `product`, `small_talk`) y la métrica `chat_ttft_ms` usada contra el SLO de TTFT registra únicamente turnos con recuperación real (`with_context` con evento `sources`), manteniendo coherencia con el servidor.
- **Errores a mitad del stream SSE**: un fallo del modelo tras emitir el primer token llega al cliente con HTTP `200` y un evento final `event: error` (sin `event: done`). Si k6 solo comprobara `status === 200`, los ignoraría. El parser `sse.js` inspecciona todos los eventos del cuerpo y marca como error cualquier respuesta sin `event: done` o con `event: error`.
- **Cancelaciones del cliente vs errores del servicio**: las cancelaciones de cliente (`outcome="cancelled"`) no cuentan como fallo del servidor en el SLO de tasa de error de Prometheus (`outcome!="cancelled"` en el denominador). En k6, un timeout de petición del cliente (por superar el timeout de k6 o el de 60 s del servidor) sí cuenta como error E2E de la corrida.
- **Resolución de `shoplab.localtest.me` desde un contenedor Docker de k6**: `*.localtest.me` resuelve a `127.0.0.1`, que dentro de un contenedor es el propio contenedor y no el host. El envoltorio `run-chat-load.sh` pasa `--add-host=shoplab.localtest.me:host-gateway` cuando ejecuta k6 en Docker contra el clúster local, garantizando que el Ingress reciba `Host: shoplab.localtest.me` y enrute `/api/chat` al gateway.
- **Retención de 6 h en `dev` y Grafana opcional (LAB-150)**: en el clúster `dev` Prometheus retiene 6 h sin volumen y Grafana no se instala por defecto (`make up OPTIONAL_COMPONENTS=grafana`). Las alertas (`PrometheusRule`) evalúan sobre ventanas de 5–15 m y funcionan siempre con Prometheus + Alertmanager incluso sin Grafana; los resultados históricos por ejecución se guardan en disco (`load-tests/results/`) para no depender de la retención de 6 h.
- **Múltiples `PrometheusRule` en `shoplab-infra/scripts/prom-rules.sh`**: el script actual usa `yq eval --no-doc 'select(.kind == "PrometheusRule") | .spec'`, lo que produciría YAML con claves `groups:` duplicadas si existen dos `PrometheusRule` en el overlay `dev`. Se actualiza el script para fusionar `.spec.groups` de todas las `PrometheusRule` en un único documento `groups: [...]` antes de ejecutar `promtool check rules` y `promtool test rules`.
- **Base de conocimiento o catálogo sin sembrar**: si `data/kb` no está indexado, todas las preguntas caerían en `no_context` (`fixed-message` en ~20 ms sin llamar a Ollama), falseando por completo la prueba de carga. El pre-flight de `run-chat-load.sh` envía una pregunta de control de política y falla antes de arrancar k6 si no recibe `event: sources` y `event: token` + `event: done`.
- **Presupuesto diario de LiteLLM (`$5.00 USD / 1d` en `chat-dev`)**: aunque una corrida local típica de 200 turnos cuesta ~$0.07 USD de referencia (~1.4 % del presupuesto diario), el disyuntor de k6 detiene la prueba de inmediato ante cualquier `429 SLHD_CHAT_00007` para no dejar inservible la clave del chat el resto del día.
- **Aislamiento de datos reales en PostgreSQL**: los perfiles stateless (`smoke`, `baseline`, `ramp`) no envían `conversationId` y no escriben en `chat.conversation_turn`; el perfil `multi-turn` limpia sus propios `conversation_id` al terminar usando exclusivamente la lista exacta de `conversation-ids.txt`.
- **No solapamiento con LAB-141**: cualquier medición en LAB-97 registra el modo de persistencia activo (`jdbc` o `r2dbc`) y las etiquetas de imagen desplegadas, pero no compara modos de persistencia ni exige migración R2DBC previa.

## Clarifications

### Session 2026-12-29 (decidido por el coordinador)

Decisiones explícitas confirmadas por el coordinador para cerrar el alcance y el diseño de LAB-97:

1. **Mecanismo de alertas**: las alertas de SLO se implementan únicamente como `PrometheusRule` en `shoplab-infra`, coherente con `ServiceDown` y validadas con `make prom-rules` (`promtool check rules` y `promtool test rules`). No se añaden reglas Grafana-managed aparte; las alertas disparan en Prometheus/Alertmanager y se visualizan en Grafana Alerting al activar `OPTIONAL_COMPONENTS=grafana`.
2. **SLO de coste por conversación sin tocar `shoplab-chat-service`**: respetando ADR-0042 (sin `conversation_id` en Prometheus) y sin cambios en `shoplab-chat-service`, Prometheus y las alertas usan el coste medio de referencia por conversación de `N` turnos (`N` documentado y configurable; se adopta `N = 3` y solo el gasto `api_key_alias=~"chat-.*"` para no disparar falsos positivos al ejecutar `make seed`/indexación en `retrieval-*`, cuyo coste de embedding por consulta es `< 1 %`), mientras que los resultados de k6 reportan el coste exacto de cada corrida.
3. **Dashboard nuevo y preservación de los existentes**: se añade un dashboard dedicado `ShopLab · Chat SLOs` en `shoplab-helpdesk/infra/observability/dashboards/chat-slos.json` (registrado en `infra/observability/kustomization.yaml`) sin tocar `health.json`, `llm-cost.json`, `http.json`, `jvm.json` ni `pods.json`.
4. **Umbrales iniciales y recalibración**: no hay objetivos de negocio predefinidos; la spec propone objetivos iniciales razonados, marca como **`A comprobar`** todo lo dependiente del hardware local y deja explícito que se recalibran tras la primera medición real.
5. **Frontera con LAB-141**: se evita todo solapamiento con LAB-141 (comparativa de rendimiento JDBC vs R2DBC tras LAB-137/LAB-139).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La especificación y `shoplab-helpdesk/docs/capacidad-chat.md` MUST definir formalmente los cuatro SLOs del chat: (1) tiempo al primer token p95 (`TTFT`), (2) latencia p95 por turno completado, (3) tasa de error del chat (pre-stream y mid-stream) y (4) coste de referencia por conversación de `N = 3` turnos, indicando para cada uno SLI en Prometheus, SLI en k6, umbral inicial propuesto, marca **`A comprobar`** en todo parámetro dependiente del hardware local y referencia esperada para GPU/cloud.
- **FR-002**: Todos los SLIs de Prometheus MUST reutilizar exclusivamente métricas ya expuestas tras LAB-65 (`shoplab_chat_first_token_seconds_bucket`, `shoplab_chat_response_seconds_bucket`, `shoplab_chat_response_seconds_count`, `shoplab_chat_turns_total`, `litellm_spend_metric_total` y, como diagnóstico de apoyo, `spring_cloud_gateway_requests_seconds_count`), sin modificar `shoplab-chat-service`, sin duplicar contadores y respetando ADR-0042.
- **FR-003**: `shoplab-helpdesk` MUST incluir el dashboard `infra/observability/dashboards/chat-slos.json` (`uid: "shoplab-chat-slos"`, `title: "ShopLab · Chat SLOs"`) que cumpla `infra/observability/check-dashboards.sh` y se registre en `infra/observability/kustomization.yaml` (6 `ConfigMap` totales), sin modificar `health.json`, `llm-cost.json`, `http.json`, `jvm.json` ni `pods.json`.
- **FR-004**: `shoplab-helpdesk` MUST proporcionar la suite de pruebas de carga k6 bajo `load-tests/` (`load-tests/k6/chat-load.js`, `load-tests/k6/lib/sse.js`, `load-tests/k6/prompts.json`, `load-tests/scripts/run-chat-load.sh`, `load-tests/scripts/cleanup-load-turns.sh`, `load-tests/README.md`) y el target `make load-test` en `Makefile`, ejecutable contra el clúster local (`make up`, por defecto `http://shoplab.localtest.me:8080`) y opcionalmente contra compose (`make up-all`, `http://localhost:8080`), usando una imagen Docker `grafana/k6:<version-fija>` (nunca `:latest`) o binario local k6.
- **FR-005**: La suite k6 MUST soportar cuatro perfiles acotados (`smoke`, `baseline`, `ramp`, `multi-turn`), validar el contrato SSE completo (`event: token`, `event: sources` cuando corresponda, `event: done`, detección de `event: error` mid-stream), ejecutar pre-flight + calentamiento de Ollama antes de medir e incluir disyuntores (`abortOnFail` ante tasa de error excesiva o `429 SLHD_CHAT_00007`) para no agotar Ollama ni el presupuesto diario de LiteLLM.
- **FR-006**: Cada ejecución de `make load-test` MUST guardar sus resultados en una carpeta única `load-tests/results/runs/<YYYYMMDD-HHMMSS>-<profile>/` con `summary.json`, `k6-raw-summary.json` y `report.md` (más `conversation-ids.txt` en `multi-turn`), incluyendo metadatos del entorno, percentiles de TTFT y latencia, tasa de error, throughput, coste exacto de la corrida calculado desde Prometheus (`litellm_spend_metric_total{api_key_alias=~"chat-.*"}`) y veredicto frente a los 4 SLOs. `.gitignore` MUST ignorar `load-tests/results/runs/*` (salvo `.gitkeep`) y permitir versionar las corridas curadas de referencia en `load-tests/results/reference/`.
- **FR-007**: La prueba de carga MUST proteger los datos reales: usar solo prompts sintéticos públicos sobre `data/kb/` y catálogo Olist sin PII; omitir `conversationId` en `smoke`, `baseline` y `ramp` para no escribir en `chat.conversation_turn`; y en `multi-turn`, registrar los `conversation_id` sintéticos generados y eliminarlos al terminar con `cleanup-load-turns.sh` (activado por defecto con `LOAD_CLEANUP=1`).
- **FR-008**: `shoplab-infra` MUST añadir `k8s/base/alerts/chat-slos-prometheusrule.yaml` (`PrometheusRule/chat-slos`, grupo `chat-slos`), registrarlo en `k8s/base/alerts/kustomization.yaml`, definir las cuatro alertas de ruptura de SLO (`ChatFirstTokenLatencySLOBreach`, `ChatTurnLatencySLOBreach`, `ChatErrorRateSLOBreach`, `ChatCostPerConversationSLOBreach`) con guarda de tráfico mínimo (`>= 5` muestras), y no modificar `ServiceDown` (`k8s/base/alerts/prometheusrule.yaml`).
- **FR-009**: `shoplab-infra` MUST actualizar `scripts/prom-rules.sh` para fusionar `.spec.groups` de todas las `PrometheusRule` renderizadas del overlay `dev` en un único YAML válido para `promtool`, y añadir `rules-tests/chat-slos.test.yaml` cubriendo disparo, recuperación, picos breves menores a `for`, reposo/bajo tráfico y aislamiento respecto al gasto de `retrieval-*`.
- **FR-010**: `shoplab-helpdesk/docs/capacidad-chat.md` MUST documentar los 4 SLOs, el hardware local exacto, la capacidad medida de la corrida de referencia (archivada en `load-tests/results/reference/`), la calibración final de umbrales tras la medición, el análisis de qué cambiaría con GPU dedicada o modelo cloud (TTFT, latencia, concurrencia, coste y cuellos de botella) y la delimitación explícita respecto a LAB-141. `docs/observabilidad.md` (helpdesk), `README.md` (helpdesk) y `docs/observability.md` (infra) MUST actualizarse en coherencia.
- **FR-011**: Las pruebas de carga k6 MUST NOT ejecutarse en CI de GitHub Actions; la validación en CI de `shoplab-helpdesk` MUST limitarse a comprobaciones estáticas rápidas (`check-dashboards.sh`, `kubectl kustomize infra/observability` con 6 ConfigMaps, validez JSON de `prompts.json` y sintaxis de scripts shell en `load-tests/scripts/`).

### Key Entities

- **Chat SLO Definition**: especificación de cada uno de los 4 objetivos (`ttft_p95`, `turn_latency_p95`, `error_rate`, `cost_per_conversation`), con SLI PromQL, SLI k6, ventana, muestra mínima, umbral inicial (marcado `A comprobar` si depende del hardware), severidad y referencia GPU/cloud.
- **Load Test Profile**: configuración acotada de ejecución k6 (`smoke`, `baseline`, `ramp`, `multi-turn`) con VUs/etapas, duración, `think time`, modo de memoria (`stateless` vs `multi-turn` con `N = 3`) y umbrales/disyuntor `abortOnFail`.
- **Load Test Run Artifact**: directorio inmutable por ejecución (`load-tests/results/runs/<run-id>/`, y copia curada en `load-tests/results/reference/`) compuesto por `summary.json`, `k6-raw-summary.json`, `report.md` y (si aplica) `conversation-ids.txt`.
- **Chat SLO Alert Rule**: regla de alerta dentro de `PrometheusRule/chat-slos` en `shoplab-infra`, evaluada por Prometheus, enrutada a Alertmanager y visible en Grafana Alerting (`OPTIONAL_COMPONENTS=grafana`), respaldada por casos unitarios en `rules-tests/chat-slos.test.yaml`.
- **Capacity Report**: documento `docs/capacidad-chat.md` que vincula la corrida de referencia, el hardware local, la capacidad sostenible medida y el análisis comparativo local CPU vs GPU dedicada vs modelo cloud.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001** (`shoplab-helpdesk`, estático): `bash infra/observability/check-dashboards.sh` pasa con 6 dashboards válidos, `kubectl kustomize infra/observability` genera 6 `ConfigMap` con `grafana_dashboard: "1"`, `prompts.json` es JSON válido y `bash -n load-tests/scripts/*.sh` pasa sin errores; los 5 dashboards previos permanecen intactos.
- **SC-002** (`shoplab-infra`, estático): `make check` pasa íntegramente (incluyendo `kustomize`, `kubeconform`, `policies` y `prom-rules` ejecutando `promtool check rules` y `promtool test rules` sobre `service-down.test.yaml` y `chat-slos.test.yaml`).
- **SC-003** (`dev`, `make up OPTIONAL_COMPONENTS=grafana`): el dashboard `ShopLab · Chat SLOs` carga sin pasos manuales, las 4 reglas del grupo `chat-slos` aparecen en Prometheus (`/api/v1/rules`) y en Grafana (*Alerting → Alert rules*), y en reposo 0 alertas de `chat-slos` están disparadas.
- **SC-004** (ejecución k6 contra el clúster local): `make load-test LOAD_PROFILE=smoke` y las corridas `baseline`, `ramp` y `multi-turn` terminan de forma reproducible, generan su carpeta propia en `load-tests/results/runs/<run-id>/` con `summary.json`, `k6-raw-summary.json` y `report.md` completos (incluyendo TTFT, p95 de turno, tasa de error HTTP+SSE y coste exacto de la corrida), y no dejan filas residuales en `chat.conversation_turn` tras `LOAD_CLEANUP=1`.
- **SC-005** (verificación de disparo de alerta SLO en `dev`): provocando una degradación controlada en local (p. ej. umbral temporal o inyección de fallo controlado / sobrecarga `ramp` documentada en `quickstart.md`), al menos una alerta de `chat-slos` pasa a estado `pending`/`firing` en Prometheus/Alertmanager y aparece reflejada en Grafana Alerting, y vuelve a `inactive` al cesar la degradación.
- **SC-006** (capacidad documentada): `docs/capacidad-chat.md` contiene los valores medidos en el hardware local trazables a una corrida archivada en `load-tests/results/reference/`, actualiza los umbrales inicialmente marcados `A comprobar` si la medición lo exige, incluye la tabla comparativa local CPU / GPU dedicada / modelo cloud y delimita claramente el alcance frente a LAB-141.

## Out of Scope / Fronteras explícitas

- **Cambios en servicios Java o Python** (`shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-gateway`, `shoplab-catalog-service`, `shoplab-eval-service`, `shoplab-ingest`, `shoplab-ml-service`, `shoplab-rerank-service`): no se añaden métricas ni endpoints nuevos.
- **Comparativa de rendimiento JDBC vs R2DBC (LAB-141)**: LAB-97 no migra persistencia, no alterna `shoplab.persistence.mode` y no mide pools R2DBC/Hikari ni búsquedas aisladas de `retrieval-service` (LAB-137/139/141).
- **Reglas Grafana-managed ni receptores externos de notificación** (Slack, correo, PagerDuty): las alertas viven como `PrometheusRule` en `shoplab-infra`, entregadas a Alertmanager y visibles en Grafana Alerting sin receptores externos (coherente con ADR-0009 y LAB-102).
- **Modificación de dashboards de LAB-102 o LAB-65**: `http.json`, `jvm.json`, `pods.json`, `health.json` y `llm-cost.json` no se tocan.
- **Ejecución de pruebas de carga en CI o contra modelos cloud de pago**: k6 corre manualmente en local contra el entorno local con Ollama; el análisis cloud es de modelado/capacidad sin gastar dinero real en CI.
- **Aumento de retención de Prometheus en `dev` ni volumen persistente**: se mantiene la retención de 6 h sin PVC en el clúster local (LAB-65 / LAB-150).

## Assumptions

- **LAB-65 integrada y verificada en `dev`**: tanto `shoplab-helpdesk` (`health.json`, `llm-cost.json`, callback `prometheus` en LiteLLM, ADR-0042) como `shoplab-infra` (`ServiceMonitor/litellm`, `NetworkPolicy` `litellm-ingress`) están fusionadas en `main`.
- **Entorno de comprobación**: el clúster local de `dev` se levanta con `make up` (y `OPTIONAL_COMPONENTS=grafana` para verificar dashboards y vista de alertas en Grafana) y dispone de los datos sembrados (`make seed`) antes de lanzar `make load-test`.
- **TTFB de SSE equivale a TTFT cliente en `POST /api/chat`**: verificado en `StreamChatUseCase.java` (`shoplab-chat-service` v0.6.0), el primer bloque emitido al flujo SSE combina `sources` + el primer `token` en el instante en que el modelo entrega su primer fragmento, permitiendo medir TTFT con `grafana/k6` estándar sin compilaciones personalizadas (`xk6-sse`).
- **Precios de referencia de LiteLLM**: el coste por conversación usa las tarifas de referencia configuradas en `infra/litellm/config.yaml` (`$0.15 / 1M` tokens de entrada y `$0.60 / 1M` tokens de salida para `chat`), que no representan gasto monetario real en Ollama pero permiten medir y alertar sobre coste de forma homogénea con modelos cloud.
