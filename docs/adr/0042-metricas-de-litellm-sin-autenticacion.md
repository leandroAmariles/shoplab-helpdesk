# ADR-0042: Métricas de LiteLLM sin autenticación

- Estado: aceptado
- Fecha: 2026-12-13

## Contexto

LAB-65 necesita tokens y coste por día en Grafana. Ningún servicio los publica: `chat-service` los envía a Langfuse y
`litellm` solo escribe logs JSON. LiteLLM es el único punto por el que pasan las llamadas a modelos (LAB-84, con precios
de referencia), así que su callback `prometheus` es la fuente de esos datos, sin duplicar contadores en los servicios.

Por defecto `/metrics/` de LiteLLM exige la clave maestra y responde 401 sin ella. Dárselo a Prometheus obligaría a
guardar una credencial del gateway en compose y en el namespace `monitoring`. Además, sin más ajustes, el endpoint
publica el hash de cada clave, la IP y el agente de usuario de los llamantes y las direcciones internas de los modelos.

Se comprobó ejecutando LiteLLM `1.110.2` (compose) y `v1.109.1` (clúster): `/metrics/` no pide licencia
([evidencia](../../specs/LAB-65-health-cost-dashboards/research.md), D3 y D4).

## Decisión

`/metrics/` se publica **sin autenticación**, con tres medidas:

1. `litellm_settings.require_auth_for_metrics_endpoint: false`.
2. `litellm_settings.prometheus_exclude_labels: [hashed_api_key, client_ip, user_agent, user, user_email, end_user,
   api_base, route]`.
3. En compose, el puerto se publica solo en loopback: `127.0.0.1:${LITELLM_PORT:-4000}:4000`.

El callback `prometheus` se añade a `shoplab_callbacks.shoplab_logger` sin quitarlo, y `turn_off_message_logging` y
`store_prompts_in_spend_logs` no cambian: las métricas no llevan prompts, respuestas ni claves.

En el clúster, la `NetworkPolicy` `litellm-ingress` admite en el puerto 4000 solo a los pods
`app.kubernetes.io/name: prometheus` del namespace `monitoring`, además de los que ya admitía.

## Alternativas descartadas

- **Mantener la autenticación y dar a Prometheus un token**: añade un secreto del gateway en compose y en `monitoring`
  para proteger datos que ya no identifican a nadie.
- **Un proxy delante de `/metrics/`**: complejidad sin beneficio en un laboratorio.
- **Contadores propios en los servicios**: duplican lo que LiteLLM ya mide con los precios de referencia.

## Consecuencias

- Prometheus recoge dentro de la red de compose o del clúster sin credenciales. Quien llegue a ese puerto lee las
  métricas, que no contienen datos del llamante: las ocho etiquetas excluidas no aparecen (comprobado en `1.110.2`).
- Publicar el puerto en loopback cambia el acceso: la IP de red de la máquina rechaza la conexión. Los consumidores
  conocidos usan `localhost:4000` o `litellm:4000` en la red de compose; en Linux sin Docker Desktop, un contenedor
  ajeno al proyecto que use `host.docker.internal:4000` dejaría de llegar.
- **Riesgo que queda**: quien tenga una clave válida puede crear series nuevas pidiendo modelos que no existen (la
  etiqueta `model` de `litellm_llm_api_failed_requests_metric_total` guarda el nombre pedido).
- Una subida de versión de LiteLLM puede cambiar nombres o etiquetas: hay que repetir la verificación de
  `specs/LAB-65-health-cost-dashboards/quickstart.md` §2.
