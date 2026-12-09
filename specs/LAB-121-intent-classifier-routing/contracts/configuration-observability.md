# Contrato: configuración, métricas y traza

## Configuración

Ver la tabla de [`data-model.md`](../data-model.md#configuración-shoplabchatintent-routing). Resumen del compose local (`infra/`):

```yaml
chat-service:
  environment:
    SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER: ${SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER:-rules}
    SHOPLAB_CHAT_INTENT_ROUTING_MODEL_BASE_URL: ${SHOPLAB_CHAT_INTENT_ROUTING_MODEL_BASE_URL:-http://ml-service:8000}
    SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD: ${SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD:-}
```

El perfil `mlops` levanta `ml-service`. El chat no depende de él para arrancar. Sin `ml-service` y con `classifier=model`,
cada turno degrada (SC-002). Un valor vacío del umbral del modelo equivale a «no definido».

Arranque con configuración inválida (FR-015):

| Caso | Efecto |
|---|---|
| `classifier` distinto de `rules`/`model` | no arranca; el mensaje nombra `shoplab.chat.intent-routing.classifier` |
| `classifier=model` y `model-base-url` vacía o no absoluta | no arranca; nombra `model-base-url` |
| `confidence-threshold` o `model-confidence-threshold` fuera de `[0, 1]` | no arranca; nombra la propiedad |
| `classifier-timeout` ≤ 0 | se usa el valor por defecto de LAB-36 (comportamiento actual) |

## Métricas (Micrometer → Prometheus)

Se conservan los nombres actuales y se añaden etiquetas de cardinalidad cerrada. Ninguna lleva texto ni identificadores.

| Métrica | Etiquetas | Cambio |
|---|---|---|
| intención clasificada (`recordIntentClassification`) | `intent`, `outcome`, `classifier` | `classifier` nueva; `outcome` admite `fallback_unmapped_class` (los demás fallos siguen el patrón `fallback_*` de LAB-36) |
| duración de la clasificación (`recordIntentClassificationDuration`) | `intent`, `classifier` | `classifier` nueva (sobrecarga con tres argumentos; la de dos usa `unknown`) |
| llamadas al clasificador remoto (nueva, contador `shoplab.chat.intent.classifier.calls`) | `result` ∈ `ok`, `timeout`, `not_ready`, `rejected`, `server_error`, `invalid_response`, `error` | nueva |
| relajación de filtros (`recordIntentFilterRelaxation`) | sin cambios | — |

`classifier` ∈ `rule-based-v1`, `ml-service`, `disabled`, `unknown`. (`llm-v1` solo existe en la vista previa y no se registra.)

## Traza de Langfuse (metadatos de la traza raíz, aditivos)

| Metadato | Origen | Siempre |
|---|---|---|
| `intent` | `IntentClassification.intent` en minúsculas | sí (como hoy) |
| `intent_confidence` | confianza | sí (como hoy) |
| `intent_classifier` | `classifierId` | sí (como hoy) |
| `intent_fallback` | motivo (`none`, `low_confidence`, `error`, `timeout`, `disabled`, **`unmapped_class`**) | sí (como hoy) |
| `intent_model_version` | `modelVersion` | solo si el modelo respondió |
| `intent_predicted` | `predictedClass` (`politica`…`charla`) | solo si el modelo respondió |

Con tiempo agotado o error no se escribe `intent_model_version` ni `intent_predicted` (FR-019): `intent` queda en `policy` con
confianza 0 y `intent_fallback` explica el motivo, como en LAB-36. Con Langfuse desactivado o caído el chat no cambia (LAB-64).

## Registros

`WARN` por fallo del clasificador: `reason`, `subtype`, tipo de excepción, `batchSize` y duración; el texto del mensaje y el cuerpo de
la respuesta no se registran. `X-Request-Id` y `traceparent` se propagan a `ml-service` y a los registros.
