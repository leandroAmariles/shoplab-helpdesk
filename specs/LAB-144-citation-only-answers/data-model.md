# Data model

Sin cambios de esquema, de forma de la API ni de eventos SSE.

## Turno de producto (`chat-service`)

Un turno con al menos un fragmento y en el que el `source` de **todos** empieza por `catalog:`.

| Turno | Prompts | Temperatura |
|---|---|---|
| de producto | `chat-system-products`, `chat-context-products` | 0,2 (`product-temperature`, de 0 a 2) |
| con documentos o mezclado | `chat-system`, `chat-context` | no se envía |
| sin fragmentos | `chat-system`, `chat-empty-context` | no se envía |

`chat-context-products` exige `{query}` y `{context}` y ninguna otra variable.

Una medición de calidad guardada en `eval-service` lista exactamente los cuatro prompts generales o exactamente los seis.

## ProductCase (`product-answers.jsonl`, una por línea)

| Campo | Regla |
|---|---|
| `id` | `P` + tres dígitos, único |
| `question` | texto no vacío, tal como lo escribiría un cliente |

Claves desconocidas, ids repetidos o un archivo sin casos son errores.

## AttemptResult

| Campo | Regla |
|---|---|
| `case_id`, `attempt`, `request_id` | identifican el turno |
| `answer` | texto recibido |
| `defects` | subconjunto de los defectos del contrato; vacío = intento correcto |
