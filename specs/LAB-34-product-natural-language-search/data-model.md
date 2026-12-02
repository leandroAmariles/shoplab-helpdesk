# Data Model: LAB-34 Búsqueda de productos en lenguaje natural

Modelo de datos del microservicio `shoplab-retrieval-service` (esquema `retrieval` en PostgreSQL 16 + `pgvector:0.8.7`). Los nombres de tablas, columnas, modelos y enums siguen la convención en inglés (Constitución, Principio III).

---

## 1. Migración Flyway `V6__catalog_product_chunks.sql`

```sql
-- LAB-34: Catalog product chunks, partial HNSW indexes, and catalog sync tracking

ALTER TABLE document
    ADD COLUMN source_type text NOT NULL DEFAULT 'KNOWLEDGE'
        CHECK (source_type IN ('KNOWLEDGE', 'CATALOG'));

INSERT INTO document (source, title, metadata, index_status, source_type)
VALUES (
    'catalog:olist',
    'Olist Product Catalog',
    '{"source_type": "catalog"}'::jsonb,
    'PENDING',
    'CATALOG'
)
ON CONFLICT (source) DO NOTHING;

CREATE SEQUENCE IF NOT EXISTS catalog_chunk_index_seq START WITH 1 INCREMENT BY 1;

ALTER TABLE chunk
    ADD COLUMN source_type  text NOT NULL DEFAULT 'KNOWLEDGE'
        CHECK (source_type IN ('KNOWLEDGE', 'PRODUCT')),
    ADD COLUMN external_id  text,
    ADD COLUMN content_hash text,
    ADD COLUMN sync_run_id  uuid;

ALTER TABLE chunk
    ADD CONSTRAINT chunk_product_external_id_chk CHECK (
        (source_type = 'PRODUCT' AND external_id IS NOT NULL AND btrim(external_id) <> '')
        OR (source_type = 'KNOWLEDGE')
    );

UPDATE chunk
SET metadata = jsonb_set(metadata, '{source_type}', '"knowledge"', true)
WHERE source_type = 'KNOWLEDGE'
  AND NOT (metadata ? 'source_type');

CREATE UNIQUE INDEX chunk_product_external_id_uidx
    ON chunk (external_id)
    WHERE source_type = 'PRODUCT';

CREATE INDEX chunk_product_sync_run_idx
    ON chunk (sync_run_id)
    WHERE source_type = 'PRODUCT';

CREATE INDEX chunk_knowledge_embedding_hnsw_idx
    ON chunk USING hnsw (embedding public.vector_cosine_ops)
    WHERE source_type = 'KNOWLEDGE' AND embedding IS NOT NULL;

CREATE INDEX chunk_product_embedding_hnsw_idx
    ON chunk USING hnsw (embedding public.vector_cosine_ops)
    WHERE source_type = 'PRODUCT' AND embedding IS NOT NULL;

CREATE TABLE catalog_sync_run (
    run_id          uuid        PRIMARY KEY,
    status          text        NOT NULL CHECK (status IN ('RUNNING', 'COMPLETED', 'FAILED')),
    embedding_model text        NOT NULL,
    force_reindex   boolean     NOT NULL DEFAULT false,
    max_products    integer     CHECK (max_products IS NULL OR max_products > 0),
    products_read   integer     NOT NULL DEFAULT 0 CHECK (products_read >= 0),
    indexed_count   integer     NOT NULL DEFAULT 0 CHECK (indexed_count >= 0),
    unchanged_count integer     NOT NULL DEFAULT 0 CHECK (unchanged_count >= 0),
    deleted_count   integer     NOT NULL DEFAULT 0 CHECK (deleted_count >= 0),
    failed_count    integer     NOT NULL DEFAULT 0 CHECK (failed_count >= 0),
    error_code      text,
    error_detail    text,
    started_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    CONSTRAINT catalog_sync_run_terminal_chk CHECK (
        (status = 'RUNNING' AND finished_at IS NULL)
        OR (status IN ('COMPLETED', 'FAILED') AND finished_at IS NOT NULL)
    )
);
```

### Notas de diseño de esquema

- Los índices originales de LAB-19 (`chunk_embedding_hnsw_idx` y `chunk_metadata_gin_idx`) se conservan intactos para mantener compatibilidad con pruebas existentes y habilitar filtros por metadatos JSONB en LAB-36.
- Los índices parciales `chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx` aíslan los espacios vectoriales de conocimiento (~200 chunks) y catálogo (32.951 chunks), evitando pérdida de recall en F2.
- `indexing_lock` (V5) se reutiliza añadiendo la fila lógica `name = 'catalog'`, independiente de `name = 'embeddings'`.

---

## 2. Esquema JSONB de `chunk.metadata`

### Chunks de catálogo (`source_type = 'PRODUCT'`)

```json
{
  "source_type": "product",
  "product_id": "1e9e8ef04dbcff4541ed26657ea517e5",
  "category": "fashion_calcados",
  "category_en": "fashion_shoes",
  "reference_price": 129.90,
  "stock": 42,
  "in_stock": true
}
```

| Campo | Tipo JSON | Obligatorio | Regla / Notas |
|---|---|---|---|
| `source_type` | `string` | Sí | Valor constante `"product"` (listo para filtros LAB-36) |
| `product_id` | `string` | Sí | Identificador opaco de 32 caracteres de `catalog-service` |
| `category` | `string` | No | `categoryName` en portugués; omitido o `null` si el producto no tiene categoría |
| `category_en` | `string` | No | `categoryNameEn` en inglés; omitido o `null` en categorías sin traducción |
| `reference_price` | `number` | No | Precio mediano de referencia; omitido si es `null` en `catalog-service` |
| `stock` | `integer` | Sí | Stock sintético (`>= 0`, fórmula `olist-stock-v1`) |
| `in_stock` | `boolean` | Sí | `true` cuando `stock > 0`; `false` cuando `stock == 0` |

### Chunks de base de conocimiento (`source_type = 'KNOWLEDGE'`)

Conservan sus atributos originales (`topic`, `type`, `language`, `scope`, `section`, etc.) y reciben `"source_type": "knowledge"` (backfill en `V6` y escritura explícita en ingesta).

---

## 3. Modelos y Enums de Dominio (`com.shoplab.retrieval.domain.model`)

Registros inmutables sin dependencias de Spring, JDBC ni Reactor (Constitución II):

| Modelo / Enum | Campos / Valores | Uso |
|---|---|---|
| `CatalogProductSnapshot` | `productId: String`, `categoryName: String`, `categoryNameEn: String`, `referencePrice: BigDecimal`, `stock: int`, `weightG: Integer`, `dimensions: ProductDimensions` | Snapshot leído de `GET /api/catalog/products` |
| `ProductDimensions` | `lengthCm: Integer`, `heightCm: Integer`, `widthCm: Integer` | Dimensiones físicas opcionales del producto |
| `ProductChunkData` | `productId: String`, `content: String`, `contentHash: String`, `metadataJson: String`, `embedding: float[]` | Unidad preparada para persistencia en `retrieval.chunk` |
| `CatalogSyncCommand` | `force: boolean`, `maxProducts: Integer` | Parámetros de entrada para sincronización |
| `CatalogSyncSummary` | `runId: UUID`, `status: CatalogSyncState`, `embeddingModel: String`, `productsRead: int`, `indexedCount: int`, `unchangedCount: int`, `deletedCount: int`, `failedCount: int`, `durationMs: long`, `errorCode: String` | Resumen de ejecución de sincronización |
| `CatalogSyncStatus` | `runId: UUID`, `status: CatalogSyncState`, `embeddingModel: String`, `forceReindex: boolean`, `maxProducts: Integer`, `productsRead: int`, `indexedCount: int`, `unchangedCount: int`, `deletedCount: int`, `failedCount: int`, `errorCode: String`, `errorDetail: String`, `startedAt: Instant`, `finishedAt: Instant` | Estado observable vía `GET /api/knowledge/catalog/sync/status` |
| `ProductSearchResult` | `productId: String`, `content: String`, `score: double`, `category: String`, `categoryEn: String`, `referencePrice: BigDecimal`, `stock: int`, `inStock: boolean` | Resultado de búsqueda semántica de productos |
| `ChunkSourceType` (enum) | `KNOWLEDGE("knowledge")`, `PRODUCT("product")` | Discriminador de origen en `chunk` y `metadata` |
| `CatalogSyncState` (enum) | `IDLE`, `RUNNING`, `COMPLETED`, `FAILED` | Ciclo de vida de la sincronización |

---

## 4. Patrones SQL principales

### Búsqueda semántica de productos (con índice parcial + `iterative_scan`)

```sql
SET LOCAL hnsw.iterative_scan = relaxed_order;

SELECT external_id AS product_id,
       content,
       1 - (embedding <=> CAST(:queryVector AS public.vector)) AS score,
       metadata
FROM chunk
WHERE source_type = 'PRODUCT'
  AND embedding IS NOT NULL
  AND embedding_model = :embeddingModel
ORDER BY embedding <=> CAST(:queryVector AS public.vector)
LIMIT :limit;
```

### Búsqueda de conocimiento aislada (`GET /api/knowledge/search`)

```sql
SET LOCAL hnsw.iterative_scan = relaxed_order;

SELECT c.id, c.document_id, d.source, d.title, c.chunk_index, c.content,
       c.metadata, 1 - (c.embedding <=> CAST(:queryVector AS public.vector)) AS score
FROM chunk c
JOIN document d ON d.id = c.document_id
WHERE c.source_type = 'KNOWLEDGE'
  AND d.source_type = 'KNOWLEDGE'
  AND c.embedding IS NOT NULL
  AND c.embedding_model = :embeddingModel
ORDER BY c.embedding <=> CAST(:queryVector AS public.vector)
LIMIT :limit;
```

### Listado administrativo de documentos (`GET /api/documents`)

```sql
SELECT id, source, title, metadata, index_status, index_error, indexed_at, created_at, updated_at
FROM document
WHERE source_type = 'KNOWLEDGE'
ORDER BY updated_at DESC;
```

### Idempotencia, upsert y depuración segura de obsoletos

```sql
-- 1. Marcar sin cambios (si content_hash y embedding_model coinciden y force = false)
UPDATE chunk
SET sync_run_id = :runId
WHERE source_type = 'PRODUCT'
  AND external_id = ANY(:productIds)
  AND content_hash = :contentHash
  AND embedding IS NOT NULL
  AND embedding_model = :embeddingModel;

-- 2. Upsert por external_id para productos nuevos o modificados
INSERT INTO chunk (
    document_id, chunk_index, content, embedding, embedding_model,
    metadata, source_type, external_id, content_hash, sync_run_id
)
VALUES (
    :catalogDocumentId, nextval('catalog_chunk_index_seq'), :content,
    CAST(:embedding AS public.vector), :embeddingModel,
    CAST(:metadataJson AS jsonb), 'PRODUCT', :productId, :contentHash, :runId
)
ON CONFLICT (external_id) WHERE source_type = 'PRODUCT'
DO UPDATE SET
    content         = EXCLUDED.content,
    embedding       = EXCLUDED.embedding,
    embedding_model = EXCLUDED.embedding_model,
    metadata        = EXCLUDED.metadata,
    content_hash    = EXCLUDED.content_hash,
    sync_run_id     = EXCLUDED.sync_run_id;

-- 3. Depuración condicionada (SOLO si last=true AND maxProducts IS NULL AND failedCount = 0)
DELETE FROM chunk
WHERE source_type = 'PRODUCT'
  AND (sync_run_id IS NULL OR sync_run_id <> :runId);
```

---

## 5. Máquina de estados de `catalog_sync_run`

```text
  (sin ejecuciones previas) ── consulta status ──> IDLE
            │
    POST /catalog/sync (lock 'catalog' libre)
            ▼
         RUNNING ── recorrido completo + failed = 0 ──> COMPLETED
            │
            ├── fallo HTTP catalog / modelo / BD / caída del pod ──> FAILED
            └── segunda petición simultánea (lock vigente) ──> 409 SLHD_RETR_00012 (no crea corrida)
```
