# Feature Specification: Paneles de salud y coste (Prometheus + Grafana)

**Feature Branch**: `feature/LAB-65-health-cost-dashboards`

**Created**: 2026-12-13

**Status**: Draft

**Input**: Jira LAB-65 ("F6-07 Paneles de salud y coste (Prometheus + Grafana)"): "Como operador, quiero paneles de salud y coste. Criterios de aceptación: Prometheus + Grafana: latencia p95, errores, lag de consumidores Kafka; Tokens y coste por día. Depende de: LAB-84, LAB-102, LAB-104 (las tres en Listo). De esta historia depende LAB-97 (SLOs y carga)."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ver la salud operativa unificada de los servicios (Priority: P1)

Como operador, quiero abrir un único panel de salud en Grafana que muestre la disponibilidad, la latencia p95 y la tasa de errores de todos los servicios de ShopLab, para detectar degradaciones sin recorrer cada servicio uno a uno en el panel base por aplicación.

**Why this priority**: Es la vista de primer nivel para operar la plataforma en local (`docker compose --profile observability`) y en el clúster (`make up OPTIONAL_COMPONENTS=grafana`), y complementa los paneles por servicio de LAB-102 (`http.json`, `jvm.json`, `pods.json`) sin modificarlos.

**Independent Test**: Levantar el entorno con observabilidad (`docker compose --profile observability up -d` o `make up OPTIONAL_COMPONENTS=grafana`), generar tráfico contra el gateway/chat y comprobar que el panel `ShopLab · Health` muestra disponibilidad, latencia p95 y errores 5xx/fallos para los servicios activos.

**Acceptance Scenarios**:

1. **Given** el stack de observabilidad activo y los servicios de ShopLab en ejecución, **When** el operador abre el dashboard `ShopLab · Health` en Grafana, **Then** visualiza el estado `up` de cada servicio recogido por Prometheus (`gateway`, `chat-service`, `retrieval-service`, `eval-service`, `catalog-service`, `ingest`, `litellm`).
2. **Given** peticiones procesadas a través del gateway y los servicios Java/Python, **When** se consulta el panel de latencia p95 en `ShopLab · Health`, **Then** se muestra la latencia p95 por servicio (usando los histogramas HTTP de Micrometer/Gateway y la latencia de respuesta del chat e ingesta).
3. **Given** peticiones que producen errores HTTP 5xx o fallos de negocio/modelo, **When** se consulta el panel de errores en `ShopLab · Health`, **Then** se muestra la tasa y el porcentaje de errores por servicio.
4. **Given** los paneles base de LAB-102 (`http.json`, `jvm.json`, `pods.json`) ya aprovisionados, **When** se despliega LAB-65, **Then** dichos paneles permanecen intactos (sin conflictos con LAB-134).

---

### User Story 2 - Exponer y visualizar tokens y coste diario de LLM (Priority: P1)

Como operador, quiero ver el consumo de tokens (entrada, salida y total) y el coste de referencia por día en Grafana, desglosado por modelo y consumidor, para controlar el gasto del gateway de modelos sin consultar manualmente la base de datos o los logs de LiteLLM.

**Why this priority**: Ningún servicio exporta hoy métricas de tokens ni coste a Prometheus (`chat-service` las envía a Langfuse por OTLP y `litellm` solo emite logs JSON por stdout). Sin habilitar la exportación Prometheus en el gateway de modelos (LAB-84), el criterio de aceptación «Tokens y coste por día» no tiene datos reales.

**Independent Test**: Habilitar el callback de Prometheus en LiteLLM, recoger `/metrics` desde Prometheus, realizar una llamada de chat o embeddings a través del gateway y comprobar que las series de tokens y gasto aparecen en Prometheus y se grafican en `ShopLab · LLM & Cost`.

**Acceptance Scenarios**:

1. **Given** el gateway LiteLLM configurado con exportación Prometheus y recogido por Prometheus (compose y `ServiceMonitor` en clúster), **When** se ejecuta una petición de chat o embeddings, **Then** `/metrics` de LiteLLM expone contadores de peticiones, tokens (entrada/salida) y gasto acumulado con etiquetas de modelo y consumidor/clave.
2. **Given** llamadas exitosas y fallidas al gateway en el último día, **When** el operador abre el dashboard `ShopLab · LLM & Cost` en Grafana, **Then** visualiza tokens por día (entrada, salida y total), coste de referencia por día (USD), tasa de peticiones, latencia p95 y errores/fallbacks del gateway.
3. **Given** que en local la retención por defecto de Prometheus en clúster `dev` es de 6 horas y en compose de 15 días, **When** el dashboard calcula los agregados diarios con `increase(...[24h])` (o ventana seleccionable), **Then** muestra el acumulado disponible en la ventana de retención sin fallar si la serie tiene menos de 24 horas de antigüedad.

---

### User Story 3 - Preparar la visibilidad de lag de consumidores Kafka (Priority: P2)

Como operador, quiero contar con el panel de lag de consumidores Kafka en el dashboard de salud, para que cuando la fase F4 incorpore Kafka y su exportador no sea necesario rediseñar los paneles.

**Why this priority**: Al auditar los repositorios actuales (`shoplab-helpdesk`, `shoplab-infra` y `shoplab-*`) se comprobó que Kafka aún no está desplegado (`docker-compose.yml` marca `# kafka reservado, sin servicios todavia (F4)` y ningún servicio tiene productores/consumidores). Incluir la consulta estándar sin desplegar infraestructura de Kafka evita ampliar el alcance fuera de fase y deja el contrato listo.

**Independent Test**: Validar que el JSON de `ShopLab · Health` pasa `check-dashboards.sh` y contiene el panel de lag con la métrica estándar `kafka_consumergroup_lag` y un mensaje claro de estado vacío mientras no haya brokers Kafka activos.

**Acceptance Scenarios**:

1. **Given** el entorno actual sin servicios Kafka activos, **When** el operador abre `ShopLab · Health`, **Then** el panel «Lag de consumidores Kafka» muestra estado «Sin datos (Kafka pendiente de F4)» sin errores de sintaxis PromQL ni alertas falsas.
2. **Given** un entorno futuro (F4) con un exportador de Kafka recogido por Prometheus exponiendo `kafka_consumergroup_lag`, **When** existen mensajes pendientes en un grupo de consumidores, **Then** el panel grafica el lag máximo por `consumergroup` y `topic` automáticamente.

---

### Edge Cases

- **Sin tráfico reciente en un servicio**: Las expresiones PromQL de tasa/porcentaje y p95 devuelven vacío o `0` de forma controlada (`or vector(0)` donde aplica) sin romper el panel con `NaN` en tarjetas de resumen.
- **Retención corta en clúster dev (6 h)**: `increase(metric[24h])` en Prometheus devuelve el incremento sobre los datos presentes dentro de la ventana de retención; se documenta en la descripción del panel que en `dev` el máximo histórico es 6 h.
- **Modelos locales (Ollama) con coste de referencia**: LiteLLM calcula el coste usando `input_cost_per_token` y `output_cost_per_token` definidos en `infra/litellm/config.yaml` (precios de referencia, no facturación real). Si un modelo no tiene precio configurado, su coste es `0` mientras los tokens sí se contabilizan.
- **Secretos y cardinalidad**: Las métricas de Prometheus de LiteLLM no deben incluir prompts, respuestas ni claves API en texto plano (solo alias/identificador de clave o `model` y `model_group`).
- **Coexistencia con LAB-134**: LAB-134 añade un panel R2DBC al dashboard base de LAB-102; LAB-65 no modifica `http.json`, `jvm.json` ni `pods.json`.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El repositorio `shoplab-helpdesk` MUST incluir un nuevo dashboard `infra/observability/dashboards/health.json` (`uid: shoplab-health`, título `ShopLab · Health`) con paneles de disponibilidad (`up`), latencia p95 por servicio, tasa/porcentaje de errores por servicio, latencia de pipeline de chat (`chat_response_seconds`, `chat_first_token_seconds`) y un panel de lag de consumidores Kafka (`kafka_consumergroup_lag`).
- **FR-002**: El repositorio `shoplab-helpdesk` MUST incluir un nuevo dashboard `infra/observability/dashboards/llm-cost.json` (`uid: shoplab-llm-cost`, título `ShopLab · LLM & Cost`) con paneles de tokens por día (entrada, salida, total), coste de referencia por día (USD), desglose por modelo y consumidor, y salud del gateway LiteLLM (tasa de peticiones, latencia p95, errores).
- **FR-003**: Ambos dashboards MUST cumplir las reglas de `infra/observability/check-dashboards.sh` (variable `datasource` de tipo `prometheus`, sin UIDs de datasource fijados, `uid` y `title` únicos) y registrarse en `infra/observability/kustomization.yaml` para sincronizarse vía Argo CD (`shoplab-observability`).
- **FR-004**: El gateway LiteLLM (`infra/litellm/config.yaml` en `shoplab-helpdesk` y su copia sincronizada en `shoplab-infra/k8s/base/litellm/files/config.yaml`) MUST habilitar la exportación de métricas Prometheus (`/metrics`) conservando el callback JSON `shoplab_callbacks.shoplab_logger` y sin registrar texto de prompts ni respuestas.
- **FR-005**: La configuración local de Prometheus (`infra/observability/prometheus/prometheus.yml`) MUST incluir un job de recogida para `litellm:4000/metrics` y el manifiesto `shoplab-infra/k8s/base/litellm/servicemonitor.yaml` MUST definir el `ServiceMonitor` equivalente para el clúster.
- **FR-006**: LAB-65 MUST NOT modificar los dashboards base de LAB-102 (`http.json`, `jvm.json`, `pods.json`) ni añadir reglas de alerta de SLO o pruebas de carga (alcance exclusivo de LAB-97).
- **FR-007**: LAB-65 MUST NOT desplegar brokers Kafka ni exportadores de Kafka en Docker Compose ni en Kubernetes mientras F4 no introduzca Kafka.

### Key Entities

- **Dashboard de Salud (`ShopLab · Health`)**: Vista agregada multi-servicio con consultas PromQL sobre `up`, `http_server_requests_seconds_bucket`, `http_server_requests_seconds_count`, `spring_cloud_gateway_requests_seconds_*`, `chat_response_seconds_bucket`, `ingest_duration_seconds_bucket` y `kafka_consumergroup_lag`.
- **Dashboard de LLM y Coste (`ShopLab · LLM & Cost`)**: Vista de consumo y coste del gateway de modelos sobre las métricas Prometheus expuestas por LiteLLM (`/metrics`).
- **Target / ServiceMonitor de LiteLLM**: Definición de recogida en Prometheus (compose y Kubernetes) sobre el puerto `4000` (`http`) ruta `/metrics`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: `bash infra/observability/check-dashboards.sh` valida sin errores todos los dashboards (incluidos `health.json` y `llm-cost.json`) y `kustomize build infra/observability` genera los 5 `ConfigMap` correctamente.
- **SC-002**: Con `docker compose --profile observability up -d`, Prometheus muestra el target `litellm` en estado `UP` en menos de 60 segundos y Grafana carga los nuevos dashboards automáticamente sin configuración manual.
- **SC-003**: Tras enviar una petición de chat o embeddings por el gateway, las métricas de tokens y coste aparecen en Prometheus y en `ShopLab · LLM & Cost` en menos de 2 minutos.
- **SC-004**: En `shoplab-infra`, `make check` (`kustomize`, `policies`, `prom-rules`) pasa sin errores tras añadir el `ServiceMonitor` de `litellm` y sincronizar `config.yaml`.

## Assumptions

- **Sin Kafka activo hasta F4**: Se verificó que ni `shoplab-helpdesk`, ni `shoplab-infra`, ni los servicios `shoplab-*` tienen dependencias, productores, consumidores o brokers de Kafka. Por ello se incluye únicamente el panel preparado para `kafka_consumergroup_lag` sin desplegar Kafka ni `kafka-exporter`.
- **LiteLLM como fuente única de tokens y coste en Prometheus**: Todos los servicios (`chat-service`, `retrieval-service`, `eval-service`, `ingest`) enrutan sus llamadas a modelos a través de `litellm` (LAB-84), donde ya residen los precios de referencia por token. No se añaden contadores duplicados en los microservicios Java/Python.
- **Imagen de LiteLLM**: Se asume que la imagen fijada (`ghcr.io/berriai/litellm:1.110.2` en compose y `v1.109.1` en `shoplab-infra`) soporta el callback/endpoint estándar de Prometheus; al implementar se verificará el nombre exacto de las métricas expuestas en `/metrics` contra esa versión.
- **Sin alertas de SLO**: La definición de SLOs, alertas basadas en burn-rate y pruebas de carga con k6 se dejan íntegramente para LAB-97.
