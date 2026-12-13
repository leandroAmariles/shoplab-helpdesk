# Research: Paneles de salud y coste (LAB-65)

Comprobaciones del 2026-12-13. «En vivo» significa ejecutado en contenedores desechables o contra los servicios locales en
marcha; «en código», leído en `origin/main`.

## D1. Métricas HTTP y de dominio existentes

| Servicio | Endpoint | Histograma HTTP (`_bucket`) | Etiqueta `application` | Métricas propias usadas |
|---|---|---|---|---|
| `shoplab-gateway` | `/actuator/prometheus` | **No** | **No** | `spring_cloud_gateway_requests_seconds_*` (sin `_bucket`) |
| `shoplab-chat-service` | `/actuator/prometheus` | Sí | Sí | `shoplab_chat_response_seconds_*`, `shoplab_chat_first_token_seconds_*` |
| `shoplab-retrieval-service` | `/actuator/prometheus` | Sí | Sí | ninguna en estos paneles |
| `shoplab-eval-service` | `/actuator/prometheus` | Sí | Sí | ninguna en estos paneles |
| `shoplab-catalog-service` | `/actuator/prometheus` | **No** | Sí | ninguna en estos paneles |
| `shoplab-ingest` | `/metrics` | `ingest_duration_seconds_bucket` | No aplica | `ingest_requests_total{outcome}` (`ok`, `rejected`, `failed`) |
| `shoplab-ml-service`, `shoplab-rerank-service` | `/metrics` | No se recogen hoy | — | fuera de LAB-65 |

- **Evidencia**: en vivo, `/actuator/prometheus` de los cinco servicios Java: `gateway` y `catalog-service` tienen 0 series
  `_bucket` y sus métricas son `summary`; su `application.yml` no activa `percentiles-histogram`.
- **Chat**: los nombres llevan el prefijo `shoplab_` (`ChatConstants.RESPONSE_METRIC = "shoplab.chat.response"`,
  `FIRST_TOKEN_METRIC = "shoplab.chat.first.token"`; ver también `docs/chat-streaming.md`).
- El gateway registra las peticiones reenviadas en `http_server_requests` con `uri="UNKNOWN"`.

## D2. Kafka (aplazado a F4)

- No hay Kafka en ningún repositorio: `docker-compose.yml` reserva el perfil (`# kafka reservado, sin servicios todavia
  (F4).`), ningún servicio tiene productores ni consumidores y `shoplab-infra` no tiene manifiestos de broker ni
  exportador.
- **Decisión**: el criterio queda aplazado a F4; no se añaden paneles vacíos.

## D3. Métricas de LiteLLM

`litellm` (`1.110.2` en compose, `v1.109.1` en `shoplab-infra`) centraliza las llamadas a modelos y ya tiene precios de
referencia. Hoy solo tiene `callbacks: shoplab_callbacks.shoplab_logger`.

**Comprobado en vivo en las dos versiones**, con la configuración real del repositorio más los cambios de D4, Ollama real y
las claves creadas por `bootstrap_keys.py`:

- **Sin licencia**: `/metrics/` publica las métricas sin ninguna comprobación de licencia.
- **Autenticación**: sin `require_auth_for_metrics_endpoint: false`, `/metrics/` responde 401. `/metrics` redirige (307) a
  `/metrics/`.
- **Los dos callbacks conviven**: `callbacks: [shoplab_callbacks.shoplab_logger, prometheus]` sigue escribiendo la línea
  `llm_request` por petición.
- **Nombres**: los contadores se publican con sufijo `_total`:
  `litellm_spend_metric_total`, `litellm_total_tokens_metric_total`, `litellm_input_tokens_metric_total`,
  `litellm_output_tokens_metric_total`, `litellm_proxy_total_requests_metric_total`,
  `litellm_proxy_failed_requests_metric_total`, `litellm_deployment_successful_fallbacks_total`. El histograma es
  `litellm_request_total_latency_metric_bucket`.
- **Etiquetas**:
  - `api_key_alias` es el consumidor (`chat-local`, `retrieval-local`, `eval-local`).
  - `requested_model` es el nombre lógico (`chat`, `embeddings`); `model` es el del proveedor (`llama3.2:3b`, `bge-m3`).
  - Las métricas `litellm_proxy_*` no tienen `model`.
  - `model_group` solo está en el histograma de latencia y en las métricas de despliegue.
  - Un nombre de modelo desconocido sale como `requested_model="other"` en las métricas `litellm_proxy_*`.
- **Fallback** (forzado con un modelo principal inexistente): se cuenta en `litellm_deployment_successful_fallbacks_total`
  con `requested_model="chat"` y `fallback_model="chat-fallback"`; su gasto sale con `requested_model="chat-fallback"`.

## D4. `/metrics/` sin autenticación

**Decisión** (2026-12-13): `/metrics/` sin token, con tres medidas.

1. `require_auth_for_metrics_endpoint: false`.
2. `prometheus_exclude_labels: [hashed_api_key, client_ip, user_agent, user, user_email, end_user, api_base, route]`.
3. En compose, publicar el puerto solo en loopback: `127.0.0.1:${LITELLM_PORT:-4000}:4000`.

**Por qué**: Prometheus recoge dentro de la red de compose o del clúster y no necesita guardar una credencial del gateway.
Sin las medidas 2 y 3, cualquiera en la red local leía el hash de cada clave, la IP y el agente de usuario de los
llamantes y las direcciones internas.

**Comprobado en vivo** (en `1.110.2` sobre todas las métricas publicadas; en `v1.109.1`, sobre las de los paneles y la
prueba sin clave válida):

- Con la exclusión, ninguna de las ocho etiquetas aparece; las etiquetas que quedan en `1.110.2` son
  `api_key_alias`, `api_provider`, `exception_class`, `exception_status`, `fallback_model`, `le`, `litellm_model_name`,
  `model`, `model_group`, `model_id`, `org_alias`, `org_id`, `requested_model`, `service_tier`, `status_code`, `team` y
  `team_alias`.
- No aparecen prompts, claves en claro ni identificadores de conversación.
- Peticiones **sin clave válida** con modelo, usuario, clave y agente de usuario inventados no dejan ninguno de esos valores
  en las métricas.
- Puerto en loopback: `localhost` y `127.0.0.1` responden, la IP de red de la misma máquina rechaza la conexión y un
  contenedor llega por `host.docker.internal` en Docker Desktop. Hoy, con `0.0.0.0`, la IP de red responde.

**Nada de lo que usa el puerto publicado se rompe**: en todos los repositorios `shoplab-*` los consumidores usan
`localhost:4000` (servicios ejecutados desde el IDE, `ml/`, `shoplab-eval`, scripts de prueba) o `litellm:4000` dentro de
la red de compose. El clúster tiene su propio LiteLLM. En Linux sin Docker Desktop, un contenedor ajeno al proyecto que
usara `host.docker.internal:4000` dejaría de llegar; no se encontró ninguno.

**Riesgo que queda**: quien tenga una clave válida puede crear series nuevas pidiendo modelos que no existen (la etiqueta
`model` de `litellm_llm_api_failed_requests_metric_total` guarda el nombre pedido). En el clúster, `/metrics/` lo leen los
pods que admite la `NetworkPolicy` y el port-forward local.

**Alternativas descartadas**: mantener la autenticación y dar a Prometheus un token (añade un secreto del gateway en
compose y en `monitoring`); un proxy delante de `/metrics/` (complejidad sin beneficio en el laboratorio).

## D5. p95 de gateway y catalog-service

- **Decisión**: ampliar el alcance a `shoplab-gateway` y `shoplab-catalog-service` para activar los histogramas, y añadir en
  el gateway la etiqueta `application` (`contracts/dashboards-and-metrics.md` §5).
- **Comprobado en vivo** con las imágenes `v0.1.0` y la configuración equivalente por `SPRING_APPLICATION_JSON`: aparecen
  `http_server_requests_seconds_bucket` en los dos, `spring_cloud_gateway_requests_seconds_bucket` en el gateway y
  `application="gateway"` en sus métricas.

## D6. «Por día», retención e `increase()`

- `dev`: retención de 6 h y sin volumen. **Aceptado**: allí se ven como mucho 6 h. Compose conserva 15 días (valor por
  defecto de Prometheus) y es donde se comprueba el valor diario.
- **Comprobado en vivo** (Prometheus `v3.16.0`): tras la primera petición de una serie nueva el contador vale 4 e
  `increase(...[24h])` vale `0`; tras la segunda, el contador vale 8 e `increase` 4,6 (extrapola).
- Por eso el dashboard combina «acumulado desde el arranque» (contador en bruto), «últimas 24 h» (`increase` móvil) y «por
  día» (`increase(...[1d])` con paso `1d`).

## D7. Red del clúster

- `k8s/base/litellm/networkpolicy.yaml` (`litellm-ingress`) solo admite `ingest`, `chat-service`, `retrieval-service` y el
  Job de claves: Prometheus no llegaría.
- **Decisión**: admitir en el puerto 4000 a los pods `app.kubernetes.io/name: prometheus` del namespace `monitoring`.
  `catalog-service` ya admite a `monitoring`; aquí se acota además por pod porque el puerto es el de toda la API.
- **No comprobado**: el clúster no estaba levantado. Se verifica en `dev` (T024).

## D8. Separación respecto a LAB-134 y LAB-97

- **LAB-134** añade un panel de pool R2DBC solo a `jvm.json` (y actualiza `docs/observabilidad.md`). LAB-65 no toca
  `http.json`, `jvm.json` ni `pods.json`; el único archivo que pueden compartir es `docs/observabilidad.md`.
- **LAB-97** define SLOs, alertas y carga con k6; LAB-65 no añade reglas ni scripts.

## D9. Lo que no se comprobó

- La `NetworkPolicy` y el `ServiceMonitor` en un clúster real.
- Los dos dashboards en Grafana (no existen todavía); las consultas se ejecutaron contra Prometheus.
- Las consultas de latencia del chat: no se generaron turnos de chat. Los nombres salen del código y de la documentación.
- La versión de LiteLLM que propone Dependabot (PR #226, `1.113.4`): si se fusiona antes de implementar, repetir T017.
