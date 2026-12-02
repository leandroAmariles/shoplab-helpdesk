# Modelo de datos: LAB-35 Búsqueda híbrida

Esquema SQL aditivo, modelos de dominio de `shoplab-retrieval-service` y `shoplab-chat-service`, y configuración. Los
nombres de clases, campos y columnas están en inglés (Constitución III). Sin cambios en la base `chat`.

---

## 1. Migración `V8__chunk_full_text_search.sql` (`retrieval`)

Ubicación: `shoplab-retrieval-service/src/main/resources/db/migration/retrieval/`. Se ejecuta con `search_path = retrieval`
(`ModuleSchemaMigrator`), dentro de una transacción; no usa `CONCURRENTLY` (ver `research.md` D-12).

```sql
-- 1. Accent/case folding shared by indexing and querying (es/pt). IMMUTABLE so it can feed an index expression.
CREATE FUNCTION lexical_normalize(content text) RETURNS text
    LANGUAGE sql IMMUTABLE PARALLEL SAFE
    AS $$ SELECT translate(content,
        'ÁÀÂÃÄÅáàâãäåÉÈÊËéèêëÍÌÎÏíìîïÓÒÔÕÖóòôõöÚÙÛÜúùûüÇçÑñ',
        'AAAAAAaaaaaaEEEEeeeeIIIIiiiiOOOOOoooooUUUUuuuuCcNn') $$;

-- 2. Neutral text search configuration: simple tokens + Spanish stop words, no stemming (mixed es/pt/en corpus).
CREATE TEXT SEARCH DICTIONARY shoplab_stop (TEMPLATE = pg_catalog.simple, STOPWORDS = spanish);
CREATE TEXT SEARCH CONFIGURATION shoplab_fts (COPY = pg_catalog.simple);
ALTER TEXT SEARCH CONFIGURATION shoplab_fts
    ALTER MAPPING FOR asciiword, word, numword, asciihword, hword, numhword,
                      hword_asciipart, hword_part, hword_numpart
    WITH shoplab_stop;

-- 3. Lexical representation of each chunk; a side table keeps the vector heap and its HNSW indexes untouched.
CREATE TABLE chunk_lexical (
    chunk_id    uuid     PRIMARY KEY REFERENCES chunk (id) ON DELETE CASCADE,
    content_tsv tsvector NOT NULL
);

-- 4. Always in step with chunk.content (inserts, content updates; deletes cascade).
CREATE FUNCTION chunk_lexical_sync() RETURNS trigger
    LANGUAGE plpgsql
    AS $$
BEGIN
    INSERT INTO chunk_lexical (chunk_id, content_tsv)
    VALUES (NEW.id, to_tsvector('shoplab_fts'::regconfig, lexical_normalize(NEW.content)))
    ON CONFLICT (chunk_id) DO UPDATE SET content_tsv = EXCLUDED.content_tsv;
    RETURN NULL;
END
$$;

CREATE TRIGGER chunk_lexical_sync_ins AFTER INSERT ON chunk
    FOR EACH ROW EXECUTE FUNCTION chunk_lexical_sync();
CREATE TRIGGER chunk_lexical_sync_upd AFTER UPDATE OF content ON chunk
    FOR EACH ROW WHEN (OLD.content IS DISTINCT FROM NEW.content) EXECUTE FUNCTION chunk_lexical_sync();

-- 5. Existing chunks (knowledge base + 32,951 products) become searchable without touching embeddings.
INSERT INTO chunk_lexical (chunk_id, content_tsv)
SELECT id, to_tsvector('shoplab_fts'::regconfig, lexical_normalize(content)) FROM chunk
ON CONFLICT (chunk_id) DO NOTHING;

CREATE INDEX chunk_lexical_tsv_gin_idx ON chunk_lexical USING gin (content_tsv);
```

**Invariantes**
- Todo `chunk` tiene exactamente una fila en `chunk_lexical` (FK + disparadores + relleno). Una prueba de integración lo
  verifica tras `INSERT`, `UPDATE content`, `replaceDocument` y borrado de documento.
- `chunk_lexical` no almacena `source_type`, modelo de embeddings ni metadatos: la elegibilidad y los filtros se evalúan
  siempre sobre `chunk` (y `document`) para que ambas ramas compartan el mismo conjunto elegible (FR-008).
- No se tocan `embedding`, `embedding_model`, `metadata` ni los índices HNSW/B-tree de `V2`, `V6` y `V7`.

**Prueba de la migración** (Testcontainers, `RetrievalSchemaV8IntegrationTests`): aplica `V1..V8` sobre una base con datos de
`V7`, comprueba el relleno de todos los chunks, que el GIN se usa (`EXPLAIN`), la coherencia ante cambios de `content`, y
que una base sin el archivo `spanish.stop` o sin `vector` aborta con `DATABASE_MIGRATION_FAILED` nombrando el módulo
(como `RetrievalMigrationWithoutVectorExtensionTests`).

---

## 2. Dominio de `shoplab-retrieval-service`

Paquete `com.shoplab.retrieval.domain`. Sin dependencias de Spring, JDBC ni Reactor.

### 2.1 Enums (`model/enums/`)

| Tipo | Valores | Notas |
|---|---|---|
| `SearchMode` | `VECTOR`, `HYBRID` | `fromExternalValue(String)`; nulo → `VECTOR`; desconocido → `INVALID_SEARCH_MODE` |
| `RetrievalBranch` | `VECTOR`, `LEXICAL` | rama que aportó un hit |
| `DegradationReason` | `EMBEDDING_TIMEOUT`, `EMBEDDING_FAILURE`, `EMBEDDING_BUDGET`, `LEXICAL_TIMEOUT`, `LEXICAL_FAILURE` | etiqueta de métricas y campo `degradationReason` |

### 2.2 Constantes (`model/constants/RetrievalConstants`, `@UtilityClass` anidada `Hybrid`)

`HYBRID_SEARCH_METRIC`, `HYBRID_BRANCH_DURATION_METRIC`, `HYBRID_CONTRIBUTION_METRIC`, `HYBRID_DEGRADED_METRIC`,
`BRANCH_TAG`, `CONTRIBUTION_TAG`, `DEFAULT_RRF_K = 60`, `DEFAULT_CANDIDATE_MULTIPLIER = 4`, `MIN_CANDIDATES = 20`,
`MAX_CANDIDATES = 200`, `MAX_QUERY_CHARS = 512`.

### 2.3 Modelos (`model/`)

| Registro | Campos | Propósito |
|---|---|---|
| `RankFusionSettings` | `int rrfK`, `int candidateMultiplier`, `int minCandidates`, `int maxCandidates`, `Duration branchTimeout`, `List<String> catalogIgnoredTerms` | valores validados de configuración; `candidatesFor(int limit)` = `clamp(limit × multiplier, min, max)` y nunca menor que `limit` |
| `FusedHit<T>` | `T hit`, `double fusedScore`, `Integer vectorRank`, `Integer lexicalRank` | resultado de la fusión; `branches()` deriva de los rangos no nulos |
| `HybridSearchOutcome<T>` | `List<FusedHit<T>> hits`, `SearchMode mode`, `boolean degraded`, `DegradationReason reason`, `int vectorCandidates`, `int lexicalCandidates` | respuesta del caso de uso; en modo `VECTOR` no se usa |

`SearchResult` y `ProductSearchResult` **no cambian**: ambas ramas los producen, con `score` = coseno. Solo en modo
degradado a solo léxico no hay vector de consulta y la rama léxica devuelve `score = 0.0`; el `HybridSearchExecutor` lo
sabe y lo comunica con `degraded = true` (nunca se interpreta ese `0.0` como una similitud).

### 2.4 Servicios de dominio (`service/`)

- **`ReciprocalRankFusion`**: `fuse(List<T> vector, List<T> lexical, Function<T, K> key, int k, int limit)`.
  `fusedScore(d) = Σ 1 / (k + rank_i(d))` con `rank` base 1 en cada lista; un chunk en ambas listas se cuenta una vez y
  conserva los campos del hit vectorial. Orden: `fusedScore` ↓, mejor rango entre ramas ↑, clave ↑ (FR-005). Recorta a
  `limit`. Función pura: las pruebas unitarias cubren solape, una sola rama, listas vacías, empates y determinismo.

### 2.5 Puertos

| Puerto | Dirección | Contrato |
|---|---|---|
| `SearchChunksServicePort` | in | `search(query, limit, filters, mode)` → `Mono<HybridSearchOutcome<SearchResult>>`; la firma actual de 3 argumentos queda como `VECTOR` |
| `SearchProductsServicePort` | in | ídem con `ProductSearchResult` |
| `LexicalSearchPort` | out (nuevo) | `searchKnowledge(query, model, queryVector?, candidates, filters)` → `Mono<List<SearchResult>>` y `searchProducts(...)` → `Mono<List<ProductSearchResult>>`; `queryVector` nulo = modo degradado (`score = 0.0`) |
| `EmbeddingMetricsPort` / `CatalogMetricsPort` | out | `recordHybridSearch(sourceType, outcome)`, `recordHybridBranch(branch, sourceType, elapsed)`, `recordHybridContribution(sourceType, contribution, count)`, `recordHybridDegraded(reason)`; implementaciones por defecto vacías, como `recordFilteredSearch` |

`EmbeddingStorePort.search` y `CatalogChunkStorePort.searchProducts` se invocan con `candidates` en vez de `limit`.

### 2.6 Casos de uso (`application/usecase/`)

- `SearchChunksUseCase` y `SearchProductsUseCase`: tras validar consulta, filtros y modo (antes de tocar el modelo de
  embeddings), si `mode = HYBRID` delegan en **`HybridSearchExecutor`**; si no, ejecutan el camino actual sin cambios.
- **`HybridSearchExecutor`** (genérico, evita duplicar la orquestación): embebe la consulta con el tiempo máximo de rama;
  en paralelo ejecuta la rama vectorial y la léxica, cada una con `timeout(branchTimeout)`; aplica la tabla de degradación
  de `research.md` D-8; fusiona con `ReciprocalRankFusion` y registra métricas.
- `MetadataFilterValidator` gana `parseSearchMode(String)`; reutiliza la lista blanca existente de filtros.

### 2.7 Infraestructura

- `JdbcLexicalSearchAdapter` implementa `LexicalSearchPort` con la consulta de dos niveles de `research.md` D-6.
- `ChunkFilterSql` (componente nuevo en `infrastructure/out/persistence`): predicados de filtro compartidos por
  `JdbcEmbeddingStoreAdapter`, `JdbcCatalogChunkStoreAdapter` y `JdbcLexicalSearchAdapter`.
- DTO de respuesta: `KnowledgeSearchHitResponse` / `ProductSearchHitResponse` y sus respuestas ganan los campos
  opcionales de `contracts/http-api.md`, con `@JsonInclude(NON_NULL)`.
- `ResponseCodeEnum`: `INVALID_SEARCH_MODE("SLHD_RETR_00015", UNPROCESSABLE_CONTENT, ...)`.

---

## 3. Configuración de `shoplab-retrieval-service` (`RetrievalHybridProperties`)

Prefijo `shoplab.retrieval.hybrid` (`@ConfigurationProperties`, `@Validated`; detalle en
`contracts/configuration-observability.md`). Se vuelcan a `RankFusionSettings` al arrancar; un valor fuera de rango impide
el arranque con un mensaje que nombra la propiedad.

---

## 4. Dominio y aplicación de `shoplab-chat-service`

| Elemento | Cambio |
|---|---|
| `SearchMode` (enum `VECTOR`, `HYBRID`) | nuevo en `domain/model/enums` |
| `RetrievedContext` (`List<ContextFragment> fragments`, `SearchMode mode`, `boolean degraded`, `int vectorCandidates`, `int lexicalCandidates`) | nuevo en `domain/model` |
| `KnowledgeContextPort` | `retrieveContext(question, limit, filters, mode)` con implementación por defecto sobre `retrieve(...)` |
| `RagProperties` | `SearchMode searchMode` (por defecto `VECTOR`) |
| `ContextSelector` | si `degraded`, conserva los primeros `topK` sin umbral de coseno |
| `ChatMetricsPort` / `TurnTrace` | `recordRetrievalSearch(mode, degraded)`; atributos `retrieval_mode`, `retrieval_degraded`, `retrieval_vector_candidates`, `retrieval_lexical_candidates` |
| `HttpKnowledgeSearchClient` | envía `searchMode` solo si es `HYBRID`; lee `degraded`, `vectorCandidates`, `lexicalCandidates`; el cliente generado (`KnowledgeSearchApi`) añade el parámetro |
| `ContextFragment` | **sin cambios**: `score` sigue siendo el coseno |

---

## 5. Evaluación

### `shoplab-eval` (Python)

| Elemento | Cambio |
|---|---|
| `KnowledgeSearchClient.search(query, limit, search_mode)` | añade `searchMode` a la URL cuando es `hybrid` |
| CLI `retrieval` | `--search-mode {vector,hybrid}` (por defecto `vector`); `quality` no cambia (usa el modo configurado en el chat) |
| `store_payload.retrieval_payload` | `retrieval_config.search_mode` |
| `golden-lexical.jsonl` | conjunto curado de consultas sensibles a léxico y de control (misma estructura que `golden.jsonl`) |

### `shoplab-contracts` y `shoplab-eval-service` (campo opcional del historial)

| Elemento | Cambio |
|---|---|
| `openapi/eval/v1/eval-api.yaml` | `search_mode` (`string`, `vector` \| `hybrid`, opcional) en `RetrievalConfigRequest` y en el `retrieval_config` del detalle de ejecución |
| `RetrievalConfigRequest` (DTO) y `RetrievalConfig` (dominio) | campo `searchMode` opcional (`@JsonProperty("search_mode")`); nulo para las ejecuciones previas |
| `JdbcEvalHistoryAdapter` / `EvalRunRequestMapper` / `EvalHistoryMapper` | lo leen y lo escriben en el JSON de `retrieval_config`; **sin migración** |
