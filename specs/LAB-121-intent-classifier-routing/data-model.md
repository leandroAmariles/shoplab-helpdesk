# Modelo de datos: LAB-121

No hay persistencia nueva. Todo vive en memoria durante el turno, en la configuración o en el informe de la comparativa.

## Dominio del chat (`shoplab-chat-service`, `domain/model`)

### `IntentClassificationRequest` (modificado, aditivo)

| Campo | Tipo | Notas |
|---|---|---|
| `message` | `String` | mensaje del cliente tal como llega al chat (no la consulta reescrita, FR-008) |
| `previousIntent` | `QueryIntent` | lo usan las reglas; el adaptador HTTP lo resuelve él mismo y lo ignora |
| `shortFollowUp` | `boolean` | como hoy |
| `previousQuestion` | `String` (nuevo, opcional) | última pregunta real; si existe, viaja en el mismo lote |

Se conserva el constructor de 3 argumentos (`previousQuestion = null`).

### `IntentClassification` (modificado, aditivo)

| Campo | Tipo | Notas |
|---|---|---|
| `intent` | `QueryIntent` | como hoy (`POLICY` en fallback) |
| `confidence` | `double` | probabilidad de la clase elegida (modelo) o puntuación (reglas) |
| `classifierId` | `String` | `rule-based-v1`, `ml-service`, `llm-v1`, `disabled`, `unknown` |
| `fallbackReason` | `IntentFallbackReason` | `NONE` si se usa; si no, el motivo |
| `hints` | `IntentFilterHints` | restricciones de filtro (extractor determinista) |
| `modelVersion` | `String` (nuevo, nullable) | `modelVersion` devuelta por `ml-service` |
| `predictedClass` | `ModelIntentClass` (nuevo, nullable) | clase del modelo, también en baja confianza o sin filtro |
| `previousIntent` | `QueryIntent` (nuevo, nullable) | intención confiable de la pregunta anterior, resuelta en el mismo lote |
| `usage` | `TokenUsage` (nuevo, nullable) | tokens de la variante LLM; nulo en el resto |

Se conserva el constructor de 5 argumentos (los campos nuevos nulos). `isFallback()` no cambia: `fallbackReason != NONE`.

### `IntentFallbackReason` (modificado)

`NONE`, `LOW_CONFIDENCE`, `ERROR`, `TIMEOUT`, `DISABLED` y el nuevo **`UNMAPPED_CLASS`** (el modelo predijo `escalado` o `charla`).

### `ModelIntentClass` (nuevo, enum)

`POLITICA("politica")`, `PRODUCTO("producto")`, `PEDIDO("pedido")`, `ESCALADO("escalado")`, `CHARLA("charla")`. Método
`fromExternalValue(String)` (`Optional`; vacío si no es una de las cinco) y `toQueryIntent()` (`Optional<QueryIntent>`; vacío
para `ESCALADO` y `CHARLA`). Los identificadores son en inglés; el valor externo es el del contrato.

### `ClassifierProvider` (nuevo, enum)

`RULES`, `MODEL`. Se lee de `classifier` sin distinguir mayúsculas; cualquier otro valor impide arrancar.

## Reglas de validación y traducción

1. La respuesta es válida solo si cumple todas las condiciones de [`contracts/ml-service-client.md`](./contracts/ml-service-client.md).
2. Para cada resultado válido: `predictedClass` = clase; `confidence` = probabilidad de esa clase.
3. Si `predictedClass.toQueryIntent()` está vacío → `fallbackReason = UNMAPPED_CLASS`, `hints` vacías.
4. Si no, `intent` = intención traducida y `hints` = `IntentHintExtractor.extract(intent, message)`.
5. La decisión de umbral **no** la toma el adaptador: la toma `IntentFilterMapper` con `effectiveConfidenceThreshold()`
   (confianza ≥ umbral → filtro; menor → `LOW_CONFIDENCE`). Excepción única: el adaptador compara con el mismo umbral para decidir
   la herencia de seguimiento corto (R12) y para fijar `previousIntent` (confiable o nulo).
6. Un fallo del adaptador (excepción) no produce `IntentClassification`: lo convierte el caso de uso en
   `new IntentClassification(POLICY, 0.0, "unknown", TIMEOUT|ERROR, empty)`, como hoy.

## Configuración (`shoplab.chat.intent-routing.*`)

| Propiedad | Variable de entorno | Defecto | Validación |
|---|---|---|---|
| `classifier` | `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER` | `rules` | `rules` o `model` |
| `model-base-url` | `SHOPLAB_CHAT_INTENT_ROUTING_MODEL_BASE_URL` | `http://localhost:8086` | obligatoria si `classifier=model`; URL absoluta |
| `model-confidence-threshold` | `SHOPLAB_CHAT_INTENT_ROUTING_MODEL_CONFIDENCE_THRESHOLD` | sin valor (usa `confidence-threshold`) | `[0, 1]` |
| `llm-model` | `SHOPLAB_CHAT_INTENT_ROUTING_LLM_MODEL` | `chat` | no vacío; solo se usa con la vista previa |
| `confidence-threshold`, `classifier-timeout`, `enabled`, resto | sin cambios | sin cambios | sin cambios |

`enabled=false` sigue significando «sin clasificador» (variante `none`) para cualquier proveedor.

## Vista previa y comparativa

### `RetrievalPreviewRequest` (modificado, aditivo)

Campo opcional `classifier`: `none` | `rules` | `model` | `llm`. Ausente → comportamiento actual sin enrutado.

### `RetrievalPreviewResponse` (modificado, aditivo)

Bloque opcional `intent` (presente solo si se pidió `classifier`): ver [`contracts/preview-and-compare.md`](./contracts/preview-and-compare.md).

### Informe (`shoplab-eval`)

| Entidad | Campos |
|---|---|
| `IntentCaseRow` | `case_id`, `category`, `expected_documents`, por variante: `docs`, `recall`, `routed` (con filtro o no), `reason`, `intent`, `confidence`, `classify_millis`, `total_millis`, `tokens_in`, `tokens_out` |
| `IntentScopeRow` | alcance (global o categoría), por variante: `hit_rate@k`, `recall@k`, `MRR`, y `delta` frente a `none` |
| `LatencyRow` | variante, etapa (`classify`, `total`), muestras, `p50`, `p95` |
| `AgreementRow` | pares de variantes, casos, porcentaje con la misma intención |
| `IntentComparisonReport` | `ks`, `limit`, `model_version`, `threshold`, `dataset`, `generated_at`, filas anteriores, coste de la variante LLM, casos excluidos |

Estados: una variante que no responde en toda la ejecución cancela el informe (FR-026); un caso aislado con fallo se cuenta como
`routed=false` con su `reason` y no se excluye.
