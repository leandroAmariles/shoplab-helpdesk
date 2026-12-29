# Contrato de los puertos de persistencia del chat

Los dos modos cumplen lo mismo; la batería de pruebas se escribe contra esta tabla. Las firmas de los puertos no
cambian. Los contratos HTTP son los de `shoplab-contracts` y tampoco cambian.

| Operación | Resultado | Errores | Transacción | Al cancelar (`r2dbc`) |
| --- | --- | --- | --- | --- |
| `ConversationMemoryPort.recent(id, limit)` | últimos `limit` turnos, del más antiguo al más nuevo; lista vacía si no hay o `limit <= 0` | `ConversationMemoryException(READ)` | no | `cancelRequest()` y se descarta la conexión |
| `ConversationMemoryPort.saveTurn(id, turn)` | `turnId` | `ConversationMemoryException(WRITE)` | una sentencia | el turno queda entero o no queda |
| `FeedbackStorePort.upsert(command)` | la valoración guardada | `FeedbackTurnNotFoundException`, `FeedbackAlreadyPromotedException`, `ConversationMemoryException(WRITE)` | sí | rollback |
| `FeedbackStorePort.list(query, base)` | totales, contadores, siguiente `G<NNN>`, elementos por `created_at DESC, id DESC` | `ConversationMemoryException(READ)` | no | se abandona |
| `FeedbackStorePort.promote(turnId, caseId, jsonl)` | el elemento promovido | `FeedbackTurnNotFoundException`, `FeedbackAlreadyPromotedException`, `FeedbackNotNegativeException`, `ConversationMemoryException(WRITE)` | sí | rollback |

Ningún error, log ni span incluye textos ni identificadores de turno o conversación.
