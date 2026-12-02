# Contrato: Configuración, Observabilidad y Trazas (LAB-36)

Propiedades externalizadas, métricas Micrometer/Prometheus y extensión aditiva de trazas Langfuse OTLP entre `shoplab-chat-service` y `shoplab-retrieval-service`.

---

## 1. Propiedades en `shoplab-chat-service` (`shoplab.chat.intent-routing.*`)

Enlazadas mediante `@ConfigurationProperties(prefix = "shoplab.chat.intent-routing")` con `@Validated`:

| Propiedad Spring | Variable de entorno | Valor por defecto | Reglas / Rango |
|---|---|---|---|
| `shoplab.chat.intent-routing.enabled` | `SHOPLAB_CHAT_INTENT_ROUTING_ENABLED` | `true` | Activa/desactiva clasificación y filtros por intención |
| `shoplab.chat.intent-routing.confidence-threshold` | `SHOPLAB_CHAT_INTENT_ROUTING_CONFIDENCE_THRESHOLD` | `0.60` | `0.0..1.0`; por debajo activa respaldo `KNOWLEDGE` |
| `shoplab.chat.intent-routing.product-similarity-threshold` | `SHOPLAB_CHAT_INTENT_ROUTING_PRODUCT_SIMILARITY_THRESHOLD` | `0.45` | `0.0..1.0`; umbral mínimo para chunks `PRODUCT` |
| `shoplab.chat.intent-routing.classifier-timeout` | `SHOPLAB_CHAT_INTENT_ROUTING_CLASSIFIER_TIMEOUT` | `200ms` | `> 0ms`; timeout máximo del puerto de clasificación |
| `shoplab.chat.intent-routing.relax-policy-filters` | `SHOPLAB_CHAT_INTENT_ROUTING_RELAX_POLICY_FILTERS` | `true` | Reintentar `KNOWLEDGE` amplio si `topics`/`documentType` devuelve `0` |
| `shoplab.chat.intent-routing.relax-order-filters` | `SHOPLAB_CHAT_INTENT_ROUTING_RELAX_ORDER_FILTERS` | `true` | Reintentar `KNOWLEDGE` amplio si `order-topics` devuelve `0` |
| `shoplab.chat.intent-routing.relax-inferred-product-category` | `SHOPLAB_CHAT_INTENT_ROUTING_RELAX_INFERRED_PRODUCT_CATEGORY` | `true` | Reintentar `PRODUCT` amplio si `category` inferida devuelve `0` |
| `shoplab.chat.intent-routing.relax-explicit-product-filters` | `SHOPLAB_CHAT_INTENT_ROUTING_RELAX_EXPLICIT_PRODUCT_FILTERS` | `false` | Por defecto **no** ignora `minPrice`/`maxPrice`/`inStock` explícitos |
| `shoplab.chat.intent-routing.order-topics` | `SHOPLAB_CHAT_INTENT_ROUTING_ORDER_TOPICS` | `shipping,returns,payments,warranty` | Subconjunto no vacío de temas permitidos para `ORDER` |

---

## 2. Propiedades en `shoplab-retrieval-service` (`shoplab.retrieval.filters.*`)

| Propiedad Spring | Variable de entorno | Valor por defecto | Reglas |
|---|---|---|---|
| `shoplab.retrieval.filters.max-category-length` | `SHOPLAB_RETRIEVAL_FILTERS_MAX_CATEGORY_LENGTH` | `100` | `1..200` |
| `shoplab.retrieval.filters.allowed-topics` | `SHOPLAB_RETRIEVAL_FILTERS_ALLOWED_TOPICS` | `shipping,returns,warranty,payments,privacy` | Lista blanca de `topic` en `KNOWLEDGE` |
| `shoplab.retrieval.filters.allowed-document-types` | `SHOPLAB_RETRIEVAL_FILTERS_ALLOWED_DOCUMENT_TYPES` | `policy,faq` | Lista blanca de `type` en `KNOWLEDGE` |

---

## 3. Entorno y Despliegue (`shoplab-helpdesk` y `shoplab-infra`)

- **`shoplab-gateway`**: Sin cambios (ya enruta `/api/chat/**` y `/api/knowledge/**`).
- **`shoplab-frontend`**: Sin cambios (contrato SSE `sources`/`token`/`done`/`error` intacto).
- **`NetworkPolicy` en `shoplab-infra`**: Sin cambios (`chat-service` ya tiene salida hacia `retrieval-service:8080`).
- **Configuración opcional**: Todas las propiedades de `shoplab.chat.intent-routing.*` y `shoplab.retrieval.filters.*` tienen valores por defecto operativos; `infra/docker-compose.yml` y `shoplab-infra/apps/chat-service/base/configmap.yaml` pueden exponer `SHOPLAB_CHAT_INTENT_ROUTING_ENABLED` (default `true`) para permitir conmutación rápida sin redespliegue de imagen.

---

## 4. Métricas Micrometer / Prometheus (Cardinalidad Acotada)

### `shoplab-chat-service`

| Métrica Micrometer | Prometheus | Tipo | Etiquetas permitidas |
|---|---|---|---|
| `shoplab.chat.intent.classifications` | `shoplab_chat_intent_classifications_total` | Counter | `intent` (`policy` \| `product` \| `order`), `outcome` (`matched` \| `fallback_low_confidence` \| `fallback_error` \| `fallback_timeout` \| `disabled`), `classifier` |
| `shoplab.chat.intent.filter.relaxations` | `shoplab_chat_intent_filter_relaxations_total` | Counter | `intent` (`policy` \| `product` \| `order`), `outcome` (`applied` \| `exhausted`) |
| `shoplab.chat.intent.classification.duration` | `shoplab_chat_intent_classification_duration_seconds` | Timer | `intent` (`policy` \| `product` \| `order` \| `fallback`) |

### `shoplab-retrieval-service`

| Métrica Micrometer | Prometheus | Tipo | Etiquetas permitidas |
|---|---|---|---|
| `retrieval.search.filtered` | `retrieval_search_filtered_total` | Counter | `source_type` (`knowledge` \| `product`), `has_secondary_filters` (`true` \| `false`) |
| `retrieval.search.filter.validation.errors` | `retrieval_search_filter_validation_errors_total` | Counter | `reason` (`invalid_source` \| `invalid_topic` \| `invalid_doc_type` \| `invalid_price_range` \| `invalid_category` \| `incompatible_filter`) |

> Prohibido incluir `query`, texto de mensaje del cliente, `category`, `productId` o `orderId` en etiquetas de métricas o logs (Constitución VI).

---

## 5. Atributos aditivos en Trazas OTLP Langfuse (extiende LAB-64)

Complementa `specs/LAB-64-langfuse-llm-traces/contracts/trace-schema.md` sin romper atributos existentes:

| Span | Atributo | Tipo / Valores | Notas |
|---|---|---|---|
| `chat-turn` | `langfuse.trace.metadata.intent` | `policy` \| `product` \| `order` | Ausente en turnos `SmallTalk` |
| `chat-turn` | `langfuse.trace.metadata.intent_confidence` | Número en `0.0..1.0` | Confianza reportada por `IntentClassifierPort` |
| `chat-turn` | `langfuse.trace.metadata.intent_classifier` | `rule-based-v1` \| `disabled` | `LAB-121` añadirá aquí la versión del modelo ML |
| `chat-turn` | `langfuse.trace.metadata.intent_fallback` | `none` \| `low_confidence` \| `error` \| `timeout` \| `disabled` | Indica si se degradó al flujo por defecto |
| `retrieval` | `langfuse.observation.metadata.filter_source_type` | `knowledge` \| `product` | Origen consultado en `retrieval-service` |
| `retrieval` | `langfuse.observation.metadata.filter_applied` | `true` \| `false` | Si hubo predicados secundarios activos |
| `retrieval` | `langfuse.observation.metadata.filter_relaxed` | `true` \| `false` | Si se ejecutó la relajación de respaldo |
