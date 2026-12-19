# Feature Specification: Paneles de salud y coste (Prometheus + Grafana)

**Feature Branch**: `feature/LAB-65-health-cost-dashboards`

**Created**: 2026-12-13

**Status**: Draft

**Input**: Jira LAB-65 ("F6-07 Paneles de salud y coste (Prometheus + Grafana)"): "Como operador, quiero paneles de salud y coste. Criterios de aceptación: Prometheus + Grafana: latencia p95, errores, lag de consumidores Kafka; Tokens y coste por día. Depende de: LAB-84, LAB-102, LAB-104 (las tres en Listo). De esta historia depende LAB-97 (SLOs y carga)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ver la salud operativa unificada de los servicios (Priority: P1)

Como operador, quiero abrir un único panel de salud en Grafana que muestre la disponibilidad, la latencia p95 y la tasa de errores de los servicios de ShopLab, para detectar degradaciones sin recorrer cada servicio en el panel base por aplicación.

**Why this priority**: Es la vista de primer nivel para operar la plataforma en local (`docker compose --profile observability`) y en el clúster (`make up OPTIONAL_COMPONENTS=grafana`), y complementa los paneles por servicio de LAB-102 (`http.json`, `jvm.json`, `pods.json`) sin modificarlos.

**Independent Test**: Levantar el entorno local con observabilidad, generar tráfico por el gateway y comprobar que `ShopLab · Health` muestra disponibilidad, latencia p95 y errores de los servicios con tráfico.

**Acceptance Scenarios**:

1. **Given** el stack de observabilidad activo y los servicios en ejecución, **When** el operador abre `ShopLab · Health`, **Then** ve el estado `up` de `gateway`, `chat-service`, `retrieval-service`, `eval-service`, `catalog-service`, `ingest` y `litellm`.
2. **Given** peticiones de negocio recientes por el gateway, incluidas las del catálogo, **When** se consulta la latencia p95, **Then** hay una serie por cada servicio Java con tráfico (incluidos `gateway` y `catalog-service`), por cada ruta del gateway y, si hubo tráfico, la de ingesta y la del chat (respuesta y primer token).
3. **Given** un servicio con peticiones y algún 5xx y otro con peticiones y ninguno, **When** se consulta el porcentaje de errores, **Then** el primero muestra su porcentaje y el segundo muestra `0`.
4. **Given** los paneles base de LAB-102 ya aprovisionados, **When** se despliega LAB-65, **Then** `http.json`, `jvm.json` y `pods.json` no cambian.

---

### User Story 2 - Exponer y visualizar tokens y coste diario de LLM (Priority: P1)

Como operador, quiero ver los tokens (entrada, salida y total) y el coste de referencia por día en Grafana, desglosados por modelo y consumidor, para controlar el gasto del gateway de modelos sin consultar su base de datos ni sus logs.

**Why this priority**: Ningún servicio exporta hoy métricas de tokens ni coste a Prometheus (`chat-service` las envía a Langfuse y `litellm` solo escribe logs JSON). Sin la exportación Prometheus del gateway de modelos (LAB-84), el criterio «Tokens y coste por día» no tiene datos.

**Independent Test**: En local, hacer dos llamadas al gateway de modelos separadas por más de un intervalo de recogida y comprobar que `ShopLab · LLM & Cost` muestra tokens y coste.

**Acceptance Scenarios**:

1. **Given** LiteLLM con la exportación Prometheus y recogido por Prometheus, **When** se ejecuta una petición de chat o de embeddings, **Then** `/metrics/` publica los contadores de peticiones, tokens (entrada, salida, total) y gasto con el nombre lógico del modelo (`requested_model`) y el consumidor (`api_key_alias`).
2. **Given** una serie que ya existe (una petición anterior del mismo consumidor y modelo), **When** se hace otra petición y pasa una recogida, **Then** los paneles «últimas 24 h» de tokens y coste muestran un valor mayor que `0`.
3. **Given** una sola petición tras arrancar LiteLLM, **When** se abre el dashboard, **Then** los paneles «acumulado desde el arranque» muestran sus tokens y su coste, aunque los de «últimas 24 h» sigan en `0`.
4. **Given** el entorno local (retención de 15 días), **When** se consulta la serie por día, **Then** cada punto es el consumo de las 24 h anteriores a su marca (UTC). **Given** el clúster `dev` (retención de 6 h, sin volumen), **Then** los mismos paneles muestran como mucho las últimas 6 h y lo dice su descripción.
5. **Given** llamadas fallidas o que caen al modelo de respaldo, **When** se consulta la salud del gateway de modelos, **Then** se ven los errores por modelo y código, y los fallbacks por modelo de origen y destino.

---

### Edge Cases

- **Sin tráfico de negocio**: las peticiones a `/actuator/*` no cuentan para p95 ni errores. Un servicio sin otro tráfico no aparece en esos paneles («sin datos»), sin `NaN`.
- **Primera muestra de una serie**: `increase()` no cuenta el valor con el que nace un contador. La primera petición de cada combinación de etiquetas tras arrancar LiteLLM no aparece en los paneles de incremento; sí en los acumulados.
- **Valores de `increase()`**: Prometheus extrapola; el valor de un panel no tiene que coincidir con la suma exacta de tokens.
- **Fallback**: el gasto y los tokens de una petición atendida por el respaldo salen con `requested_model="chat-fallback"`; la métrica de peticiones la cuenta como `chat`.
- **Retención corta en `dev`**: máximo 6 h y se pierde al reiniciar Prometheus. Aceptado; no se cambia la retención ni se añade volumen.
- **Secretos y cardinalidad**: `/metrics/` no publica prompts, respuestas, claves en claro ni su hash, ni la IP, el agente de usuario o el identificador de conversación del llamante.
- **Coexistencia con LAB-134**: LAB-134 añade un panel R2DBC a `jvm.json`; LAB-65 no toca ese archivo.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `shoplab-helpdesk` MUST incluir `infra/observability/dashboards/health.json` (`uid: shoplab-health`, título `ShopLab · Health`) con disponibilidad (`up`), latencia p95 por servicio y por ruta del gateway, tasa y porcentaje de errores, y latencia del chat (`shoplab_chat_response_seconds`, `shoplab_chat_first_token_seconds`).
- **FR-002**: `shoplab-helpdesk` MUST incluir `infra/observability/dashboards/llm-cost.json` (`uid: shoplab-llm-cost`, título `ShopLab · LLM & Cost`) con tokens (entrada, salida, total) y coste de referencia en las últimas 24 h, por día y acumulados desde el arranque, desglose por modelo y consumidor, y salud del gateway de modelos (peticiones, p95, errores y fallbacks).
- **FR-003**: Ambos dashboards MUST cumplir `infra/observability/check-dashboards.sh` y registrarse en `infra/observability/kustomization.yaml`.
- **FR-004**: `infra/litellm/config.yaml` (y su copia en `shoplab-infra`) MUST activar el callback `prometheus` sin quitar `shoplab_callbacks.shoplab_logger`, fijar `require_auth_for_metrics_endpoint: false` y excluir con `prometheus_exclude_labels` las etiquetas `hashed_api_key`, `client_ip`, `user_agent`, `user`, `user_email`, `end_user`, `api_base` y `route`.
- **FR-005**: Prometheus MUST recoger `litellm:4000/metrics/` en local (`prometheus.yml`) y en el clúster (`ServiceMonitor`), y la `NetworkPolicy` `litellm-ingress` MUST admitir al Prometheus del namespace `monitoring`.
- **FR-006**: LAB-65 MUST NOT modificar `http.json`, `jvm.json` ni `pods.json`, ni añadir alertas de SLO o pruebas de carga (LAB-97).
- **FR-007**: El «lag de consumidores Kafka» queda **aplazado a F4** y fuera de LAB-65; no se añaden paneles, brokers ni exportadores.
- **FR-008**: `shoplab-gateway` MUST publicar histogramas de `http.server.requests` y `spring.cloud.gateway.requests` y la etiqueta `application`; `shoplab-catalog-service` MUST publicar histogramas de `http.server.requests`.
- **FR-009**: `docker-compose.yml` MUST publicar el puerto de LiteLLM solo en `127.0.0.1`.
- **FR-010**: La decisión de exponer `/metrics/` sin autenticación MUST quedar escrita en un ADR, y la documentación de observabilidad y del gateway de modelos MUST reflejar los cambios.

### Key Entities

- **Dashboard de salud (`ShopLab · Health`)**: vista agregada sobre `up`, `http_server_requests_seconds_*`, `spring_cloud_gateway_requests_seconds_bucket`, `ingest_*` y `shoplab_chat_*`.
- **Dashboard de LLM y coste (`ShopLab · LLM & Cost`)**: consumo, coste y salud del gateway de modelos sobre las métricas de LiteLLM.
- **Recogida de LiteLLM**: job local y `ServiceMonitor` sobre el puerto `4000`, ruta `/metrics/`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `bash infra/observability/check-dashboards.sh` pasa y `kubectl kustomize infra/observability` genera 5 `ConfigMap`.
- **SC-002** (local): los targets `litellm`, `gateway`, `chat-service`, `retrieval-service`, `eval-service`, `catalog-service` e `ingest` están `UP` en menos de 60 s desde que sus contenedores están sanos, y Grafana carga los dos dashboards sin pasos manuales.
- **SC-003** (local): tras una petición al gateway de modelos, los paneles acumulados muestran tokens y coste mayores que `0` en menos de 2 minutos; tras una segunda petición igual, hecha al menos 30 s después, los paneles «últimas 24 h» también.
- **SC-004** (local): la consulta por día con paso `1d` devuelve un valor para el día en el que se hicieron las peticiones de SC-003. El valor diario solo se comprueba en local.
- **SC-005** (local): con peticiones a `/api/catalog/categories` por el gateway durante al menos 1 minuto, el p95 devuelve series para `application="gateway"`, `application="catalog-service"` y `routeId="catalog"`.
- **SC-006** (local): `http://<IP de red de la máquina>:4000` rechaza la conexión, `http://localhost:4000` responde, y `/metrics/` no contiene ninguna de las etiquetas excluidas.
- **SC-007** (`shoplab-infra`): `make check` pasa.
- **SC-008** (`dev`): con `make up OPTIONAL_COMPONENTS=grafana`, el target `litellm` está `UP`, los dos dashboards cargan y los paneles muestran datos de las últimas 6 h como mucho.

## Out of Scope / Criterios aplazados

- **Lag de consumidores Kafka (aplazado a F4)**: ni `shoplab-helpdesk`, ni `shoplab-infra`, ni los servicios `shoplab-*` tienen brokers, productores o consumidores de Kafka (`docker-compose.yml` mantiene `# kafka reservado, sin servicios todavia (F4)`). Aplazado por decisión explícita.
- **SLOs, alertas de SLO y carga k6**: LAB-97.
- **Historial de coste de más de 6 h en `dev`**: no se cambia la retención ni se añade volumen.
- **Métricas de `ml-service` y `rerank-service`**: Prometheus no los recoge hoy y LAB-65 no lo añade.

## Assumptions

- **LiteLLM es la única fuente de tokens y coste**: las llamadas a modelos de `chat-service`, `retrieval-service` y el job de evaluación pasan por `litellm` (LAB-84), con los precios de referencia de `infra/litellm/config.yaml`. `ingest` y `eval-service` no llaman a modelos. No se duplican contadores en los servicios.
- **LiteLLM no exige licencia para `/metrics`**: comprobado ejecutando `1.110.2` (compose) y `v1.109.1` (clúster); ver `research.md` D3.
