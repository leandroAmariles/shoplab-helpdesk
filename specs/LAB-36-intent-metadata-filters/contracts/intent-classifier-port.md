# Contrato: Puerto de Clasificación de Intención (`IntentClassifierPort`)

Define la frontera hexagonal dentro de `shoplab-chat-service` entre el caso de uso conversacional (`StreamChatUseCase`) y la estrategia de clasificación de intención, garantizando la sustitución limpia del clasificador inicial de LAB-36 por `ml-service` en `LAB-121`.

---

## 1. Interfaz del puerto (`com.shoplab.chat.application.port.out`)

```java
public interface IntentClassifierPort {
    Mono<IntentClassification> classify(IntentClassificationRequest request);
}
```

### Registros de entrada y salida (`com.shoplab.chat.domain.model`)

```java
public enum QueryIntent {
    POLICY,
    PRODUCT,
    ORDER
}

public enum IntentFallbackReason {
    NONE,
    LOW_CONFIDENCE,
    ERROR,
    TIMEOUT,
    DISABLED
}

public record IntentFilterHints(
        List<String> topics,
        String documentType,
        String category,
        BigDecimal minPrice,
        BigDecimal maxPrice,
        Boolean inStock) {
    public static IntentFilterHints empty() {
        return new IntentFilterHints(List.of(), null, null, null, null, null);
    }
}

public record IntentClassificationRequest(
        String message,
        QueryIntent previousIntent,
        boolean shortFollowUp) {
}

public record IntentClassification(
        QueryIntent intent,
        double confidence,
        String classifierId,
        IntentFallbackReason fallbackReason,
        IntentFilterHints hints) {

    public boolean isFallback() {
        return fallbackReason != null && fallbackReason != IntentFallbackReason.NONE;
    }
}
```

---

## 2. Semántica y garantías del contrato

1. **Precedencia de `SmallTalk` (LAB-114)**: `StreamChatUseCase` evalúa `SmallTalk.handles(message)` antes de llamar a `IntentClassifierPort`. Ninguna cortesía pura llega al clasificador.
2. **Reactividad sin bloqueo**: `classify(...)` devuelve `Mono<IntentClassification>` y nunca bloquea hilos Netty. El clasificador inicial `RuleBasedIntentClassifier` opera en CPU pura mediante `Mono.fromSupplier(...)`; el futuro adaptador `HttpMlIntentClassifierAdapter` (LAB-121) usará `WebClient` no bloqueante con timeout acotado.
3. **Degradación controlada garantizada**:
   - Si el adaptador emite un error o excede `shoplab.chat.intent-routing.classifier-timeout`, `StreamChatUseCase` (o un decorador/resiliencia en el flujo) aplica `.onErrorResume(...)` devolviendo una clasificación de respaldo (`intent = POLICY`, `fallbackReason = ERROR` o `TIMEOUT`, `hints = empty()`) que enruta hacia `sourceType = KNOWLEDGE` sin filtros secundarios.
   - Si `confidence < shoplab.chat.intent-routing.confidence-threshold` (`0.60`), se trata como `fallbackReason = LOW_CONFIDENCE` con idéntica ruta segura `KNOWLEDGE` sin filtros secundarios.
4. **Privacidad**: ni `IntentClassifierPort` ni el caso de uso registran `request.message()` en logs ni en etiquetas Prometheus.

---

## 3. Reglas de conversación multi-turno (LAB-24)

| Escenario de turno | `previousIntent` | `shortFollowUp` | Comportamiento |
|---|---|---|---|
| Turno único o nuevo tema claro (`"busco zapatillas para lluvia"`) | `null` o cualquiera | `false` | Clasifica solo el mensaje actual; si cambia respecto al turno previo, **no** antepone la pregunta anterior en `searchText`. |
| Seguimiento corto dependiente (`"¿y más baratas?"`, `"¿y en stock?"`) | `PRODUCT` | `true` | Si la confianza autónoma es baja o faltan sustantivos de producto, reutiliza `previousIntent = PRODUCT`, extrae nuevas pistas (`inStock=true`) y compone `searchText` con el turno anterior. |
| Seguimiento de política (`"¿y si es internacional?"`) | `POLICY` | `true` | Mantiene `POLICY` y compone `searchText` con la pregunta anterior sobre envíos/devoluciones (LAB-24). |

---

## 4. Compatibilidad futura con `ml-service` (LAB-117 / LAB-118 / LAB-120 / LAB-121)

El clasificador entrenado en `ml/` (LAB-118) produce cinco etiquetas: `politica`, `producto`, `pedido`, `escalado`, `charla`. Cuando `LAB-121` implemente el adaptador HTTP hacia `POST /v1/intent` de `ml-service`, el mapeo al contrato de LAB-36 será directo sin tocar el dominio de recuperación:

| Etiqueta `ml-service` (LAB-118) | Mapeo en `LAB-121` hacia LAB-36 |
|---|---|
| `politica` | `QueryIntent.POLICY` (`KNOWLEDGE`) |
| `producto` | `QueryIntent.PRODUCT` (`PRODUCT`) + extractor de pistas de precio/stock/categoría |
| `pedido` | `QueryIntent.ORDER` (`KNOWLEDGE` operativo en F3; MCP `order-service` en F4) |
| `charla` | Interceptado antes por `SmallTalk` o respaldo seguro |
| `escalado` | Respaldo/política de soporte (`KNOWLEDGE` o flujo de escalado de LAB-40/F4) |
