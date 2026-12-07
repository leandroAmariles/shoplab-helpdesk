# Data Model: LAB-155

Solo cambia un tipo interno de `chat-service`; no hay datos persistidos ni contratos externos.

## RewrittenQueryPlan

| Campo | Antes | Después |
|---|---|---|
| `fallbackReason` | `Optional<QueryRewriteFallbackReason>`, nunca `null` | `QueryRewriteFallbackReason`, `null` si no hubo respaldo |

El resto de campos y sus validaciones no cambian. La vista previa de recuperación sigue devolviendo `fallbackReason`
como el nombre del motivo o `null`.
