# Data Model: LAB-138

Esta historia **no añade, elimina ni modifica tablas, columnas, índices, triggers ni migraciones Flyway** (`V1`–`V8` de
`shoplab-retrieval-service/src/main/resources/db/migration/retrieval/` permanecen intactas). Todos los adaptadores
R2DBC operan sobre el esquema `retrieval` existente con `search_path = retrieval,public`.

## Tablas existentes operadas por R2DBC en LAB-138

### 1. `retrieval.document` (`V2`, `V4`, `V6`)

| Columna | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en LAB-138 |
| --- | --- | --- | --- |
| `id` | `uuid` PK | `java.util.UUID` | Devuelto en `RETURNING id, (xmax = 0) AS inserted` y usado como clave en `FOR UPDATE` |
| `source` | `text` UNIQUE NOT NULL | `String` | Clave natural del documento (`catalog:olist` para el catálogo) |
| `title` | `text` NOT NULL | `String` | Título visible en administración (LAB-25) |
| `metadata` | `jsonb` NOT NULL | `String` (`jsonb_build_object(...)`) | Formato del documento (`{"format": "pdf"\|"markdown"}`) |
| `source_type` | `text` NOT NULL (`KNOWLEDGE`\|`CATALOG`) | `String` | Aísla documentos de conocimiento de `catalog:olist` |
| `index_status` | `text` NOT NULL (`PENDING`\|`INDEXED`\|`ERROR`) | `IndexStatus` | Restablecido a `PENDING` en reingesta; pasa a `INDEXED` o `ERROR` en `R2dbcEmbeddingStoreAdapter` |
| `index_error` | `text` NULL | `String` | Causa de error cuando `index_status = 'ERROR'` |
| `indexed_at` | `timestamptz` NULL | `OffsetDateTime` -> `Instant` | Fecha del último indexado completo (`now()` en PostgreSQL) |
| `created_at` | `timestamptz` NOT NULL | `OffsetDateTime` -> `Instant` | Auditoría de creación |
| `updated_at` | `timestamptz` NOT NULL | `OffsetDateTime` -> `Instant` | **Versión optimista (ADR-0017)**: comprobada bajo `FOR UPDATE` en `saveEmbeddings` y en `WHERE` de `markFailed` |

### 2. `retrieval.chunk` (`V2`, `V3`, `V6`, `V7`, triggers `V8`)

| Columna | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en LAB-138 |
| --- | --- | --- | --- |
| `id` | `uuid` PK | `java.util.UUID` | Identificador del fragmento |
| `document_id` | `uuid` FK -> `document(id)` | `java.util.UUID` | Relación padre (`ON DELETE CASCADE`) |
| `chunk_index` | `integer` NOT NULL | `Integer` | Posición en documento o `nextval('retrieval.catalog_chunk_index_seq')` para `PRODUCT` |
| `content` | `text` NOT NULL | `String` | Texto del fragmento (dispara triggers `V8` hacia `retrieval.chunk_lexical`) |
| `embedding` | `public.vector(1024)` NULL | `io.r2dbc.postgresql.codec.Vector` (`Vector.of(float[])`) | Codificado en binario con `VectorCodec` (sin `::public.vector`); `bindNull(..., Vector.class)` si aplica |
| `embedding_model` | `text` NULL | `String` | Nombre real del modelo (`bge-m3`); restricción `CHECK ((embedding IS NULL) = (embedding_model IS NULL))` |
| `metadata` | `jsonb` NOT NULL | `String` (`jsonb_strip_nulls(...)` o `CAST($n AS jsonb)`) | Atributos de conocimiento (`topic`, `type`, `section`, `position`) o producto (`category`, `reference_price`, `stock`, `in_stock`) |
| `source_type` | `text` NOT NULL (`KNOWLEDGE`\|`PRODUCT`) | `String` | Separa corpus de conocimiento y catálogo |
| `external_id` | `text` NULL | `String` | `product_id` en `PRODUCT` (índice único parcial `chunk_product_external_id_uidx`) |
| `content_hash` | `text` NULL | `String` | Hash determinista para evitar recalcular embeddings sin cambios |
| `sync_run_id` | `uuid` NULL | `java.util.UUID` | Marca la corrida vigente para poder podar productos ausentes con `deleteStaleProducts` |

### 3. `retrieval.indexing_lock` (`V5`)

| Columna | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en LAB-138 |
| --- | --- | --- | --- |
| `name` | `text` PK | `String` | `"embeddings"` o `"catalog_sync"` |
| `owner` | `text` NOT NULL | `String` | Identificador único de la ejecución titular |
| `locked_until` | `timestamptz` NOT NULL | Calculado en SQL (`now() + make_interval(secs => $n)`) | Caducidad basada **exclusivamente** en el reloj de PostgreSQL (TTL 90 s por defecto) |

### 4. `retrieval.catalog_sync_run` (`V6`)

| Columna | Tipo PostgreSQL | Tipo Java (R2DBC) | Uso en LAB-138 |
| --- | --- | --- | --- |
| `run_id` | `uuid` PK | `java.util.UUID` | Identificador de la corrida |
| `status` | `text` NOT NULL (`RUNNING`\|`COMPLETED`\|`FAILED`) | `CatalogSyncState` | Ciclo de vida con check `catalog_sync_run_terminal_chk` |
| `embedding_model` | `text` NOT NULL | `String` | Modelo empleado en la sincronización |
| `force_reindex` | `boolean` NOT NULL | `Boolean` | Indica si se ignoran hashes previos |
| `max_products` | `integer` NULL | `Integer` (`bindNull` si es nulo) | Tope opcional de productos a procesar |
| `products_read`, `indexed_count`, `unchanged_count`, `deleted_count`, `failed_count` | `integer` NOT NULL | `Integer` | Contadores actualizados página a página y al cerrar |
| `error_code`, `error_detail` | `text` NULL | `String` (`bindNull` si son nulos) | Detalle de fallo o reconciliación de corrida huérfana |
| `started_at`, `finished_at` | `timestamptz` | `OffsetDateTime` -> `Instant` | Fechas de inicio y cierre (`now()` en PostgreSQL) |

## Invariantes de datos preservados

1. **Atomicidad por documento (ADR-0017)**: ningún chunk queda con vector de una versión distinta a la de su documento; si
   `updated_at` cambia durante el cálculo de embeddings, la transacción hace rollback completo.
2. **Aislamiento conocimiento vs catálogo**: `R2dbcDocumentCatalogAdapter` y `R2dbcEmbeddingStoreAdapter` filtran siempre
   por `source_type = 'KNOWLEDGE'`; `R2dbcCatalogChunkStoreAdapter` opera exclusivamente sobre `source_type = 'PRODUCT'`
   y el documento `catalog:olist`.
3. **Triggers léxicos (`V8`)**: `chunk_lexical_sync_ins` y `chunk_lexical_sync_upd` siguen alimentando
   `retrieval.chunk_lexical` al insertar o actualizar `chunk.content` desde R2DBC, manteniendo consistencia con la
   búsqueda híbrida (que sigue en JDBC hasta LAB-139).
4. **Sin cambios de contrato**: los modelos de dominio (`IngestedDocument`, `DocumentSummary`, `PendingDocument`,
   `ChunkEmbedding`, `EmbeddedProductChunk`, `CatalogSyncStatus`, `CatalogSyncSummary`) no cambian de forma.
