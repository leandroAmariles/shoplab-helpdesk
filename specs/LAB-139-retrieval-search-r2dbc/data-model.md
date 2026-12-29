# Data Model: LAB-139

Esta historia **no añade, elimina ni modifica tablas, columnas, índices, triggers ni migraciones Flyway** (`V1`–`V8` de
`shoplab-retrieval-service/src/main/resources/db/migration/retrieval/` permanecen intactas). Todos los adaptadores
R2DBC de búsqueda operan en modo **solo lectura** sobre el esquema `retrieval` con `search_path = retrieval,public`.

## Tablas e índices consultados en LAB-139

### 1. `retrieval.chunk` (`V2`, `V3`, `V6`, `V7`)

| Columna / Expresión | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en búsqueda (LAB-139) |
| --- | --- | --- | --- |
| `id` | `uuid` PK | `java.util.UUID` | Identificador de fragmento y desempate estable en `ORDER BY` |
| `document_id` | `uuid` FK -> `document(id)` | `java.util.UUID` | Join con `retrieval.document` en búsquedas de conocimiento |
| `chunk_index` | `integer` | `Integer` | Posición del fragmento en el documento |
| `content` | `text` | `String` | Texto devuelto en `SearchResult` y `ProductSearchResult` |
| `embedding` | `public.vector(1024)` NULL | Entrada: `io.r2dbc.postgresql.codec.Vector.of(float[])`; salida: `double` (`1 - (embedding <=> $n)`) | Similitud de coseno y ordenación HNSW; filtrado siempre por `embedding IS NOT NULL` (ADR-0017) |
| `embedding_model` | `text` NULL | `String` | Aislamiento estricto por modelo activo (`embedding_model = $n`, ADR-0017) |
| `source_type` | `text` (`KNOWLEDGE`\|`PRODUCT`) | `String` (literal desde enum `ChunkSourceType` en `WHERE`) | Selección del espacio vectorial y emparejamiento seguro del índice parcial HNSW correspondiente |
| `external_id` | `text` NULL | `String` | `product_id` en productos y referencia en formato de sección |
| `metadata ->> 'section'` | `text` NULL | `String` (`COALESCE(..., '')`) | Sección de conocimiento |
| `metadata ->> 'topic'` | `text` NULL | Filtro: `= ANY($n)` (`String[]`) | Filtro de temas permitidos (LAB-36) |
| `metadata ->> 'type'` | `text` NULL | `String` | Filtro de tipo de documento (`policy` \| `faq`, LAB-36) |
| `metadata ->> 'category'` / `'category_en'` | `text` NULL | `String` | Filtro insensible a mayúsculas/`_` y proyección de producto (LAB-36) |
| `metadata ->> 'reference_price'` | `numeric` NULL (si `jsonb_typeof = 'number'`) | `java.math.BigDecimal` | Filtros `minPrice`/`maxPrice` y proyección sin fallos ante nulos o tipos no numéricos |
| `metadata ->> 'stock'` | `integer` (`COALESCE(..., 0)`) | `Integer` | Stock proyectado |
| `metadata ->> 'in_stock'` | `boolean` (`COALESCE(..., false)`) | `Boolean` | Filtro `inStock` (protegido con `jsonb_typeof = 'boolean'`) y proyección |

**Índices parciales preservados y verificados con `EXPLAIN`**:
- `chunk_knowledge_embedding_hnsw_idx`: HNSW coseno parcial `WHERE source_type = 'KNOWLEDGE' AND embedding IS NOT NULL`.
- `chunk_product_embedding_hnsw_idx`: HNSW coseno parcial `WHERE source_type = 'PRODUCT' AND embedding IS NOT NULL`.
- Índices B-tree parciales de metadatos de `V7` (`chunk_knowledge_topic_idx`, `chunk_knowledge_type_idx`,
  `chunk_product_category_lower_idx`, `chunk_product_category_en_lower_idx`, `chunk_product_in_stock_idx`,
  `chunk_product_reference_price_idx`).

### 2. `retrieval.document` (`V2`, `V4`, `V6`)

| Columna | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en búsqueda (LAB-139) |
| --- | --- | --- | --- |
| `id` | `uuid` PK | `java.util.UUID` | Join `d.id = c.document_id` |
| `source` | `text` | `String` | Nombre de documento devuelto en `SearchResult` (usado por citas y métricas LAB-28) |
| `title` | `text` | `String` | Título del documento |
| `source_type` | `text` (`KNOWLEDGE`\|`CATALOG`) | `String` | Restricción `d.source_type = 'KNOWLEDGE'` en búsqueda de conocimiento |

### 3. `retrieval.chunk_lexical` (`V8`)

| Columna / Índice | Tipo PostgreSQL | Uso en búsqueda híbrida (LAB-139) |
| --- | --- | --- |
| `chunk_id` | `uuid` PK FK -> `chunk(id)` | Join con `retrieval.chunk` en la CTE `ranked` |
| `content_tsv` | `tsvector` NOT NULL | Consulta `l.content_tsv @@ q.tsq` y ranking `ts_rank_cd(l.content_tsv, q.tsq, 1)` usando `retrieval.shoplab_fts` y `retrieval.lexical_normalize` |
| `chunk_lexical_tsv_gin_idx` | GIN sobre `content_tsv` | Índice léxico verificado con `EXPLAIN` |

## Parámetros de sesión (`SET LOCAL`) por transacción de búsqueda

| Parámetro PostgreSQL | Valor | Alcance | Consultas |
| --- | --- | --- | --- |
| `hnsw.iterative_scan` | `relaxed_order` | Solo transacción (`SET LOCAL`) | Vectorial conocimiento y producto |
| `hnsw.ef_search` | `shoplab.retrieval.search.hnsw-ef-search` (entero `1..1000`, defecto `40`) | Solo transacción (`SET LOCAL`) | Vectorial conocimiento y producto |
| `statement_timeout` | `shoplab.retrieval.hybrid.branch-timeout` en ms (defecto `5000`) | Solo transacción (`SET LOCAL`) | Vectorial y léxica (conocimiento y producto) |

## Modelos de dominio y DTOs de embeddings

- **Dominio sin cambios**: `SearchResult`, `ProductSearchResult`, `MetadataFilterCriteria`, `HybridSearchOutcome`,
  `FusedHit`, `RankFusionSettings`.
- **DTOs nuevos de salida (`infrastructure/out/embedding/dto/`, explícitos sin `Map<String, Object>`)**:
  - `OpenAiEmbeddingRequest(String model, List<String> input, String user)`
  - `OpenAiEmbeddingResponse(List<OpenAiEmbeddingData> data)`
  - `OpenAiEmbeddingData(Integer index, float[] embedding)`
  - `OpenAiErrorEnvelope(OpenAiErrorDetail error)` / `OpenAiErrorDetail(String type, String code, String message)`
