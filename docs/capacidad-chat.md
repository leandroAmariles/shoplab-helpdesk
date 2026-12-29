# Capacidad y SLOs del chat (LAB-97)

Qué se le pide al chat, cómo se mide y qué cabe esperar al cambiar de hardware o de modelo. La prueba de carga está en
[`load-tests/`](../load-tests/README.md) y el dashboard es `ShopLab · Chat SLOs` ([observabilidad](observabilidad.md)).

> **Estado:** medida el 2026-12-29 en el clúster local con GPU. Los cuatro SLOs se cumplen en todos los perfiles y **no se
> llegó a saturar** con 6 usuarios virtuales. Los umbrales no se han cambiado. Sin GPU no se ha medido nada.

## 1. SLOs del chat

| SLO | Objetivo | Ventana / `for` | Severidad | SLI en k6 | GPU / cloud esperado |
| --- | --- | --- | --- | --- | --- |
| Primer token (TTFT), p95 | ≤ 4 s (medido: ≤ 1,9 s) | 5 min / 5 min | `warning` | `chat_ttft_ms` (turnos con fuentes) | ≤ 1,5 s |
| Latencia por turno completado, p95 | ≤ 20 s (medido: ≤ 2,6 s) | 5 min / 5 min | `warning` | `chat_turn_duration_ms` | ≤ 8 s |
| Tasa de error | ≤ 2 % (medido: 0 %) | 5 min / 5 min | `critical` | `chat_error_rate` | ≤ 1 % |
| Coste por conversación (3 turnos) | ≤ $0,005 (medido: ≤ $0,0007) | 15 min / 10 min | `warning` | delta de gasto de la corrida | según tarifa (§4) |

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
| GPU | NVIDIA GeForce RTX 5070, 12 GB; Ollama sirve los modelos al 100 % en GPU (picos de uso muestreados: 81 %) |
| Docker | 24 CPU / 15,2 GB; nodo k3s de Floci con 8,8 GiB / 2 CPU |
| Servicios | chat-service v0.6.0, retrieval-service v0.5.1, gateway v0.2.0, LiteLLM v1.109.1, Ollama 0.40.8 |
| Modelos | `llama3.2:3b` (chat), `bge-m3` (embeddings) |
| Persistencia del chat | JDBC |
| Otra carga en el equipo | contenedores de pruebas de otros trabajos; RAM libre mínima observada 0,4 GB |

- `baseline` y `ramp` no envían `conversationId`: miden sin memoria y no dejan filas. `multi-turn` usa UUID generados
  antes de arrancar k6 y los borra al salir.
- El gasto se lee antes y después de la corrida tras esperar dos intervalos de recogida (65 s en `dev`). El delta incluye
  cualquier otro tráfico `chat-*` simultáneo.
- El TTFT de k6 es el primer byte de la respuesta: `chat-service` retiene `sources` hasta el primer token del modelo.

## 3. Capacidad medida en hardware local

| Perfil | Turnos (correctos) | TTFT p50 / p95 | Turno p50 / p95 | Errores | Coste por conversación | `run-id` |
| --- | --- | --- | --- | --- | --- | --- |
| `smoke` (1 VU) | 5 / 5 | 0,57 / 0,92 s | 0,91 / 2,56 s | 0 % | $0,00064 | `20261229-174924-smoke` |
| `baseline` (2 VUs, 5 min) | 161 / 161 | 0,17 / 0,54 s | 0,55 / 1,43 s | 0 % | $0,00054 | `20261229-175241-baseline` |
| `ramp`, 1 VU | 46 / 46 | 0,18 / 0,46 s | 0,52 / 1,60 s | 0 % | — | `20261229-180005-ramp` |
| `ramp`, 2 VUs | 86 / 86 | 0,19 / 0,56 s | 0,71 / 1,53 s | 0 % | — | `20261229-180005-ramp` |
| `ramp`, 4 VUs | 166 / 166 | 0,30 / 1,07 s | 0,87 / 1,64 s | 0 % | — | `20261229-180005-ramp` |
| `ramp`, 6 VUs | 207 / 207 | 0,82 / 1,93 s | 1,43 / 2,46 s | 0 % | $0,00055 (toda la rampa) | `20261229-180005-ramp` |
| `multi-turn` (2 VUs, 5 min) | 198 / 198 (66 conversaciones) | 0,26 / 0,81 s | 0,61 / 1,67 s | 0 % | $0,00057 | `20261229-181028-multi-turn` |

Los artefactos están en [`load-tests/results/reference/`](../load-tests/results/reference/).

**Cómo leerlo**

- **Concurrencia estable dentro de SLO: al menos 6 usuarios virtuales** (unos 100 turnos por minuto). El punto de
  saturación queda por encima y **no está medido**: repetir con `MAX_VUS` mayor. Un usuario virtual espera 2 s entre
  turnos, así que 6 VUs son unas 2–3 peticiones a la vez, no 6.
- La degradación ya se ve: de 1 a 6 VUs el TTFT p95 pasa de 0,46 a 1,93 s.
- Cada turno gastó unos 870–1 000 tokens de entrada y 65–130 de salida: respuestas cortas, que explican turnos de
  menos de 3 s.
- **Primer turno en frío:** la primera petición del día respondió `504`; la repetición, 1,5 min después, fue bien. La causa
  no se ha determinado (**A comprobar**). El pre-flight lo detecta y no lanza la carga.
- Durante `multi-turn` se redesplegó `chat-service` (otro cambio en `dev`) sin ningún turno fallido.

**Calibración:** se confirman los cuatro umbrales. En esta GPU son holgados (TTFT ~2 veces, turno ~8 veces), y se dejan
así porque sin GPU se esperan tiempos mucho mayores. Si el clúster de referencia va a ser siempre con GPU, 3 s y 8 s
seguirían sin dar falsos positivos con estas cifras.

**Alertas verificadas en `dev`:** las cuatro reglas cargan sanas e inactivas en Prometheus y Grafana. Con una regla
temporal de umbral 0,01 s y el mismo tráfico, la alerta pasó de `pending` a `firing` en Prometheus, Alertmanager y
Grafana, y se retiró después.

## 4. Qué cambiaría con otra GPU o un modelo cloud

Solo la columna de la GPU de escritorio está medida. El resto son **hipótesis para dimensionar**.

| | Solo CPU (`GPU=0`) | GPU de escritorio (**medido**) | GPU dedicada de servidor (Ollama o vLLM) | Cloud (`chat-cloud` en LiteLLM) |
| --- | --- | --- | --- | --- |
| Velocidad de salida supuesta | 10–25 tokens/s | no medida | > 100 tokens/s por petición, con *batching* | 50–150 tokens/s |
| Turno, p95 | 5–20 s | 1,4–2,5 s | ≤ 1,5 s | 1–4 s |
| TTFT, p95 | 3–10 s | 0,5–1,9 s | ≤ 1 s | 0,5–2 s (depende de la red) |
| Concurrencia dentro de SLO | ~1 usuario | ≥ 6 VUs | decenas, según VRAM | la marcan RPM/TPM del proveedor |
| Coste por conversación | referencia, $0 real | referencia $0,0006, $0 real | amortización y energía | USD reales (ver abajo) |
| Cuello de botella | CPU | cola de Ollama | VRAM y *batching*; después la búsqueda (pgvector) | rate limits, red y presupuesto |

**Coste cloud.** Con los tokens medidos (3 turnos de ~900 de entrada y ~85 de salida: 2 700 + 255) y una tarifa de modelo
pequeño de $0,10–1,00 por millón de tokens de entrada y $0,40–5,00 de salida (**supuesto; verificar la del proveedor**),
sale entre $0,0004 y $0,0040 por conversación, dentro del SLO. A 1 000 conversaciones al día, entre $0,4 y $4, que
consumirían hasta el 80 % del presupuesto diario de la clave `chat-dev` ($5), ya como dinero real. Un modelo que responda
más largo sube la parte de salida.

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
