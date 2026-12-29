# Data model: LAB-137

No cambia ningún esquema ni migración. Son las tablas de LAB-24 y LAB-33 (`db/migration/chat`, V2 y V3).

## `chat.conversation_turn`

| Columna | Tipo | Notas |
| --- | --- | --- |
| `id` | `bigint` identity | orden de los turnos |
| `turn_id` | `uuid` único | lo genera la base; va en `done` |
| `conversation_id` | `uuid` | índice `(conversation_id, id DESC)` |
| `question`, `answer` | `text` no vacíos | nunca uno sin el otro |
| `delivered_documents` | `text[]`, por defecto `{}` | |
| `trace_id` | `text` nulo, 32 hex | |
| `created_at` | `timestamptz` | |

## `chat.feedback`

Una fila por turno (`turn_ref` único, borrado en cascada). `rating` `UP`/`DOWN`, `comment` nulo (1..500),
`promoted_case_id` único (`G<NNN>`), `promoted_case_jsonl`, `promoted_at`, `created_at`, `updated_at`. Los tres campos de
promoción van juntos y solo con `DOWN`.

## Estados de una valoración

`sin valorar` → `UP` | `DOWN` (se puede cambiar) → desde `DOWN`, `promovida` (ya no cambia).

Correspondencia de tipos con el driver: [research.md](research.md), D-6.
