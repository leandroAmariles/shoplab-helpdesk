# Capacidad y SLOs del chat (LAB-97)

Qué se le pide al chat, cómo se mide y qué cabe esperar al cambiar de hardware o de modelo. La prueba de carga está en
[`load-tests/`](../load-tests/README.md) y el dashboard es `ShopLab · Chat SLOs` ([observabilidad](observabilidad.md)).

> **Estado:** la capacidad todavía **no está medida**. Las celdas marcadas **A comprobar** se completan con la corrida de
> referencia en el clúster local; hasta entonces los umbrales son una propuesta.

## 1. SLOs del chat

| SLO | Objetivo | Ventana / `for` | Severidad | SLI en k6 | GPU / cloud esperado |
| --- | --- | --- | --- | --- | --- |
| Primer token (TTFT), p95 | ≤ 4 s (**A comprobar**) | 5 min / 5 min | `warning` | `chat_ttft_ms` (turnos con fuentes) | ≤ 1,5 s |
| Latencia por turno completado, p95 | ≤ 20 s (**A comprobar**) | 5 min / 5 min | `warning` | `chat_turn_duration_ms` | ≤ 8 s |
| Tasa de error | ≤ 2 % (saturación **A comprobar**) | 5 min / 5 min | `critical` | `chat_error_rate` | ≤ 1 % |
| Coste por conversación (3 turnos) | ≤ $0,005 (tokens reales **A comprobar**) | 15 min / 10 min | `warning` | delta de gasto de la corrida | según tarifa (§4) |

Fórmulas en Prometheus (las alertas añaden `namespace="shoplab-dev"` y exigen al menos 5 eventos en la ventana):

```promql
# TTFT p95
histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_first_token_seconds_bucket[5m])))
# Latencia p95 por turno completado
histogram_quantile(0.95, sum by (le) (rate(shoplab_chat_response_seconds_bucket{outcome="completed"}[5m])))
# Tasa de error: antes y durante el stream; las cancelaciones del cliente no cuentan
sum(rate(shoplab_chat_response_seconds_count{outcome="error"}[5m]))
  / (sum(rate(shoplab_chat_response_seconds_count{outcome!="cancelled"}[5m])) > 0)
# Coste de referencia por conversación de N = 3 turnos
3 * (sum(increase(litellm_spend_metric_total{api_key_alias=~"chat-.*"}[15m]))
  / (sum(increase(shoplab_chat_turns_total[15m])) > 0))
```

Límites conocidos:

- Los histogramas de `chat-service` terminan en **30 s**: ningún umbral de Prometheus puede pasar de ahí sin cambiar el
  servicio. k6 mide en el cliente sin techo.
- El denominador del coste cuenta también `small_talk` y `no_context` (coste 0, rebajan la media) y no cuenta turnos
  fallidos que ya gastaron tokens. Excluye `retrieval-*`: su gasto mezcla la indexación (`make seed`) y el embedding de
  una consulta es menos del 1 % del turno.
- El coste usa precios **de referencia** de `infra/litellm/config.yaml` ($0,15 y $0,60 por millón de tokens de entrada y
  salida); con Ollama no se paga nada.
- Alertmanager **no tiene receptores externos** (ni correo ni Slack): las alertas `PrometheusRule/chat-slos` de
  `shoplab-infra` se consultan en Prometheus, Alertmanager o Grafana Alerting. En compose no hay alertas.

## 2. Entorno y método de medición

| Dato | Valor |
| --- | --- |
| CPU / RAM | AMD Ryzen 9 9900X (12 núcleos) / 31 GB |
| GPU | NVIDIA GeForce RTX 5070, 12 GB; Ollama la tiene asignada (uso efectivo bajo carga **A comprobar**) |
| Docker | 24 CPU / 15,2 GB; nodo k3s de Floci con 8,8 GiB / 2 CPU |
| Servicios | chat-service v0.6.0, retrieval-service v0.5.1, gateway v0.2.0, LiteLLM v1.109.1, Ollama 0.40.8 |
| Modelos | `llama3.2:3b` (chat), `bge-m3` (embeddings) |
| Persistencia del chat | JDBC (chat-service v0.6.0 no ofrece otro modo) |

- `baseline` y `ramp` no envían `conversationId`: miden sin memoria y no dejan filas. `multi-turn` usa UUID generados
  antes de arrancar k6 y los borra al salir.
- El gasto se lee antes y después de la corrida tras esperar dos intervalos de recogida (65 s en `dev`). El delta incluye
  cualquier otro tráfico `chat-*` simultáneo.
- El TTFT de k6 es el primer byte de la respuesta: `chat-service` retiene `sources` hasta el primer token del modelo.

## 3. Capacidad medida en hardware local

| Perfil | Turnos | TTFT p50 / p95 | Turno p50 / p95 | Errores | Coste por conversación | `run-id` |
| --- | --- | --- | --- | --- | --- | --- |
| `smoke` | A comprobar | A comprobar | A comprobar | A comprobar | A comprobar | — |
| `baseline` (2 VUs) | A comprobar | A comprobar | A comprobar | A comprobar | A comprobar | — |
| `ramp`, 1 VU | A comprobar | A comprobar | A comprobar | A comprobar | — | — |
| `ramp`, 2 VUs | A comprobar | A comprobar | A comprobar | A comprobar | — | — |
| `ramp`, 4 VUs | A comprobar | A comprobar | A comprobar | A comprobar | — | — |
| `ramp`, 6 VUs | A comprobar | A comprobar | A comprobar | A comprobar | — | — |
| `multi-turn` (2 VUs) | A comprobar | A comprobar | A comprobar | A comprobar | A comprobar | — |

Concurrencia máxima dentro de SLO y punto de saturación: **A comprobar**. Calibración de umbrales: **pendiente**.

## 4. Qué cambiaría con otra GPU o un modelo cloud

Esta máquina ya tiene una GPU de escritorio, así que la corrida local medirá ese caso. Las cifras de esta tabla son
**hipótesis para dimensionar, no mediciones**.

| | Solo CPU (`GPU=0`) | GPU de escritorio (esta máquina) | GPU dedicada de servidor (Ollama o vLLM) | Cloud (`chat-cloud` en LiteLLM) |
| --- | --- | --- | --- | --- |
| Velocidad de salida supuesta | 10–25 tokens/s | > 60 tokens/s | > 100 tokens/s por petición, con *batching* | 50–150 tokens/s |
| Turno de 250 tokens, 1 usuario | 10–25 s | 2–5 s | 1–3 s | 2–6 s |
| TTFT | 3–10 s | ≤ 1,5 s | ≤ 1 s | 0,5–2 s (depende de la red) |
| Concurrencia dentro de SLO | ~1 | A comprobar | decenas, según VRAM | la marcan RPM/TPM del proveedor |
| Coste por conversación | referencia, $0 real | referencia, $0 real | amortización y energía | USD reales (ver abajo) |
| Cuello de botella | CPU | cola de Ollama y VRAM | VRAM y *batching*; después la búsqueda (pgvector) | rate limits, red y presupuesto |

**Coste cloud.** Supuestos: 3 turnos de 1 500 tokens de entrada y 250 de salida (4 500 + 750) y una tarifa de modelo
pequeño de $0,10–1,00 por millón de tokens de entrada y $0,40–5,00 de salida (**verificar la tarifa del proveedor**). Sale
entre $0,0008 y $0,0083 por conversación: el extremo alto **supera** el SLO de $0,005. A 1 000 conversaciones al día,
entre $0,8 y $8. El presupuesto de la clave `chat-dev` ($5 al día) pasaría a ser dinero real.

**Cómo activarlo** (sin cambiar Java). El despliegue `chat` de `infra/litellm/config.yaml` lleva fijo el prefijo
`ollama_chat/`, así que cambiar `LITELLM_CHAT_PRIMARY_MODEL` no basta:

1. En LiteLLM (compose o `shoplab-infra`): `CLOUD_PROVIDER_API_KEY` y `CLOUD_PROVIDER_MODEL`, que añaden `chat-cloud`, y
   permitir ese modelo a la clave del chat.
2. En `chat-service`: `SPRING_AI_OPENAI_CHAT_MODEL=chat-cloud` y `SHOPLAB_CHAT_GATEWAY_PRIMARY_MODEL=chat-cloud`.

Los embeddings siguen locales: cambiarlos obliga a reindexar. Con un proveedor cloud las preguntas de los clientes salen
de la máquina.

## 5. Frontera con LAB-141 y LAB-65

- **LAB-97** (esto) mide el chat de extremo a extremo y sus SLOs en el estado actual, donde domina la inferencia.
- **LAB-141** comparará JDBC y R2DBC en `chat-service` y `retrieval-service`; aquí la persistencia solo se anota.
- **LAB-65** aportó las métricas y los dashboards de salud y coste; LAB-97 las reutiliza sin añadir ninguna.
