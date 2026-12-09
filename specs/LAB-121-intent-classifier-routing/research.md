# Research: LAB-121 Enrutado del chat con el clasificador de intención

Cada decisión indica qué se eligió, por qué y qué se descartó. No quedan marcadores de aclaración: los cuatro supuestos de la
especificación están confirmados (2026-12-09).

## R1. Dónde vive la lógica y cómo entra en el chat

**Decisión**: un adaptador de salida nuevo, `HttpIntentClassifierClient`, implementa el puerto existente `IntentClassifierPort`
en `infrastructure/out/intent`. El caso de uso (`StreamChatUseCase`) y `IntentFilterMapper` siguen sin conocer el modelo.

**Razón**: LAB-36 diseñó el puerto precisamente para sustituir el clasificador (FR-001). Es el mismo patrón que
`HttpRerankerClient` (LAB-38).

**Descartado**: un servicio intermedio o una biblioteca cliente generada: añaden un salto o bloquean la historia a una
publicación de `shoplab-contracts` (ver R6).

## R2. Una sola llamada por turno: lote en el puerto

**Problema**: hoy `route()` clasifica la pregunta anterior (`previousIntent`) y después el mensaje actual: dos llamadas
secuenciales. Con un servicio remoto serían dos viajes de red y dos esperas de hasta 200 ms.

**Decisión**:
- El puerto gana `default Mono<List<IntentClassification>> classifyAll(List<IntentClassificationRequest> requests)`,
  que por defecto clasifica uno a uno (las reglas no cambian). `classify` pasa a ser un caso del lote en el adaptador HTTP.
- `IntentClassificationRequest` gana el campo opcional `previousQuestion` (texto de la última pregunta real). El adaptador HTTP
  envía `[previousQuestion?, message]` en un solo `POST /v1/intent`.
- El resultado del mensaje actual lleva `previousIntent` (el de la pregunta anterior, ya traducido y con el umbral aplicado
  por el adaptador). `IntentClassifierPort` gana `default boolean resolvesPreviousIntent() { return false; }`; el caso de uso
  solo llama al `previousIntent()` de hoy cuando el clasificador no lo resuelve (reglas).

**Razón**: el efecto es local: el camino de las reglas queda byte a byte como en LAB-36 y el del modelo hace una llamada.

**Descartado**: (a) dos llamadas en paralelo: sigue siendo doble carga y doble fallo; (b) cachear la intención de la pregunta
anterior en el historial: exige persistir un dato nuevo en cada turno; (c) clasificar solo el mensaje actual y perder el
corte de contexto al cambiar de tema: contradice FR-006.

## R3. Traducción de clases y vía sin filtro

**Decisión**: tabla fija en `IntentRoutingConstants` y un enum `ModelIntentClass` (`POLITICA`, `PRODUCTO`, `PEDIDO`,
`ESCALADO`, `CHARLA`, con su valor externo como en LAB-117):

| Clase del modelo | Resultado |
|---|---|
| `politica` | `QueryIntent.POLICY` |
| `producto` | `QueryIntent.PRODUCT` |
| `pedido` | `QueryIntent.ORDER` |
| `escalado`, `charla` | sin filtro: `fallbackReason = UNMAPPED_CLASS`, `predictedClass` conserva la clase |
| cualquier otra | respuesta inválida (R5) |

`IntentFallbackReason` gana `UNMAPPED_CLASS` (`unmapped_class`). Un `IntentClassification` de clase sin filtro lleva
`isFallback() == true`, de modo que `IntentFilterMapper` ya lo enruta a `defaultKnowledge()` sin cambios de lógica.

**Razón**: reutiliza el camino de fallback de LAB-36 y deja la clase predicha visible (FR-002, FR-018).

**Descartado**: ampliar `QueryIntent` con `ESCALATION` y `SMALL_TALK`: obligaría a decidir qué hace cada rama del `switch` del
mapper y arrastra LAB-40 y LAB-114 (fuera de alcance, FR-027).

## R4. Restricciones de filtro: extractor compartido

**Decisión**: se extrae de `RuleBasedIntentClassifier` un `IntentHintExtractor` (`IntentFilterHints extract(QueryIntent, String
message)`), con la normalización que ya hace (`normalizeForPatterns`, `normalizeWords`, `stripLeadingCourtesies`). Las reglas
lo usan igual que antes; el adaptador HTTP lo llama con la intención traducida cuando la predicción es política, producto o
pedido. Las pruebas de `RuleBasedIntentClassifierTests` no cambian.

**Razón**: FR-004: el modelo no produce pistas y el contrato de filtros no debe cambiar. Una única fuente evita divergencias.

## R5. Validación de la respuesta y degradación

**Decisión**: `MlIntentResponseValidator` convierte la respuesta en un valor válido o lanza `InvalidIntentResponseException`
(tipada). Es inválida si: el cuerpo está vacío o ilegible; `results` es nulo o su tamaño ≠ nº de mensajes; `modelVersion` está
en blanco; la intención no es una de las cinco clases; falta alguna de las cinco probabilidades o alguna está fuera de `[0, 1]`
o no son finitas; las probabilidades no suman 1 (±1e-3, más laxo que el ±1e-6 del servicio por si el JSON redondea); la clase
predicha no es la de mayor probabilidad (tolerando empates). Se descarta entera (FR-012).

Mapa de fallos a `IntentFallbackReason` en el caso de uso (el motivo ya existente): tiempo agotado → `TIMEOUT`; cualquier otro
error (conexión, 4xx/5xx, `503` no listo, respuesta inválida) → `ERROR`. El subtipo (p. ej. `not_ready`, `invalid_response`)
va a un registro de nivel `WARN` con el tipo de excepción y a una etiqueta acotada de la métrica de llamadas (R8), nunca el
texto.

**Descartado**: reintentos, apertura de circuito y caché de la última intención: FR-013 prohíbe reintentar dentro del turno y la
constitución (VII) pide no añadir mecanismos sin evidencia. Un fallo sostenido cuesta como máximo el tiempo límite por turno
(SC-002). Si la medición en DEV lo desmiente, un circuito sencillo queda como mejora posterior.

## R6. Contrato y cliente HTTP

**Decisión**: cliente escrito a mano con `WebClient` (como `HttpRerankerClient`), construido por `IntentClassifierConfig` solo
cuando el proveedor es `model`, reenviando `X-Request-Id` y `traceparent` con el filtro `RetrievalClientConfig.propagateRequest()`
ya existente (FR-021). Una prueba de contrato compara lo que el adaptador depende (ruta, `messages[].text`, `modelVersion`,
`results[].intent`, las cinco `probabilities`, códigos de error) con `openapi/ml/v1/ml-api.yaml` del paquete publicado
`shoplab-contracts` y falla si divergen (FR-022).

**Riesgo cerrado en la primera tarea (T002)**: el artefacto `shoplab-contracts` 1.8.0 que usa el chat **no** trae
`ml/v1/ml-api.yaml` como recurso, así que `MlServiceContractTests` lee una copia fijada en
`src/test/resources/contracts/ml/ml-api.yaml` con un comentario de cabecera que cita el origen. Queda pendiente actualizarla
(o leerla del paquete) cuando `shoplab-contracts` publique el contrato de `ml-service`.

**Descartado**: cliente generado desde el contrato: el paquete publicado hoy solo trae las interfaces de otros servicios y
bloquearía la historia a una publicación; se adopta después sin tocar el puerto.

## R7. Configuración, selección y umbral

**Decisión**: bajo `shoplab.chat.intent-routing` se añaden `classifier` (`rules` por defecto o `model`), `model-base-url`,
`model-confidence-threshold` (opcional) y `llm-model` (solo vista previa). `IntentRoutingProperties` conserva su constructor de
9 argumentos y su validación; se añade el método `effectiveConfidenceThreshold()`: el del modelo si el proveedor es `model` y está
definido, si no `confidence-threshold`. `IntentFilterMapper` y la clasificación de la pregunta anterior usan siempre
`effectiveConfidenceThreshold()`. Validaciones al arrancar con mensaje que nombra la propiedad: umbral fuera de `[0, 1]`,
`classifier=model` sin `model-base-url`, proveedor desconocido (FR-015).

**Razón**: las probabilidades de cinco clases no tienen la escala de las puntuaciones de las reglas (supuesto del spec); un umbral
propio del modelo permite fijarlo con la medición sin alterar las reglas (FR-016). El valor por defecto de
`model-confidence-threshold` queda sin definir hasta `validation.md`; mientras `classifier=rules` no tiene efecto.

**Tiempo máximo**: se reutiliza `classifier-timeout` (200 ms). El p95 medido de `ml-service` es 33–46 ms (validación de LAB-120).

## R8. Observabilidad

**Decisión (traza)**: `TurnTrace.intentRouting` conserva `intent`, `intent_confidence`, `intent_classifier`, `intent_fallback` y
añade, solo cuando existen, `intent_model_version` (versión devuelta) e `intent_predicted` (clase predicha del modelo, también
con baja confianza o clase sin filtro). Con fallo del adaptador no se escribe ninguno de los dos (FR-019).

**Decisión (métricas)**: la métrica de intención ya existente (`recordIntentClassification`) gana la etiqueta acotada
`classifier` (`rule-based-v1`, `ml-service`, `disabled`, `unknown`) y el motivo `unmapped_class`; la de duración también. Se
añade un contador de llamadas del adaptador por resultado (`ok`, `timeout`, `not_ready`, `invalid_response`, `error`). Etiquetas
cerradas: sin texto, sin identificadores (FR-020).

**Registros**: el adaptador registra tipo de excepción, tamaño del lote y duración; nunca el texto (FR-021). Una prueba de
privacidad (`HybridSearchLogSafetyTests` es el precedente) lo comprueba con un mensaje con datos de ejemplo.

## R9. La comparativa y la vista previa

**Decisión**: `POST /api/v1/chat/retrieval-preview` (solo con `preview-enabled`) acepta un campo opcional `classifier`
(`none`, `rules`, `model`, `llm`). Sin él se comporta exactamente como hoy (sin enrutado). Con él, `IntentPreviewRouter` clasifica
con esa variante, aplica `IntentFilterMapper` con el umbral efectivo, busca con el filtro inicial y, si no hay resultados, con la
relajación (una vez), y la respuesta añade un bloque `intent` (clase predicha, confianza, clasificador, versión del modelo,
motivo de no filtrar, si se filtró, si se relajó, milisegundos de clasificación y tokens del LLM). Como en LAB-37/LAB-38 la
vista previa no aplica el umbral de similitud: mide el orden y el filtro.

`shoplab-eval intent-compare` pide las cuatro variantes para cada caso del golden con los mismos parámetros y calcula, con
`retrieval_metrics` de LAB-28, `hit_rate@k`, `recall@k` y `MRR` (global y por categoría) con su diferencia frente a `none`;
latencia de la clasificación y de la llamada completa (mediana y p95); tokens y coste de la variante LLM; casos con filtro frente
a sin filtro y motivo; y una matriz de acuerdo entre variantes. Falla con mensaje claro si falta alguna variante (FR-026). Salida
CSV y resumen como `rerank-compare`.

**Sobre «intención acertada»**: el golden de LAB-27 no tiene intención esperada, solo categoría. Por eso el informe no calcula
exactitud contra una etiqueta que no existe: informa el reparto de intenciones por variante y el acuerdo entre ellas. La
etiqueta de LAB-117 sí permitiría medir exactitud, pero ese dataset no es el golden de retrieval; queda como mejora fuera de
alcance (se anota en `validation.md`).

**Descartado**: reiniciar el chat con cada configuración para medir cada variante: lento, poco reproducible y mezcla ruido de
arranque; y medir con el endpoint de streaming completo: añade al ruido la generación del LLM.

## R10. Variante LLM (solo medición)

**Decisión**: `LlmIntentClassifier` (adaptador en `infrastructure/out/intent`, solo se crea con `preview-enabled`) pide a la
pasarela de modelos un JSON con una de las tres intenciones o `none`, usando el alias `llm-model` (por defecto `chat`). Las
restricciones de filtro las pone el mismo `IntentHintExtractor`, así la única diferencia entre variantes es la intención. Devuelve
tokens de entrada y salida de la respuesta del modelo. Cualquier respuesta no interpretable es fallback `ERROR`.

**Coste**: tokens medidos; coste = tokens × precio de referencia por millón (`--llm-price-in/--llm-price-out`, por defecto 0, que
es el coste en dinero de un modelo local con Ollama); el informe lo dice y añade la latencia como coste real. Las variantes
`rules` y `model` se informan con 0 tokens y su tiempo de cómputo.

**Razón**: se mide el coste que cuesta de verdad la alternativa sin inventar un precio. El prompt de la variante es una
constante: no es un prompt de producción y no entra en la gestión de LAB-85.

## R11. Compose y entornos

**Decisión**: el servicio `chat-service` del compose recibe `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER` (`rules` por defecto),
`..._MODEL_BASE_URL` (`http://ml-service:8000`), `..._MODEL_CONFIDENCE_THRESHOLD` y `SHOPLAB_CHAT_QUERY_REWRITE_PREVIEW_ENABLED`
ya existe. `ml-service` está en el perfil `mlops`; sin él, con `classifier=model` el chat degrada (FR-011). `chat-service` no
añade `depends_on` de `ml-service` (es opcional y el chat debe arrancar sin él). El clúster de DEV no se toca: usa `rules`
por defecto y `ml-service` llega con LAB-123. El cambio de infraestructura de este repositorio es parte de la historia (memoria
del proyecto: los cambios de infra necesarios no se difieren).

## R12. Seguimiento corto con el modelo

**Decisión**: el adaptador aplica la misma regla de LAB-36: si la predicción del mensaje no alcanza el umbral efectivo, el mensaje
es un seguimiento corto (`request.shortFollowUp()`) y la pregunta anterior resolvió una intención confiable, hereda esa intención
con confianza 0,75 (la constante de LAB-36), motivo `NONE` y pistas extraídas del seguimiento; el clasificador sigue siendo
`ml-service` y la traza conserva la clase predicha y la versión. Si no hay intención anterior fiable, queda en baja confianza.

**Razón**: FR-006 (no perder el comportamiento de LAB-36) y evita que «¿y en cuántas cuotas?» (poco informativo para el modelo)
pierda el filtro de política.
