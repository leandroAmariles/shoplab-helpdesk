# Data Model: LAB-36 Filtros por metadatos según la intención

Modelo de datos y contratos de dominio entre `shoplab-retrieval-service` (esquema `retrieval` en PostgreSQL 16 + `pgvector:0.8.7`) y `shoplab-chat-service` (`com.shoplab.chat`). Todos los identificadores siguen la convención en inglés (Constitución III).

---

## 1. Migración Flyway `V7__chunk_metadata_filter_indexes.sql` (`shoplab-retrieval-service`)

Migración aditiva sin bloqueo ni reindexación de los 32.951 productos de LAB-34. Conserva todos los índices V1–V6 (`chunk_embedding_hnsw_idx`, `chunk_metadata_gin_idx`, `chunk_knowledge_embedding_hnsw_idx`, `chunk_product_embedding_hnsw_idx`).

```sql
-- LAB-36: Partial B-tree expression indexes on chunk.metadata for intent-based filtering

CREATE INDEX IF NOT EXISTS chunk_knowledge_topic_idx
    ON chunk ((metadata->>'topic'))
    WHERE source_type = 'KNOWLEDGE';

CREATE INDEX IF NOT EXISTS chunk_knowledge_type_idx
    ON chunk ((metadata->>'type'))
    WHERE source_type = 'KNOWLEDGE';

CREATE INDEX IF NOT EXISTS chunk_product_category_lower_idx
    ON chunk (lower(metadata->>'category'))
    WHERE source_type = 'PRODUCT' AND metadata ? 'category';

CREATE INDEX IF NOT EXISTS chunk_product_category_en_lower_idx
    ON chunk (lower(metadata->>'category_en'))
    WHERE source_type = 'PRODUCT' AND metadata ? 'category_en';

CREATE INDEX IF NOT EXISTS chunk_product_in_stock_idx
    ON chunk (((metadata->>'in_stock')::boolean))
    WHERE source_type = 'PRODUCT'
      AND metadata ? 'in_stock'
      AND jsonb_typeof(metadata->'in_stock') = 'boolean';

CREATE INDEX IF NOT EXISTS chunk_product_reference_price_idx
    ON chunk (((metadata->>'reference_price')::numeric))
    WHERE source_type = 'PRODUCT'
      AND metadata ? 'reference_price'
      AND jsonb_typeof(metadata->'reference_price') = 'number';
```

---

## 2. Consulta SQL parametrizada en el `VectorStore` (`shoplab-retrieval-service`)

Todas las cláusulas se ensamblan de forma estática y parametrizada mediante `NamedParameterJdbcTemplate` (cero concatenación de valores de usuario) dentro de una transacción de solo lectura con `hnsw.iterative_scan = relaxed_order`:

```sql
SET LOCAL hnsw.iterative_scan = relaxed_order;

SELECT c.id,
       c.document_id,
       d.source,
       CASE
           WHEN c.source_type = 'PRODUCT' THEN
               COALESCE(
                   NULLIF(btrim(c.metadata->>'category_en'), ''),
                   NULLIF(btrim(c.metadata->>'category'), ''),
                   d.title
               )
           ELSE d.title
       END AS title,
       c.metadata->>'section' AS section,
       c.chunk_index,
       c.content,
       c.metadata,
       c.external_id,
       1 - (c.embedding <=> CAST(:queryVector AS public.vector)) AS score
FROM chunk c
JOIN document d ON d.id = c.document_id
WHERE c.source_type = :sourceType
  AND c.embedding IS NOT NULL
  AND c.embedding_model = :embeddingModel
  -- Predicados opcionales para source_type = 'KNOWLEDGE' (solo si se especifican):
  --   AND c.metadata->>'topic' IN (:topics)
  --   AND c.metadata->>'type' = :documentType
  -- Predicados opcionales para source_type = 'PRODUCT' (solo si se especifican):
  --   AND (lower(c.metadata->>'category') = lower(:category)
  --        OR lower(c.metadata->>'category_en') = lower(:category))
  --   AND c.metadata ? 'reference_price'
  --   AND jsonb_typeof(c.metadata->'reference_price') = 'number'
  --   AND (c.metadata->>'reference_price')::numeric >= :minPrice
  --   AND (c.metadata->>'reference_price')::numeric <= :maxPrice
  --   AND c.metadata ? 'in_stock'
  --   AND jsonb_typeof(c.metadata->'in_stock') = 'boolean'
  --   AND (c.metadata->>'in_stock')::boolean = :inStock
ORDER BY c.embedding <=> CAST(:queryVector AS public.vector)
LIMIT :limit;
```

> **Nota sobre `category`**: cuando `category` se normaliza en dominio (recortado y en minúsculas/guiones bajos según convención de Olist), la condición compara de forma segura contra `category` y `category_en`, soportando tanto el nombre portugués (`fashion_calcados`) como el inglés (`fashion_shoes`). Si el filtrado de categoría necesita coincidencia normalizada con espacios o guiones bajos, ambos lados reemplazan `_` por espacio o se normalizan de forma determinista con parámetros enlazados.

---

## 3. Modelos y Enums de Dominio en `shoplab-retrieval-service` (`com.shoplab.retrieval.domain.model`)

Registros inmutables sin dependencias de Spring, Jackson ni JDBC (Constitución II):

| Tipo | Campos / Valores | Propósito |
|---|---|---|
| `ChunkSourceType` *(enum, LAB-34)* | `KNOWLEDGE("knowledge")`, `PRODUCT("product")` | Discriminador de origen en `chunk.source_type` y `chunk.metadata` |
| `KnowledgeTopic` *(enum, nuevo)* | `SHIPPING("shipping")`, `RETURNS("returns")`, `WARRANTY("warranty")`, `PAYMENTS("payments")`, `PRIVACY("privacy")` | Lista blanca de temas válidos del corpus `data/kb/` |
| `KnowledgeDocumentType` *(enum, nuevo)* | `POLICY("policy")`, `FAQ("faq")` | Lista blanca de tipos de documento de conocimiento |
| `MetadataFilterCriteria` *(record, nuevo)* | `sourceType: ChunkSourceType`, `topics: List<String>`, `documentType: String`, `category: String`, `minPrice: BigDecimal`, `maxPrice: BigDecimal`, `inStock: Boolean` | Criterios validados de filtro para búsqueda vectorial |
| `FilteredSearchQuery` *(record, nuevo)* | `query: String`, `limit: int`, `filters: MetadataFilterCriteria` | Entrada normalizada hacia el puerto de búsqueda en el `VectorStore` |
| `FilteredChunkResult` *(record, nuevo)* | `id: UUID`, `source: String`, `title: String`, `section: String`, `chunkIndex: int`, `content: String`, `score: double`, `sourceType: ChunkSourceType`, `productId: String`, `category: String`, `categoryEn: String`, `referencePrice: BigDecimal`, `stock: Integer`, `inStock: Boolean` | Resultado unificado devuelto por el `VectorStore` y mapeado a DTO HTTP según endpoint |

### Reglas de validación (`MetadataFilterValidator`)

1. `sourceType`: por defecto `KNOWLEDGE` cuando se omite en `GET /api/knowledge/search`; obligatorio `PRODUCT` en `GET /api/knowledge/products/search`. Cualquier otro valor → `422 SLHD_RETR_00014`.
2. Si `sourceType == KNOWLEDGE`:
   - `topics` (opcional): cada elemento no vacío debe pertenecer a `KnowledgeTopic`.
   - `documentType` (opcional): debe pertenecer a `KnowledgeDocumentType`.
   - `category`, `minPrice`, `maxPrice`, `inStock` **MUST** ser nulos/ausentes; si vienen presentes → `422 SLHD_RETR_00014`.
3. Si `sourceType == PRODUCT`:
   - `category` (opcional): tras recortar no puede quedar vacío si se envió, longitud `<= 100`, solo caracteres `[a-zA-Z0-9_\- ]`.
   - `minPrice` / `maxPrice` (opcionales): `>= 0`; si ambos existen, `minPrice <= maxPrice`.
   - `inStock` (opcional): booleano.
   - `topics`, `documentType` **MUST** ser nulos/vacíos; si vienen presentes → `422 SLHD_RETR_00014`.

---

## 4. Modelos y Enums de Dominio en `shoplab-chat-service` (`com.shoplab.chat.domain.model`)

| Tipo | Campos / Valores | Propósito |
|---|---|---|
| `QueryIntent` *(enum, nuevo)* | `POLICY`, `PRODUCT`, `ORDER` | Taxonomía cerrada de intención de recuperación |
| `IntentFallbackReason` *(enum, nuevo)* | `NONE`, `LOW_CONFIDENCE`, `ERROR`, `TIMEOUT`, `DISABLED` | Motivo de respaldo cuando no se aplica la clasificación primaria |
| `IntentFilterHints` *(record, nuevo)* | `topics: List<String>`, `documentType: String`, `category: String`, `minPrice: BigDecimal`, `maxPrice: BigDecimal`, `inStock: Boolean` | Pistas estructuradas opcionales extraídas del mensaje del cliente |
| `IntentClassificationRequest` *(record, nuevo)* | `message: String`, `previousIntent: QueryIntent`, `isShortFollowUp: boolean` | Entrada hacia `IntentClassifierPort` (sin exponer secretos ni datos de infraestructura) |
| `IntentClassification` *(record, nuevo)* | `intent: QueryIntent`, `confidence: double`, `classifierId: String`, `fallbackReason: IntentFallbackReason`, `hints: IntentFilterHints` | Salida inmutable del clasificador hacia el enrutador de filtros |
| `RetrievalFilterCriteria` *(record, nuevo)* | `sourceType: String`, `topics: List<String>`, `documentType: String`, `category: String`, `minPrice: BigDecimal`, `maxPrice: BigDecimal`, `inStock: Boolean` | Contrato de filtro enviado por `KnowledgeContextPort` hacia `retrieval-service` |

---

## 5. Matriz de decisión: Intención → Filtros y Relajación

| Situación / Intención | `sourceType` inicial | Filtros secundarios iniciales | Umbral de similitud | Relajación ante `0` fragmentos útiles (máx. 1 paso) | Aislamiento garantizado |
|---|---|---|---|---|---|
| **`SmallTalk`** (LAB-114) | *No consulta* | — | — | — | No llama a `IntentClassifierPort` ni a `retrieval-service` |
| **`POLICY`** (confianza ≥ umbral) | `KNOWLEDGE` | `topics` y/o `documentType` si fueron detectados con certeza | `shoplab.chat.rag.similarity-threshold` (`0.60`) | Si había filtro secundario y `relax-policy-filters=true`: reintenta con `KNOWLEDGE` sin filtros secundarios | Nunca lee `PRODUCT` |
| **`PRODUCT`** (confianza ≥ umbral) | `PRODUCT` | `category`, `minPrice`, `maxPrice`, `inStock` extraídos del mensaje | `shoplab.chat.intent-routing.product-similarity-threshold` (`0.45`) | Si solo había `category` inferida y `relax-inferred-product-category=true`: reintenta `PRODUCT` amplio. Si había filtros explícitos (`minPrice`/`maxPrice`/`inStock`), por defecto **no** los relaja (`relax-explicit-product-filters=false`) | Nunca lee `KNOWLEDGE` |
| **`ORDER`** (confianza ≥ umbral) | `KNOWLEDGE` | `topics = [shipping, returns, payments, warranty]` | `shoplab.chat.rag.similarity-threshold` (`0.60`) | Si `relax-order-filters=true`: reintenta con `KNOWLEDGE` amplio | Nunca lee `PRODUCT`; nunca inventa estado en vivo del pedido |
| **Baja confianza / error / timeout** (`fallback`) | `KNOWLEDGE` | Ninguno | `shoplab.chat.rag.similarity-threshold` (`0.60`) | Ninguna | Equivalente al flujo seguro pre-LAB-36 |
| **Desactivado** (`enabled = false`) | `KNOWLEDGE` | Ninguno | `shoplab.chat.rag.similarity-threshold` (`0.60`) | Ninguna | Comportamiento 100 % idéntico al anterior a LAB-36 |
