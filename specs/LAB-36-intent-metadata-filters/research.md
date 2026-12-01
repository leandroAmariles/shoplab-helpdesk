# Research: LAB-36 Filtros por metadatos según la intención

Hallazgos y decisiones arquitectónicas para introducir la clasificación de intención (`POLICY`, `PRODUCT`, `ORDER`) en `shoplab-chat-service` y aplicar filtros por metadatos validados en el `VectorStore` de `shoplab-retrieval-service`, manteniendo compatibilidad total con F2 (`shoplab-eval`), `SmallTalk` (LAB-114), LAB-34 y la futura integración con `ml-service` (LAB-121).

---

## D-1. Clasificador inicial determinista detrás de `IntentClassifierPort` reactivo (preparado para `LAB-121`)

- **Decision**: Definir el puerto reactivo `IntentClassifierPort` en `shoplab-chat-service` con firma `Mono<IntentClassification> classify(IntentClassificationRequest request)`.
  - La implementación inicial de F3 (`RuleBasedIntentClassifier`) es un clasificador determinista en CPU basado en léxico ponderado y extracción por patrones normalizados (soporte bilingüe `es`/`pt`, normalización Unicode NFD, eliminación de tildes/signos repetidos y limpieza del prefijo de cortesía en mensajes mixtos).
  - Devuelve `QueryIntent` (`POLICY`, `PRODUCT`, `ORDER`), `confidence` en `[0.0, 1.0]`, `classifierId` (`"rule-based-v1"`), indicador `fallback` y pistas estructuradas opcionales `IntentFilterHints` (`topics`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`).
  - Precedencia estricta: `SmallTalk` (LAB-114) se evalúa **antes** que `IntentClassifierPort`; las cortesías puras nunca invocan el clasificador de intención ni `retrieval-service`.
  - Reglas de desambiguación cuando hay solapamiento léxico:
    1. Señales normativas de política (`devolver`, `reembolso`, `garantía`, `plazo`, `métodos de pago`, `cuotas`, `boleto`, `privacidad`, `datos personales`, `cookies`, `política`, `devolução`, `reembolso`, `garantia`) prevalecen sobre sustantivos de producto (p. ej. `"devolver zapatos"` → `POLICY`, `topics = [returns]`).
    2. Señales de compra realizada, entrega en curso o incidencia personal (`mi pedido`, `rastrear`, `seguimiento`, `número de pedido`, `llegó dañado`, `no llegó`, `atrasado`, `cancelar mi pedido`, `meu pedido`, `rastreamento`) → `ORDER`.
    3. Señales de exploración de catálogo, producto, precio o stock (`busco`, `quiero comprar`, `recomiéndame`, `zapatillas para lluvia`, `menos de 200`, `entre 50 y 150`, `en stock`, `disponible`, categorías de Olist) → `PRODUCT`, extrayendo `minPrice`, `maxPrice`, `inStock` y pista de `category` cuando sean explícitos.
  - Si `confidence < shoplab.chat.intent-routing.confidence-threshold` (`0.60` por defecto) o si ocurre un error/timeout (`onErrorResume`), el sistema activa el respaldo controlado (`fallback = true`) hacia `KNOWLEDGE` sin filtros secundarios restrictivos.
- **Rationale**:
  - Mantiene latencia determinista de microsegundos/sub-milisegundos (`< 50 ms` p95), cero dependencias de red adicionales en CI y cero superficie nueva de prompt injection.
  - Al encapsular el clasificador detrás de `IntentClassifierPort` con respuesta `Mono<IntentClassification>`, `LAB-121` podrá sustituirlo por `HttpMlIntentClassifierAdapter` (`ml-service` vía `WebClient`) sin modificar `StreamChatUseCase` ni el contrato de filtros hacia `retrieval-service`.
- **Alternatives rejected**:
  - *Clasificador basado en llamada al LLM en cada turno*: añade latencia considerable en CPU local, duplica coste y abre una segunda superficie de inyección; además la extracción estructurada vía `StructuredOutputValidationAdvisor` con JSON Schema pertenece a `LAB-87`.
  - *Embeber el artefacto `.joblib` de scikit-learn (LAB-118) dentro de Java*: acopla el runtime JVM a Python/ONNX y rompe la frontera de microservicio explícita definida para `ml-service` en `LAB-120` y `LAB-121`.
- **Risks / Consequences**: Un clasificador por reglas puede tener menor cobertura ante paráfrasis complejas que el modelo supervisado de LAB-118; se mitiga mediante el umbral de confianza con respaldo seguro a `KNOWLEDGE` y la sustitución directa prevista en `LAB-121`.

---

## D-2. Extensión aditiva y retrocompatible de `shoplab-contracts` (`openapi/retrieval/v1/retrieval-api.yaml`)

- **Decision**: Ampliar el contrato existente `GET /api/knowledge/search` en `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml` con parámetros de consulta opcionales:
  - `sourceType` (`KNOWLEDGE` | `PRODUCT`, por defecto `KNOWLEDGE`)
  - `topics` (lista de temas permitidos: `shipping`, `returns`, `warranty`, `payments`, `privacy`)
  - `documentType` (`policy` | `faq`)
  - `category` (cadena normalizada para `PRODUCT`)
  - `minPrice` (`number >= 0`)
  - `maxPrice` (`number >= 0`)
  - `inStock` (`boolean`)
  - Adicionalmente, ampliar `GET /api/knowledge/products/search` (LAB-34) con los mismos parámetros opcionales de producto (`category`, `minPrice`, `maxPrice`, `inStock`), delegando en el mismo motor de consulta filtrada del `VectorStore` con `sourceType = PRODUCT`.
  - Cuando `GET /api/knowledge/search` se invoca con `sourceType = PRODUCT`, los elementos devueltos mantienen el esquema `KnowledgeSearchResult` con `source = "catalog:olist"`, `title` legible (`"Producto · <categoría legible>"`), `section` con resumen operativo (`"Ref. <productId corto> · R$ <precio> · En stock/Agotado"` o equivalente), `content` con el texto del chunk, `score` y `metadata` JSONB completa (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`).
- **Rationale**:
  - Ambos endpoints viven bajo `/api/knowledge/**`, por lo que `shoplab-gateway` ya los enruta hacia `retrieval-service` sin ningún cambio de configuración ni despliegue.
  - `shoplab-chat-service` sigue consumiendo una única interfaz `@HttpExchange` generada (`KnowledgeSearchApi`) desde `shoplab-contracts`, evitando mantener dos clientes HTTP y dos mappers paralelos para recuperar contexto.
  - Sin los nuevos parámetros, `GET /api/knowledge/search` y `GET /api/knowledge/products/search` conservan el 100 % de su comportamiento previo, protegiendo `shoplab-eval` (F2) y los consumidores de LAB-34.
- **Alternatives rejected**:
  - *Crear un nuevo endpoint `POST /api/knowledge/search/filtered`*: introduce duplicación de contratos y DTOs innecesaria para filtros escalares simples (los parámetros caben con holgura dentro del límite de 64 KB configurado en LAB-129 D-7).
  - *Hacer que `chat-service` llame a `/api/knowledge/search` para políticas y `/api/knowledge/products/search` para productos*: duplica puertos, adaptadores HTTP y contratos consumidor/productor para una misma operación semántica sobre el `VectorStore`.
- **Risks / Consequences**: Requiere publicar una nueva versión menor de `shoplab-contracts` y regenerar los stubs Spring Cloud Contract de `shoplab-retrieval-service` antes de implementar la fase consumidora en `shoplab-chat-service`.

---

## D-3. Consulta SQL segura, índices parciales aditivos (`V7`) y `hnsw.iterative_scan` en `retrieval-service`

- **Decision**: Reutilizar intactos la tabla `retrieval.chunk`, sus metadatos JSONB (`source_type`, `topic`, `type`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`), el índice GIN `chunk_metadata_gin_idx` (LAB-19) y los índices HNSW parciales `chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx` (LAB-34), sin reindexar los 32.951 productos.
  - Añadir la migración Flyway aditiva `V7__chunk_metadata_filter_indexes.sql` con índices B-tree parciales ligeros para acelerar predicados escalares selectivos:
    - En `KNOWLEDGE`: `(metadata->>'topic')` y `(metadata->>'type')` con `WHERE source_type = 'KNOWLEDGE'`.
    - En `PRODUCT`: `lower(metadata->>'category')`, `lower(metadata->>'category_en')`, `((metadata->>'in_stock')::boolean)` y `((metadata->>'reference_price')::numeric)` protegido con `WHERE source_type = 'PRODUCT' AND metadata ? 'reference_price' AND jsonb_typeof(metadata->'reference_price') = 'number'`.
  - Ejecutar la búsqueda en `JdbcKnowledgeBaseAdapter` (o puerto unificado de búsqueda filtrada) dentro de una transacción de solo lectura con `SET LOCAL hnsw.iterative_scan = relaxed_order`, aplicando siempre las guardas obligatorias `c.source_type = :sourceType AND c.embedding IS NOT NULL AND c.embedding_model = :embeddingModel` (ADR-0017) y cláusulas estáticas parametrizadas mediante `NamedParameterJdbcTemplate`:
    - `topics`: `c.metadata->>'topic' IN (:topics)` (usando `NamedParameterJdbcTemplate` con `List<String>`).
    - `documentType`: `c.metadata->>'type' = :documentType`.
    - `category`: `(lower(c.metadata->>'category') = lower(:category) OR lower(c.metadata->>'category_en') = lower(:category))` (o coincidencia segura normalizada contra ambos campos sin concatenación SQL).
    - `minPrice` / `maxPrice`: `c.metadata ? 'reference_price' AND jsonb_typeof(c.metadata->'reference_price') = 'number' AND (c.metadata->>'reference_price')::numeric >= :minPrice` (y `<= :maxPrice`).
    - `inStock`: `c.metadata ? 'in_stock' AND jsonb_typeof(c.metadata->'in_stock') = 'boolean' AND (c.metadata->>'in_stock')::boolean = :inStock`.
- **Rationale**:
  - `hnsw.iterative_scan = relaxed_order` (pgvector 0.8.7) garantiza que, cuando un filtro selectivo (p. ej. `maxPrice <= 100` o un solo `topic`) descarta candidatos cercanos en el grafo HNSW, el motor siga recorriendo el índice hasta completar `limit` coincidencias válidas en lugar de devolver resultados incompletos.
  - Proteger `(metadata->>'reference_price')::numeric` con `jsonb_typeof(...) = 'number'` y `(metadata->>'in_stock')::boolean` con `jsonb_typeof(...) = 'boolean'` evita errores de casteo en tiempo de ejecución sobre productos de Olist con `reference_price == null`.
- **Alternatives rejected**:
  - *Construir filtros SQL dinámicos mediante concatenación de claves JSONB enviadas por el cliente*: riesgo de inyección SQL y ruptura del principio de lista blanca estricta.
  - *Filtrar en memoria de Java después de traer top-K sin filtro*: si los filtros son selectivos (p. ej. `inStock = true` + `maxPrice = 50`), el top-K global puede quedar vacío o con menos resultados de los existentes.
- **Risks / Consequences**: La creación de índices B-tree parciales en `V7` sobre ~33.150 filas toma milisegundos en PostgreSQL y no bloquea migraciones anteriores; se verifica su plan de ejecución con `EXPLAIN` en las pruebas Testcontainers.

---

## D-4. Validación por lista blanca y catálogo de errores tipados (`SLHD_RETR_00014`)

- **Decision**: Implementar un validador puro de dominio (`MetadataFilterValidator`) en `retrieval-service` que se ejecuta **antes** de invocar `EmbeddingPort` o PostgreSQL:
  - Rechaza con `BusinessException` (`ResponseCodeEnum.INVALID_METADATA_FILTER`, nuevo código `SLHD_RETR_00014` → `422 Unprocessable Content`) cuando:
    - `sourceType` no pertenece a `{KNOWLEDGE, PRODUCT}`.
    - Algún elemento de `topics` no pertenece a `{shipping, returns, warranty, payments, privacy}`.
    - `documentType` no pertenece a `{policy, faq}`.
    - `minPrice < 0`, `maxPrice < 0` o `minPrice > maxPrice`.
    - `category` está en blanco tras recortar, excede `100` caracteres o contiene caracteres fuera de `[a-zA-Z0-9_\- ]`.
    - Se combinan filtros incompatibles entre orígenes (`topics` o `documentType` cuando `sourceType = PRODUCT`; `category`, `minPrice`, `maxPrice` o `inStock` cuando `sourceType = KNOWLEDGE`).
  - Se conserva `SLHD_RETR_00009` (`422`) exclusivamente para `query` vacía/larga y `limit` fuera de `1..50`, manteniendo paridad de contratos existentes.
  - En `GlobalExceptionHandler`, las violaciones de `MethodArgumentTypeMismatchException` o conversión de parámetros en los endpoints de búsqueda también se traducen limpiamente a `422 SLHD_RETR_00014` (sin devolver 400 genéricos o 500 inesperados con stacktrace).
  - En `chat-service`, cualquier excepción o timeout de `IntentClassifierPort` nunca produce `500`: `onErrorResume` degrada hacia `KNOWLEDGE` sin filtros secundarios, registra advertencia correlacionada sin texto del usuario e incrementa la métrica de respaldo.
- **Rationale**: Cumple Constitución III (errores tipados mapeados solo en `GlobalExceptionHandler`), protege `EmbeddingPort` frente a entradas inválidas (ahorrando llamadas a LiteLLM) y garantiza que el chat sea resiliente ante fallos de clasificación.
- **Alternatives rejected**:
  - *Reutilizar `SLHD_RETR_00009` para filtros de metadatos*: dificulta distinguir en métricas y contratos entre errores de consulta/límite y errores de filtros por metadatos.
- **Risks / Consequences**: Requiere añadir `SLHD_RETR_00014` en `ResponseCodeEnum` de `shoplab-retrieval-service` y documentarlo en `retrieval-api.yaml` y en las pruebas de contrato.

---

## D-5. Relajación controlada de filtros, umbral de similitud de producto y citas SSE sin cambios en frontend

- **Decision**:
  - **Relajación controlada dentro del mismo `sourceType`** (nunca cruza `KNOWLEDGE` ↔ `PRODUCT`):
    - `POLICY`: si el filtro secundario (`topics` o `documentType`) devuelve 0 fragmentos útiles tras aplicar el umbral de similitud, se ejecuta **1 reintento** con `sourceType = KNOWLEDGE` sin filtros secundarios (si `relax-policy-filters = true`).
    - `ORDER`: consulta `sourceType = KNOWLEDGE` con `topics = [shipping, returns, payments, warranty]`; si devuelve 0 fragmentos útiles, ejecuta **1 reintento** con `sourceType = KNOWLEDGE` amplio (si `relax-order-filters = true`), manteniendo excluidos los chunks `PRODUCT` y sin inventar datos de pedidos en vivo.
    - `PRODUCT`:
      - Si el cliente especificó restricciones explícitas (`minPrice`, `maxPrice`, `inStock`), por defecto `relax-explicit-product-filters = false` para no entregar productos fuera del presupuesto o agotados cuando pidió disponibilidad; responde sin contexto (mensaje fijo) antes que violar un filtro explícito.
      - Si solo se aplicó una categoría inferida (`category`) y devolvió 0 resultados, se ejecuta **1 reintento** con `sourceType = PRODUCT` amplio (si `relax-inferred-product-category = true`), manteniendo el aislamiento respecto a políticas.
  - **Umbral de similitud separado para productos**: `shoplab.chat.intent-routing.product-similarity-threshold = 0.45` (configurable) frente al `shoplab.chat.rag.similarity-threshold = 0.60` calibrado para `KNOWLEDGE`, debido a que los chunks sintéticos de catálogo Olist (categoría + precio + stock, sin párrafos largos) producen puntuaciones coseno ligeramente más bajas con `bge-m3` que los documentos redactados en español de `data/kb/`.
  - **Compatibilidad SSE y citas (`sources`)**: los chunks `PRODUCT` recuperados se mapean al mismo `ContextFragment` de `chat-service` (`title` = categoría legible / producto, `section` = `"Ref. <idCorto> · R$ <precio> · <disponibilidad>"`, `text` = contenido del chunk), emitiéndose en el evento `sources` y citándose con `[n]` exactamente igual que las políticas (LAB-23), con **0 cambios** en `shoplab-frontend`.
- **Rationale**: Protege el recall de políticas (F2) mediante relajación acotada, evita mostrar productos caros o agotados si el cliente pidió un filtro explícito y aprovecha la UI de citas ya existente en Angular.
- **Alternatives rejected**:
  - *Relajar `PRODUCT` hacia `KNOWLEDGE` cuando no hay productos*: mezclaría políticas de devoluciones ante consultas puras de compra.
  - *Crear un nuevo evento SSE `products` en `POST /api/chat`*: requeriría cambios en `shoplab-frontend` que están explícitamente fuera del alcance de LAB-36.
- **Risks / Consequences**: El umbral inicial `0.45` para `PRODUCT` se validará empíricamente en la Fase D con `"zapatillas para lluvia"` sobre el catálogo real de 32.951 productos y podrá ajustarse por propiedad de entorno sin recompilar.

---

## D-6. Memoria multi-turno (LAB-24) y cambio de intención

- **Decision**: En `StreamChatUseCase` / `ConversationHistory`:
  1. Clasificar primero el mensaje **actual** del cliente de forma aislada.
  2. Si el mensaje actual alcanza el umbral de confianza (`confidence >= threshold`), su `QueryIntent` determina la ruta; además, si la intención cambió respecto al último turno no-`SmallTalk` de la conversación (o no es un seguimiento corto dependiente), **no** se antepone la pregunta anterior a `searchText` (evitando contaminar una búsqueda de `"mochila para portátil"` con `"política de devoluciones"` del turno anterior).
  3. Solo cuando el mensaje actual es un seguimiento corto con baja confianza autónoma o marcado como dependiente (p. ej. `"¿y más baratas?"`, `"¿y en stock?"`, `"¿y si es internacional?"`), se apoya en el último turno no-`SmallTalk` para heredar la intención y construir la consulta de recuperación combinada, guardando igualmente la intención resuelta como metadato ligero o deducible del turno.
- **Rationale**: Resuelve la tensión natural entre memoria conversacional (LAB-24) y enrutado por intención (LAB-36) sin alterar la tabla `chat.conversation_turn` ni requerir migraciones en `shoplab-chat-service` (de forma análoga a como `ConversationHistory.searchText` ya resuelve `SmallTalk` en ADR-0025).
- **Alternatives rejected**:
  - *Concatenar siempre el turno anterior antes de clasificar*: atraparía al usuario en la intención del primer turno al cambiar de tema.
  - *Añadir columna `intent` obligatoria en `chat.conversation_turn` en LAB-36*: innecesario si la reclasificación determinista del último turno no-`SmallTalk` es instantánea (sub-milisegundo) y evita migraciones acopladas antes de `LAB-121`.
- **Risks / Consequences**: Cuando `LAB-121` introduzca clasificación por red (`ml-service`), podrá evaluar si persiste o cachea la intención por turno si desea evitar reclasificar el turno previo en seguimientos cortos.

---

## D-7. Observabilidad (Micrometer + Langfuse OTLP) y estrategia de pruebas deterministas

- **Decision**:
  - **Métricas Micrometer de cardinalidad acotada**:
    - `shoplab-chat-service`:
      - `shoplab.chat.intent.classifications` (`intent = policy|product|order`, `outcome = matched|fallback_low_confidence|fallback_error|disabled`, `classifier = rule_based_v1|...`)
      - `shoplab.chat.intent.filter.relaxations` (`intent = policy|product|order`, `outcome = applied|exhausted`)
      - `shoplab.chat.intent.classification.duration` (`Timer`)
    - `shoplab-retrieval-service`:
      - `retrieval.search.filtered` (`source_type = knowledge|product`, `has_secondary_filters = true|false`)
      - `retrieval.search.filter.validation.errors` (`reason = invalid_source|invalid_topic|invalid_doc_type|invalid_price_range|invalid_category|incompatible_filter`)
  - **Trazas OTLP Langfuse (extensión aditiva a LAB-64)**:
    - En `chat-turn`: `langfuse.trace.metadata.intent`, `langfuse.trace.metadata.intent_confidence`, `langfuse.trace.metadata.intent_classifier`, `langfuse.trace.metadata.intent_fallback`.
    - En `retrieval`: `langfuse.observation.metadata.filter_source_type`, `langfuse.observation.metadata.filter_applied`, `langfuse.observation.metadata.filter_relaxed`.
  - **Seguridad en logs y métricas**: `SecureLogger` con `X-Request-Id`, longitudes o códigos enumerados; prohibido registrar texto del mensaje del cliente, números de pedido o secretos (Constitución VI).
  - **Pruebas deterministas en CI (sin Ollama real)**:
    - `shoplab-retrieval-service`: unitarias de `MetadataFilterValidator` y casos de uso; integración Testcontainers (`pgvector/pgvector:0.8.7-pg16`) validando `V7`, filtros `KNOWLEDGE` (`topics`, `documentType`), filtros `PRODUCT` (`category`, `minPrice`/`maxPrice` con nulos, `inStock`), `EXPLAIN` de índices y `hnsw.iterative_scan`; pruebas WebFlux de `GlobalExceptionHandler` (`422 SLHD_RETR_00014`); contratos Spring Cloud Contract productor.
    - `shoplab-chat-service`: unitarias de `RuleBasedIntentClassifier` (matriz curada `es`/`pt`, mixtos, desambiguación, `SmallTalk` excluido), `IntentFilterMapper`, `StreamChatUseCase` (rutas `POLICY`, `PRODUCT`, `ORDER`, relajación, fallback ante excepción/timeout, multi-turno con cambio de intención, interruptor `enabled=false`); consumidor Spring Cloud Contract contra stubs de `shoplab-retrieval-service`; WireMock (`422`, `503`, timeouts, cabeceras `X-Request-Id`/`traceparent`); pruebas de métricas Micrometer y atributos `TurnTrace`.
    - Gates en ambos servicios Java: `./mvnw verify` verde, ArchUnit, BlockHound, Checkstyle, PMD y cobertura JaCoCo ≥ 80 %.
    - Validación E2E en local con Docker Compose + `bge-m3` + `llama3.2:3b` + `shoplab-eval` demostrando cero degradación respecto al baseline F2.
- **Rationale**: Satisface íntegramente los principios IV, V y VI de la Constitución y prepara los atributos de traza exactos que `LAB-121` reutilizará para comparar el clasificador por reglas contra `ml-service`.
- **Alternatives rejected**:
  - *Incluir `category` o el texto de la consulta como etiqueta en métricas Prometheus*: crearía cardinalidad no acotada y riesgo de fuga de datos de usuario.
- **Risks / Consequences**: Requiere actualizar los dashboards o consultas de verificación si se desea visualizar la distribución de intenciones en Grafana, aunque sin romper los paneles existentes de LAB-102.
