# Modelo de datos: LAB-146

No hay entidades, tablas ni DTO nuevos. Estado que se añade al servicio, solo en memoria:

| Elemento | Tipo | Función |
|---|---|---|
| `passRunning` en `PromptRefresher` | `AtomicBoolean` | Una sola pasada (carga + publicación) a la vez; la que llega con otra en curso se omite |
| Limitador de avisos en `PromptPublisher` | `KeyedWarnThrottle` (existente) | Un aviso de fallo de publicación por prompt cada 5 minutos |

## Resultado de refrescar un prompt (`RefreshOutcome`, existente)

| Resultado | Qué significa | ¿Publica? |
|---|---|---|
| `MISSING` | Langfuse respondió 404 con la etiqueta de producción | Sí, si `publish-missing` está activo y `latest` también da 404 |
| `FAILED` | Error de conexión, tiempo agotado o 5xx | **Nunca** (FR-003) |
| `INVALID` / `UPDATED` / `UNCHANGED` | El prompt existe | No |
