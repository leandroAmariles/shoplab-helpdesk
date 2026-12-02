---
description: "Task list for LAB-35 hybrid search (vector + full-text) implementation"
---

# Tasks: LAB-35 Búsqueda híbrida (vectorial + texto completo)

**Input**: Design documents from `/specs/LAB-35-hybrid-search/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Obligatorias (Constitución IV, FR-021). Se escriben antes o junto con la implementación, son 100 % deterministas en CI sin Ollama real (`DeterministicEmbeddingPort`, WireMock, Testcontainers `pgvector/pgvector:0.8.7-pg16`) y mantienen cobertura de líneas JaCoCo ≥ 80 %, `0` violaciones de Checkstyle y PMD, líneas ≤ 121 caracteres.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes)
- **[USn]**: Historia de usuario de la especificación (`US1`–`US4`)
- **VERIFICAR**: Validación previa de supuestos, contratos o precondiciones
- **APROBACIÓN**: Publicación de artefactos, activación de configuración en entornos o apertura/merge de Pull Requests: requiere confirmación explícita del usuario

**Rutas relativas** (todas bajo el directorio de proyectos `IdeaProjects/`):
- `RETR`: `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval`
- `RETRT`: `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval`
- `RETRR`: `shoplab-retrieval-service/src/main/resources`
- `RETRTR`: `shoplab-retrieval-service/src/test/resources`
- `CHAT`: `shoplab-chat-service/src/main/java/com/shoplab/chat`
- `CHATT`: `shoplab-chat-service/src/test/java/com/shoplab/chat`
- `EVALS`: `shoplab-eval-service/src/main/java/com/shoplab/eval`
- `EVALST`: `shoplab-eval-service/src/test/java/com/shoplab/eval`
- `EVAL`: `shoplab-eval` (Python: `src/shoplab_eval/`, `tests/`)
- `CONTRACTS`: `shoplab-contracts`
- `HELP`: `shoplab-helpdesk`

---

## Phase 1: Setup

**Purpose**: Puerta de integración con LAB-36/LAB-130, ramas y verificación de las bases sobre las que se construye.

- [X] T001 VERIFICAR que LAB-36 (filtros por metadatos, `V7`, `SLHD_RETR_00014`) y LAB-130 (`shoplab-eval-service` extraído) están integradas en `origin/main` de `shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service` y `shoplab-eval-service` (`git log origin/main --oneline`); si no lo están, detenerse e informar al usuario antes de seguir (puerta "Fase 0" del plan)
- [X] T002 Crear la rama `feature/LAB-35-hybrid-search` desde `origin/main` en `shoplab-contracts/`, `shoplab-retrieval-service/`, `shoplab-chat-service/`, `shoplab-eval-service/`, `shoplab-eval/` y `shoplab-infra/` (depende de T001)
- [X] T003 [P] VERIFICAR en `shoplab-retrieval-service/` el estado vigente: última migración `V7__chunk_metadata_filter_indexes.sql`, último código `SLHD_RETR_00014` en `RETR/shared/exception/ResponseCodeEnum.java`, firmas de `SearchChunksServicePort`, `SearchProductsServicePort`, `EmbeddingStorePort`, `CatalogChunkStorePort` y `MetadataFilterValidator`
- [X] T004 [P] VERIFICAR en `shoplab-chat-service/` las firmas vigentes de `KnowledgeContextPort`, `HttpKnowledgeSearchClient` (llamada a `KnowledgeSearchApi.searchKnowledge`), `StreamChatUseCase.search(...)`/`relax(...)`, `ContextSelector` y `RagProperties`
- [X] T005 [P] VERIFICAR en `shoplab-eval-service/` y `shoplab-contracts/openapi/eval/v1/eval-api.yaml` que `RetrievalConfigRequest` rechaza claves desconocidas (`additionalProperties: false`, `UnknownProperty.reject`) y que `retrieval_config` se guarda como JSON sin columnas propias (sin migración)
- [X] T006 [P] Inicializar `HELP/specs/LAB-35-hybrid-search/validation.md` con el esqueleto de evidencias: secciones `SC-001`, `SC-002`, `Calidad (quality)`, `Latencia SC-005`, `Decisión sobre el valor por defecto en dev`

---

## Phase 2: Foundational — Contratos, migración `V8`, dominio y configuración base

**Purpose**: Contrato OpenAPI, migración `V8`, enums y configuración de ambos servicios. Bloquea todas las historias.

**⚠️ CRITICAL**: Ninguna historia de usuario puede comenzar hasta completar esta fase.

### Contratos

- [X] T007 Ampliar `CONTRACTS/openapi/retrieval/v1/retrieval-api.yaml` según [contracts/http-api.md](contracts/http-api.md): parámetro opcional `searchMode` (`string`, enum `VECTOR`, `HYBRID`, defecto `VECTOR`) en `GET /api/knowledge/search` y `GET /api/knowledge/products/search`; en `KnowledgeSearchResponse` y `ProductSearchResponse` los campos opcionales `mode` (`string`), `degraded` (`boolean`), `degradationReason` (enum `EMBEDDING_TIMEOUT`, `EMBEDDING_FAILURE`, `EMBEDDING_BUDGET`, `LEXICAL_TIMEOUT`, `LEXICAL_FAILURE`), `vectorCandidates` y `lexicalCandidates` (`integer`); en `KnowledgeSearchHitResponse` y `ProductSearchHitResponse` los campos opcionales `fusedScore` (`number`, `double`) y `branches` (`array` de enum `VECTOR`, `LEXICAL`); `score` sigue siendo `required`; añadir `SLHD_RETR_00015` a la descripción del `422` de ambas operaciones
- [X] T008 [P] Ampliar `CONTRACTS/openapi/eval/v1/eval-api.yaml` con `search_mode` (`string`, enum `vector`, `hybrid`, opcional) en `RetrievalConfigRequest` y en el esquema `retrieval_config` del detalle de ejecución, manteniendo `additionalProperties: false`
- [X] T009 Ejecutar `./mvnw verify` y `bash scripts/check-openapi-compatibility.sh` en `shoplab-contracts/` y corregir hasta que no haya cambios incompatibles; verificar que el cliente `KnowledgeSearchApi` regenerado incluye `searchMode` (depende de T007, T008)
- [ ] T010 APROBACIÓN Publicar la nueva versión minor de `shoplab-contracts` y actualizar su versión en `shoplab-retrieval-service/pom.xml`, `shoplab-chat-service/pom.xml` y `shoplab-eval-service/pom.xml` (depende de T009)

### `shoplab-retrieval-service`: dominio, configuración y esquema

- [X] T011 [P] Crear los enums `SearchMode` (`VECTOR`, `HYBRID`; `fromExternalValue(String)`: nulo → `VECTOR`, valor desconocido o con otra capitalización → excepción tipada `INVALID_SEARCH_MODE`), `RetrievalBranch` (`VECTOR`, `LEXICAL`) y `DegradationReason` (`EMBEDDING_TIMEOUT`, `EMBEDDING_FAILURE`, `EMBEDDING_BUDGET`, `LEXICAL_TIMEOUT`, `LEXICAL_FAILURE`) en `RETR/domain/model/enums/`
- [X] T012 [P] Añadir a `RETR/domain/model/constants/RetrievalConstants.java` (clase `@UtilityClass` anidada `Hybrid`) las constantes `HYBRID_SEARCH_METRIC = "retrieval.search.hybrid"`, `HYBRID_BRANCH_DURATION_METRIC = "retrieval.search.hybrid.branch.duration"`, `HYBRID_CONTRIBUTION_METRIC = "retrieval.search.hybrid.contribution"`, `HYBRID_DEGRADED_METRIC = "retrieval.search.hybrid.degraded"`, `BRANCH_TAG`, `CONTRIBUTION_TAG`, `OUTCOME_TAG`, `DEFAULT_RRF_K = 60`, `DEFAULT_CANDIDATE_MULTIPLIER = 4`, `MIN_CANDIDATES = 20`, `MAX_CANDIDATES = 200`, `MAX_QUERY_CHARS = 512`
- [X] T013 [P] Añadir `INVALID_SEARCH_MODE("SLHD_RETR_00015", HttpStatus.UNPROCESSABLE_CONTENT, ...)` a `RETR/shared/exception/ResponseCodeEnum.java` y ampliar `RETRT/shared/exception/ResponseCodeEnumTests.java`; el error se lanza con `ExceptionUtil.business` y solo `GlobalExceptionHandler` lo traduce a HTTP
- [X] T014 [P] Crear `RETR/config/RetrievalHybridProperties.java` (`@ConfigurationProperties("shoplab.retrieval.hybrid")`, `@Validated`) con `rrf-k` (`1..1000`, defecto `60`), `candidate-multiplier` (`1..10`, defecto `4`), `min-candidates` (`1..200`, defecto `20`), `max-candidates` (`>= 50` y `>= min-candidates`, defecto `200`), `branch-timeout` (`> 0`, defecto `5s`), `max-query-chars` (`16..4000`, defecto `512`) y `catalog-ignored-terms` (defecto `producto,catalogo,categoria,precio,referencia,brl,disponibilidad,stock,unidades,agotado`); registrar los valores con sus variables `SHOPLAB_RETRIEVAL_HYBRID_*` en `RETRR/application.yml` según [contracts/configuration-observability.md](contracts/configuration-observability.md); un valor fuera de rango impide el arranque nombrando la propiedad; prueba `RETRT/config/RetrievalHybridPropertiesTests.java`
- [X] T015 [P] Crear `RETR/domain/model/RankFusionSettings.java` (`rrfK`, `candidateMultiplier`, `minCandidates`, `maxCandidates`, `branchTimeout`, `catalogIgnoredTerms`) con `candidatesFor(int limit)` = `clamp(limit × candidateMultiplier, minCandidates, maxCandidates)` y nunca menor que `limit` (FR-004), más el método de fábrica desde `RetrievalHybridProperties`; prueba `RETRT/domain/model/RankFusionSettingsTests.java` (límites 1, 20, 50 y valores extremos)
- [X] T016 Crear `RETRR/db/migration/retrieval/V8__chunk_full_text_search.sql` con el contenido exacto de [data-model.md](data-model.md) §1: función `lexical_normalize(text)` `IMMUTABLE PARALLEL SAFE` (`translate` de vocales con tilde, `ñ`, `ç`, diéresis), diccionario `shoplab_stop` (`TEMPLATE = pg_catalog.simple, STOPWORDS = spanish`), configuración `shoplab_fts` mapeada para los tipos de token de palabra y número, tabla `chunk_lexical (chunk_id uuid PRIMARY KEY REFERENCES chunk (id) ON DELETE CASCADE, content_tsv tsvector NOT NULL)`, función y disparadores `AFTER INSERT` y `AFTER UPDATE OF content` (con `WHEN (OLD.content IS DISTINCT FROM NEW.content)`), relleno `INSERT ... SELECT` de todos los chunks con `ON CONFLICT DO NOTHING` e índice `chunk_lexical_tsv_gin_idx` (GIN); sin `CONCURRENTLY`, sin tocar `chunk` ni sus índices
- [X] T017 Crear `RETRT/schema/RetrievalSchemaV8IntegrationTests.java` (Testcontainers, `SharedPostgres`): aplicar `V1..V7`, sembrar chunks `KNOWLEDGE` y `PRODUCT`, aplicar `V8` y comprobar que `count(chunk_lexical) = count(chunk)` (SC-008); `INSERT`, `UPDATE content`, `replaceDocument` y borrado de documento mantienen la coherencia; `lexical_normalize('DEVOLUCIÓN')` = `lexical_normalize('devolucion')`; el texto `99.90` se conserva como un solo lexema; `EXPLAIN` con `enable_seqscan = off` usa `chunk_lexical_tsv_gin_idx` (depende de T016)
- [X] T018 Extraer los predicados de filtro duplicados (`topics`, `documentType`, `category` con `category_en`, `minPrice`, `maxPrice`, `inStock`, guardas `jsonb_typeof`) de `RETR/infrastructure/out/persistence/JdbcEmbeddingStoreAdapter.java` y `RETR/infrastructure/out/persistence/JdbcCatalogChunkStoreAdapter.java` a un componente nuevo `RETR/infrastructure/out/persistence/ChunkFilterSql.java` y hacer que ambos lo usen sin cambiar su comportamiento; prueba `RETRT/infrastructure/out/persistence/ChunkFilterSqlTests.java`; las pruebas existentes (`JdbcFilteredVectorStoreIntegrationTests`, `JdbcKnowledgeBaseAdapterTests`, `SearchChunksUseCaseTests`) deben pasar **sin modificarse**

### `shoplab-chat-service`: dominio y configuración base

- [X] T019 [P] Crear el enum `SearchMode` (`VECTOR`, `HYBRID`) en `CHAT/domain/model/enums/` y el registro `RetrievedContext` (`List<ContextFragment> fragments`, `SearchMode mode`, `boolean degraded`, `int vectorCandidates`, `int lexicalCandidates`) en `CHAT/domain/model/`; añadir `SearchMode searchMode` (defecto `VECTOR`) a `CHAT/config/RagProperties.java` y `search-mode: ${SHOPLAB_CHAT_RAG_SEARCH_MODE:vector}` a `shoplab-chat-service/src/main/resources/application.yml` (valor aceptado en cualquier capitalización, valor inválido impide el arranque); prueba `CHATT/config/RagPropertiesSearchModeTests.java`

**Checkpoint**: Contrato publicado, `V8` aplicada y configuración base lista — las historias pueden comenzar.

---

## Phase 3: User Story 1 — Recuperar coincidencias exactas que la búsqueda vectorial pierde (Priority: P1) 🎯 MVP

**Goal**: `retrieval-service` ejecuta en paralelo la rama vectorial y la léxica y devuelve una única lista fusionada con RRF (conocimiento y catálogo), determinista y sin duplicados.

**Independent Test**: Con el corpus de `HybridCorpusFixtures` en Testcontainers, `searchMode=HYBRID` coloca el chunk con el término literal (`boleto bancário`) en posición igual o mejor que `VECTOR`, mantiene el chunk parafraseado por la rama vectorial, deduplica, respeta `limit` y repite exactamente el mismo orden y puntuaciones.

### Tests de US1 (escribir primero; deben fallar antes de implementar)

- [X] T020 [P] [US1] Crear `RETRT/domain/service/ReciprocalRankFusionTests.java`: chunk en ambas listas aparece una vez con mayor `fusedScore` que uno de una sola rama en la misma posición (`Σ 1/(k + rank)` con rank base 1, `k = 60`); solo una rama; ambas vacías; empate resuelto por mejor rango entre ramas y luego por clave ascendente; recorte a `limit`; dos ejecuciones idénticas
- [X] T021 [P] [US1] Crear `RETRT/support/HybridCorpusFixtures.java` con un corpus mínimo y vectores controlados: chunk `payments` con `boleto bancário` y plazo `30 días`, chunks semánticamente cercanos sin el término, chunk parafraseado (`reembolsos y devoluciones`), chunk con texto repetitivo largo, y productos (categorías `perfumaria`, `fashion_calcados`) con el texto de `CatalogTextFormatter`
- [X] T022 [P] [US1] Crear `RETRT/infrastructure/out/persistence/JdbcLexicalSearchAdapterIntegrationTests.java` (Testcontainers): coincidencia literal; `devolución`/`DEVOLUCION`/`DEVOLUCIÓN` equivalentes; consulta `a & b | !c :*`, comillas sin cerrar y `'x` sin error ni operadores interpretados; consulta solo con stop-words (`de la`) → lista vacía; `30 días` y `99.90` casan; términos ignorados del catálogo (`stock precio`) no devuelven productos; con vector de consulta el `score` es el coseno y sin él es `0.0`; orden determinista; `EXPLAIN` usa el GIN y el coseno solo se evalúa para los candidatos (consulta de dos niveles)
- [X] T023 [P] [US1] Crear `RETRT/application/usecase/HybridSearchExecutorTests.java` (dobles de puertos): fusión de ambas ramas sin duplicados; rama léxica vacía ⇒ mismo orden que la vectorial (FR-007); rama vectorial vacía y léxica con candidatos ⇒ resultado léxico; a lo sumo `limit` chunks; dos ejecuciones idénticas; `candidatesFor(limit)` se pide a cada rama; conocimiento (clave `chunkId`) y catálogo (clave `productId`)
- [X] T024 [P] [US1] Crear `RETRT/infrastructure/in/rest/KnowledgeHybridControllerTests.java` y ampliar `RETRT/infrastructure/in/rest/CatalogSearchControllerTests.java` (WebFlux test): `searchMode=HYBRID` devuelve `mode`, `degraded`, `vectorCandidates`, `lexicalCandidates` y, por hit, `fusedScore`, `branches` y `score` obligatorio

### Implementación de US1

- [X] T025 [P] [US1] Implementar `RETR/domain/service/ReciprocalRankFusion.java` como función pura `fuse(List<T> vector, List<T> lexical, Function<T, K> key, int k, int limit)`: orden por `fusedScore` descendente, mejor rango entre ramas ascendente y clave ascendente; un chunk en ambas ramas conserva los campos del hit vectorial (hace pasar T020)
- [X] T026 [P] [US1] Crear `RETR/domain/model/FusedHit.java` (`T hit`, `double fusedScore`, `Integer vectorRank`, `Integer lexicalRank`, método `branches()`) y `RETR/domain/model/HybridSearchOutcome.java` (`hits`, `mode`, `degraded`, `reason`, `vectorCandidates`, `lexicalCandidates`) según [data-model.md](data-model.md) §2.3
- [X] T027 [P] [US1] Crear el puerto de salida `RETR/application/port/out/LexicalSearchPort.java` con `searchKnowledge(String query, String model, float[] queryVector, int candidates, MetadataFilterCriteria filters)` → `Mono<List<SearchResult>>` y `searchProducts(...)` → `Mono<List<ProductSearchResult>>` (`queryVector` nulo = modo degradado, `score = 0.0`)
- [X] T028 [US1] Implementar `RETR/infrastructure/out/persistence/JdbcLexicalSearchAdapter.java` (`@Component`, `@DependsOn("moduleSchemaMigrator")`, `BlockingCalls`) con la consulta de dos niveles de [research.md](research.md) D-6: lexemas por `tsvector_to_array(to_tsvector('shoplab_fts', lexical_normalize(:query)))` menos los términos ignorados, `tsquery` OR con `quote_literal`, consulta `NULL` ⇒ sin candidatos, recorte a `max-query-chars`, subconsulta interna con `chunk_lexical.content_tsv @@ query`, elegibilidad (`embedding IS NOT NULL`, `embedding_model`, `source_type`), predicados de `ChunkFilterSql`, orden `ts_rank_cd(content_tsv, query, 1) DESC` y `chunk_id`, y consulta externa que calcula `1 - (embedding <=> :queryVector)`; todo parametrizado (depende de T018, T027)
- [X] T029 [P] [US1] Añadir métodos por defecto vacíos `recordHybridSearch(sourceType, outcome)`, `recordHybridBranch(branch, sourceType, elapsed)`, `recordHybridContribution(sourceType, contribution, count)` y `recordHybridDegraded(reason)` a `RETR/application/port/out/EmbeddingMetricsPort.java` y `RETR/application/port/out/CatalogMetricsPort.java`
- [X] T030 [US1] Implementar `RETR/application/usecase/HybridSearchExecutor.java` (genérico para conocimiento y catálogo): embebe la consulta, ejecuta la rama vectorial (pidiendo `candidatesFor(limit)`) y la léxica en paralelo con `timeout(branchTimeout)`, fusiona con `ReciprocalRankFusion`, rellena `HybridSearchOutcome` y registra métricas por rama y contribución (`vector_only`, `lexical_only`, `both`); sin dependencias de infraestructura (depende de T015, T025, T026, T027, T029)
- [X] T031 [US1] Añadir `search(String query, Integer limit, MetadataFilterCriteria filters, SearchMode mode)` → `Mono<HybridSearchOutcome<SearchResult>>` a `RETR/application/port/in/SearchChunksServicePort.java` y delegar en el ejecutor desde `RETR/application/usecase/SearchChunksUseCase.java` cuando `mode = HYBRID`; con `VECTOR` se ejecuta el camino actual sin tocarlo (depende de T030)
- [X] T032 [US1] Ídem para catálogo: `SearchProductsServicePort` y `RETR/application/usecase/SearchProductsUseCase.java` con `ProductSearchResult` y clave `productId` (depende de T030)
- [X] T033 [P] [US1] Ampliar los DTO `RETR/infrastructure/in/rest/dto/KnowledgeSearchHitResponse.java`, `KnowledgeSearchResponse.java`, `ProductSearchHitResponse.java` y `ProductSearchResponse.java` con los campos opcionales de [contracts/http-api.md](contracts/http-api.md) §2 (`@JsonInclude(NON_NULL)`) y actualizar `RETR/infrastructure/in/rest/util/mapper/KnowledgeSearchResponseMapper.java` y `CatalogResponseMapper.java`
- [X] T034 [US1] Añadir el parámetro opcional `searchMode` a `RETR/infrastructure/in/rest/KnowledgeSearchController.java` y `CatalogSearchController.java` (el controlador solo construye el comando y llama al puerto de entrada) y devolver la respuesta híbrida con los mapeadores de T033 (depende de T031, T032, T033)
- [X] T035 [US1] Ejecutar `./mvnw verify` en `shoplab-retrieval-service/` y dejar en verde T017, T020–T024; comprobar a mano con `HybridCorpusFixtures` los escenarios 1, 2, 3, 4, 5 y 6 de la historia

**Checkpoint**: `GET .../search?searchMode=HYBRID` funciona de extremo a extremo en `retrieval-service` (MVP funcional).

---

## Phase 4: User Story 2 — Mantener filtros, aislamiento y compatibilidad (Priority: P1)

**Goal**: La búsqueda híbrida respeta filtros de LAB-36, aislamiento `KNOWLEDGE`/`PRODUCT`, el conjunto elegible de ADR-0017 y la validación `422`, y los clientes existentes no notan ningún cambio.

**Independent Test**: Con chunks `KNOWLEDGE` y `PRODUCT` coexistiendo, las búsquedas híbridas con y sin filtros devuelven solo chunks elegibles y filtrados; las llamadas sin `searchMode` responden exactamente como antes de LAB-35.

### Tests de US2

- [X] T036 [P] [US2] Crear `RETRT/infrastructure/out/persistence/JdbcHybridFilteredIntegrationTests.java` (Testcontainers): ambas ramas con `topics`, `documentType`, `category` (también `category_en`), `minPrice`/`maxPrice`, `inStock`; `sourceType = KNOWLEDGE` nunca devuelve `PRODUCT` y viceversa con el catálogo completo de la fixture; chunks sin embedding o con otro `embedding_model` no aparecen en ninguna rama; un producto que solo coincide por la rama léxica cumple todos los filtros; el hit solo léxico trae coseno en `score` (FR-011)
- [X] T037 [P] [US2] Crear `RETRT/infrastructure/in/rest/KnowledgeSearchCompatibilityTests.java`: sin `searchMode` y con `searchMode=VECTOR` la respuesta JSON no contiene `mode`, `degraded`, `fusedScore`, `branches`, `vectorCandidates` ni `lexicalCandidates` y es idéntica a la respuesta previa a LAB-35 (fixture JSON); `Mockito.verifyNoInteractions` sobre `LexicalSearchPort` y `HybridSearchExecutor` (SC-004)
- [X] T038 [P] [US2] Crear `RETRT/application/usecase/SearchModeValidationTests.java`: `searchMode=FUZZY` y `searchMode=hybrid` ⇒ `422 SLHD_RETR_00015` con `EmbeddingPort` sin invocar; consulta vacía o solo espacios con `HYBRID` ⇒ `SLHD_RETR_00009`; `limit` fuera de rango ⇒ `422`; filtros fuera de lista blanca ⇒ `SLHD_RETR_00014`; combinación válida sin coincidencias ⇒ `200` con `results: []` _(Implementado en `SearchHybridUseCaseTests` y `KnowledgeHybridControllerTests`, no en un archivo `SearchModeValidationTests` separado.)_

### Implementación de US2

- [X] T039 [US2] Añadir `parseSearchMode(String)` a `RETR/application/usecase/MetadataFilterValidator.java` (nulo → `VECTOR`; desconocido → `INVALID_SEARCH_MODE`) y validar modo, consulta, `limit` y filtros **antes** de llamar a `EmbeddingPort` en `SearchChunksUseCase`, `SearchProductsUseCase` y en ambos controladores (dentro de `Mono.defer`) (depende de T034)
- [X] T040 [US2] Ejecutar `./mvnw verify` en `shoplab-retrieval-service/` y confirmar que **todos** los contratos Spring Cloud Contract y pruebas existentes pasan sin modificarse además de T036–T038

**Checkpoint**: US1 y US2 completas: el modo híbrido es seguro, filtrado y retrocompatible en el servicio.

---

## Phase 5: User Story 3 — Usar la búsqueda híbrida en el chat sin degradar la calidad (Priority: P1)

**Goal**: `chat-service` pide el modo híbrido por configuración conservando el contrato SSE; la degradación ante fallo de embeddings funciona; y la evaluación de F2 compara ambos modos (criterio de aceptación de Jira).

**Independent Test**: `retrieval` en modo `vector` y `hybrid` sobre el mismo índice produce CSV comparables con hit rate@k, recall@k y MRR; `POST /api/chat` responde igual con el modo activado y desactivado.

### Tests de US3

- [X] T041 [P] [US3] Crear `RETRT/application/usecase/HybridSearchExecutorDegradationTests.java` con una prueba por fila de la tabla de [research.md](research.md) D-8: fallo/timeout/presupuesto de embeddings con lexemas ⇒ solo léxico y `degraded = true` con `EMBEDDING_FAILURE`/`EMBEDDING_TIMEOUT`/`EMBEDDING_BUDGET`; sin lexemas ⇒ error tipado de embeddings; `EMBEDDING_DIMENSION_MISMATCH` ⇒ no degrada; fallo o timeout de la rama léxica ⇒ solo vectorial con `LEXICAL_*`; fallan ambas ⇒ error tipado, nunca `500`
- [X] T042 [P] [US3] Crear `CHATT/application/usecase/StreamChatHybridTests.java`: con `search-mode=HYBRID` se solicita la búsqueda híbrida con los filtros de intención de LAB-36 y la relajación de un paso también usa el modo; con `VECTOR` el flujo es exactamente el previo (no se envía `searchMode`); `SmallTalk` no llama a recuperación; un seguimiento con memoria (LAB-24) usa la misma consulta resuelta en ambos modos; los umbrales (`0.60`, `0.45` de producto) se evalúan sobre `score` (coseno) y no sobre `fusedScore`; contrato SSE (`sources`, `token`, `done`, `error`) y citas `[n]` sin cambios
- [X] T043 [P] [US3] Crear `CHATT/infrastructure/out/knowledge/HttpKnowledgeSearchClientHybridTests.java` (WireMock): `searchMode=HYBRID` solo se envía con el modo híbrido y la petición con `VECTOR` es la anterior; se leen `degraded`, `vectorCandidates` y `lexicalCandidates`; un hit sin texto se descarta como hoy
- [X] T044 [P] [US3] Crear `CHATT/application/usecase/ContextSelectorDegradedTests.java`: con `degraded = true` se conservan los primeros `topK` sin umbral de coseno; con `degraded = false` se aplica el umbral vigente
- [X] T045 [P] [US3] Crear `EVAL/tests/test_search_mode.py` y actualizar `EVAL/tests/fake_backend.py`: la URL contiene `searchMode=hybrid` solo con `--search-mode hybrid`; el valor por defecto es `vector`; `retrieval_payload` incluye `retrieval_config.search_mode`
- [X] T046 [P] [US3] Crear `EVALST/infrastructure/in/rest/RetrievalConfigSearchModeTests.java` en `shoplab-eval-service`: `retrieval_config.search_mode` (`vector`|`hybrid`) se acepta, se persiste y se devuelve en el detalle; una clave desconocida sigue rechazándose; las ejecuciones anteriores devuelven `null`

### Implementación de US3

- [X] T047 [US3] Completar `RETR/application/usecase/HybridSearchExecutor.java` con la degradación de [research.md](research.md) D-8 (`timeout` por rama, mapeo de errores de embeddings a `DegradationReason`, `EMBEDDING_DIMENSION_MISMATCH` sin degradar, rama léxica sin lexemas = no disponible, ambas ramas caídas ⇒ error tipado vigente), `recordHybridDegraded` y log `WARN` sin texto de consulta; la rama léxica del modo degradado usa `queryVector = null` (depende de T030, hace pasar T041)
- [X] T048 [P] [US3] Añadir `retrieveContext(String question, int limit, RetrievalFilterCriteria filters, SearchMode mode)` → `Mono<RetrievedContext>` a `CHAT/application/port/out/KnowledgeContextPort.java` con implementación por defecto que delega en `retrieve(...)` y devuelve modo `VECTOR`, para que adaptadores y dobles actuales sigan compilando
- [X] T049 [US3] Actualizar `CHAT/infrastructure/out/knowledge/HttpKnowledgeSearchClient.java`: implementar `retrieveContext` pasando `searchMode` a `KnowledgeSearchApi.searchKnowledge` solo si es `HYBRID` y leyendo `degraded`, `vectorCandidates` y `lexicalCandidates` del `KnowledgeSearchResponse` (depende de T010, T048)
- [X] T050 [US3] Actualizar `CHAT/application/usecase/ContextSelector.java` (o la clase que aplica `similarityThreshold`) para conservar los primeros `topK` sin umbral cuando el contexto llega con `degraded = true`; sin cambios en modo no degradado (depende de T048)
- [X] T051 [US3] Actualizar `CHAT/application/usecase/StreamChatUseCase.java`: usar `retrieveContext` con `ragProperties.searchMode()` tanto en la búsqueda inicial como en la relajada de LAB-36, sin alterar `SmallTalk`, memoria ni el contrato SSE; con `VECTOR` el flujo previo permanece idéntico (depende de T049, T050)
- [X] T052 [P] [US3] Implementar en `shoplab-eval-service` el campo opcional `searchMode` (`@JsonProperty("search_mode")`) en `EVALS/infrastructure/in/rest/dto/RetrievalConfigRequest.java` y `EVALS/domain/model/RetrievalConfig.java`, su lectura/escritura en `EVALS/infrastructure/in/rest/util/mapper/EvalRunRequestMapper.java`, `EvalHistoryMapper.java` y `EVALS/infrastructure/out/persistence/JdbcEvalHistoryAdapter.java`, sin migración (depende de T010, hace pasar T046)
- [X] T053 [P] [US3] Implementar `--search-mode {vector,hybrid}` (defecto `vector`) en `EVAL/src/shoplab_eval/__main__.py` (solo comando `retrieval`), pasarlo por `retrieval_run.py` y `search_client.py` (`KnowledgeSearchClient.search(query, limit, search_mode)` añade `searchMode=HYBRID` a la URL solo en modo híbrido) y guardarlo como `retrieval_config.search_mode` en `store_payload.py` (hace pasar T045)
- [X] T054 [P] [US3] Crear `EVAL/golden-lexical.jsonl` con el mismo esquema que `golden.jsonl`: ~25 consultas sensibles a léxico (término literal, sigla, plazo `30 días`, `boleto`, nombre de política) y ~10 parafraseadas de control, cada una con `expected_documents` existentes en `data/kb`; validar con `uv run python -m shoplab_eval validate --golden golden-lexical.jsonl`

### Evidencia de evaluación de US3 (criterio de aceptación de Jira)

- [ ] T055 [US3] VERIFICAR el stack local (`docker compose -f infra/docker-compose.yml up -d --wait`) con `V8` aplicada, `count(chunk) = count(chunk_lexical)` y el catálogo de 32.951 productos indexado; ejecutar `retrieval --search-mode vector` y `retrieval --search-mode hybrid` sobre `golden.jsonl` con el mismo índice (`--save`, `--run-id lab35-vector` / `lab35-hybrid`) (depende de T035, T040, T052, T053)
- [X] T056 [US3] Ejecutar `retrieval --golden golden-lexical.jsonl` en ambos modos y calcular el porcentaje de consultas léxicas con mejor posición y que ninguna paráfrasis de control empeore (SC-002); registrar si la hipótesis del 30 % se confirma (depende de T054, T055)
- [ ] T057 [US3] Ejecutar `quality` con `SHOPLAB_CHAT_RAG_SEARCH_MODE=vector` y `=hybrid` (`--run-id lab35-quality-vector` / `lab35-quality-hybrid`) y compararlas con `compare` (depende de T051, T055)
- [ ] T058 [US3] Completar `HELP/specs/LAB-35-hybrid-search/validation.md` con las tablas hit rate@k, recall@k y MRR (k = 1, 3, 5) de ambos modos, el resultado de SC-001 y SC-002, la comparación de calidad y la decisión sobre el valor por defecto de `hybrid` en `dev`; si SC-001 muestra degradación, dejar `vector` y abrir ajuste con `/loop-spec` (depende de T056, T057)

**Checkpoint**: Criterio de aceptación de Jira cubierto (comparación contra solo vectorial con las métricas de F2) y chat compatible.

---

## Phase 6: User Story 4 — Observabilidad, contratos y pruebas deterministas (Priority: P2)

**Goal**: Métricas, trazas y logs seguros, contratos productor/consumidor verificados y calidad de CI.

**Independent Test**: Las suites de `retrieval-service` y `chat-service` pasan en CI con métricas de cardinalidad acotada, sin texto de consulta en logs o métricas y con cobertura ≥ 80 %.

### Tests de US4

- [X] T059 [P] [US4] Crear `RETRT/infrastructure/out/metrics/MicrometerHybridMetricsTests.java`: nombres y etiquetas de `retrieval.search.hybrid` (`source_type`, `outcome` = `fused`|`degraded_lexical_only`|`degraded_vector_only`), `retrieval.search.hybrid.branch.duration` (`branch`, `source_type`), `retrieval.search.hybrid.contribution` (`vector_only`|`lexical_only`|`both`) y `retrieval.search.hybrid.degraded` (`reason`); ninguna etiqueta contiene la consulta
- [X] T060 [P] [US4] Crear `CHATT/infrastructure/out/metrics/ChatRetrievalMetricsTests.java` y `CHATT/infrastructure/out/tracing/ChatHybridTracingTests.java`: `shoplab.chat.retrieval.search{mode,degraded}` y atributos `retrieval_mode`, `retrieval_degraded`, `retrieval_vector_candidates`, `retrieval_lexical_candidates` solo en modo híbrido, aditivos
- [X] T061 [P] [US4] Crear `RETRT/HybridSearchLogSafetyTests.java` y `CHATT/HybridSearchLogSafetyTests.java`: con una consulta centinela y una ruta degradada, capturar logs y registro de métricas y comprobar que ni la consulta, ni sus lexemas, ni secretos aparecen (SC-007)
- [X] T062 [P] [US4] Ampliar `RETRT/blockhound/BlockHoundDetectionTests.java` con la búsqueda híbrida (ambas ramas por `BlockingCalls`, sin bloquear hilos Netty)

### Implementación de US4

- [X] T063 [P] [US4] Implementar las métricas híbridas en `RETR/infrastructure/out/metrics/MicrometerEmbeddingMetrics.java` y `MicrometerCatalogMetrics.java` con los nombres de `RetrievalConstants.Hybrid` y etiquetas de valores acotados (hace pasar T059)
- [X] T064 [P] [US4] Añadir `recordRetrievalSearch(SearchMode mode, boolean degraded)` a `CHAT/application/port/out/ChatMetricsPort.java` y su implementación en `CHAT/infrastructure/out/metrics/MicrometerChatMetrics.java` (contador `shoplab.chat.retrieval.search`), y llamarlo desde `StreamChatUseCase` (depende de T051)
- [X] T065 [P] [US4] Añadir los atributos `retrieval_mode`, `retrieval_degraded`, `retrieval_vector_candidates`, `retrieval_lexical_candidates` a `CHAT/application/port/out/TurnTrace.java` y `CHAT/infrastructure/out/tracing/LangfuseChatTrace.java`, solo en modo híbrido y de forma aditiva (depende de T051)
- [X] T066 [P] [US4] Crear los cuatro contratos productor Spring Cloud Contract en `RETRTR/contracts/retrieval/`: `shouldReturnHybridKnowledgeResults.yml`, `shouldReturnHybridProductResults.yml`, `shouldReturnDegradedHybridResults.yml` y `shouldRejectUnknownSearchModeWith422.yml` (ver [contracts/http-api.md](contracts/http-api.md) §5) y ampliar `RETRT/infrastructure/in/rest/RetrievalContractBase.java`; los contratos existentes no se tocan
- [ ] T067 [US4] APROBACIÓN Publicar los stubs de `shoplab-retrieval-service` y crear `CHATT/infrastructure/out/knowledge/HttpKnowledgeSearchClientHybridContractTests.java` que verifica `HttpKnowledgeSearchClient` contra esos stubs, incluida la lectura de `degraded` (depende de T049, T066)
- [ ] T068 [US4] Ejecutar `./mvnw verify` en `shoplab-retrieval-service/` y `shoplab-chat-service/` y dejar `0` violaciones de Checkstyle, PMD, ArchUnit y BlockHound, y cobertura JaCoCo de líneas ≥ 80 % en ambos (depende de T059–T067)

**Checkpoint**: Las cuatro historias son funcionales y verificables.

---

## Phase 7: Polish y cierre transversal

**Purpose**: Entornos, documentación, ADR, evidencias HTTP y entrega.

- [X] T069 [P] Exponer `SHOPLAB_CHAT_RAG_SEARCH_MODE` (defecto `vector`) en el servicio `chat-service` de `HELP/infra/docker-compose.yml` y en `shoplab-infra/apps/chat-service/base/configmap.yaml`, sin activar `hybrid` todavía
- [X] T070 [P] Actualizar `HELP/docs/mapa-servicios.md`: la búsqueda híbrida deja de estar "prevista", se corrige la mención a BM25 (es texto completo nativo de PostgreSQL con `ts_rank_cd`, no BM25) y se documenta `searchMode`
- [X] T071 [P] Actualizar `HELP/docs/base-conocimiento.md` con el modo híbrido, sus parámetros y cómo interpretar la comparación de evaluación (FR-022)
- [X] T072 [P] Crear el ADR `HELP/docs/adr/NNNN-busqueda-hibrida-tsvector-rrf.md` con el siguiente número libre (comprobar `docs/adr/README.md`; LAB-36 puede reservar 0037) usando la plantilla de ADR: tabla auxiliar `chunk_lexical` (medición 185 s frente a 0,9 s), configuración `shoplab_fts`, consulta léxica construida en SQL, fusión RRF en la aplicación; enlazar desde `docs/adr/README.md`
- [X] T073 [P] Documentar el modo híbrido, `searchMode`, `shoplab.retrieval.hybrid.*` y la migración `V8` en `shoplab-retrieval-service/README.md`
- [ ] T074 Ejecutar las secciones 2, 3, 4 y 6 de [quickstart.md](quickstart.md) en el stack local, medir la p95 de la búsqueda híbrida con los 32.951 productos (SC-005), comprobar que la p95 en modo `VECTOR` no empeora y que ningún log contiene el texto de las consultas; registrar los resultados en `validation.md` (depende de T068)
- [X] T075 Generar `HELP/specs/LAB-35-hybrid-search/requests.http` (sintaxis IntelliJ HTTP Client) según la regla `http test requests`: un caso por escenario de aceptación de US1–US3 con `### FR-xxx / Scenario "..." — expects <estado>`, límites de regla (`limit`, `searchMode` inválido), secuencias de degradación y `{{baseUrl}}` por defecto `http://localhost:8080`; listar en un bloque "Not covered here" lo no alcanzable por HTTP (depende de T074)
- [X] T076 [P] Ejecutar la skill `new-properties` y entregar el YAML de las propiedades nuevas (`shoplab.retrieval.hybrid.*`, `shoplab.chat.rag.search-mode`) para el config de cada entorno
- [X] T077 Aplicar la lista de verificación previa al commit en cada repo modificado: `mvn test`, `mvn checkstyle:check`, `mvn verify -Dcheckstyle.skip=true` (cobertura), `git status --short` sin archivos temporales y `git diff --staged` solo con cambios de la feature
- [ ] T078 APROBACIÓN Crear commits atómicos con el formato `LAB-35 type(scope): description in english` y abrir un PR por repositorio (`shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service`, `shoplab-eval-service`, `shoplab-eval`, `shoplab-infra`, `shoplab-helpdesk`) con título `type(scope): [LAB-35] description` y la plantilla de PR (usar la skill `commit-and-push`)
- [ ] T079 APROBACIÓN Si `validation.md` confirma SC-001 sin degradación, activar `hybrid` por defecto en `dev` (`shoplab-infra/apps/chat-service/base/configmap.yaml` y `HELP/infra/docker-compose.yml`) en un PR aparte; si no, mantener `vector` y registrar la decisión (depende de T058)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: T001 es una puerta; sin LAB-36/LAB-130 integradas no se avanza.
- **Phase 2 (Foundational)**: depende de Phase 1; **bloquea** todas las historias. T010 (publicar contrato) bloquea las tareas del cliente en `chat-service` (T049) y `eval-service` (T052).
- **US1 (Phase 3)**: depende de Phase 2. Es el MVP.
- **US2 (Phase 4)**: depende de US1 (T034) porque valida el parámetro y los controladores que US1 introduce.
- **US3 (Phase 5)**: la parte de `retrieval` (T047) depende de US1; la de chat (T048–T051) depende de T010 y de US1/US2; la de evaluación (T052–T054) puede ir en paralelo con el chat; la evidencia (T055–T058) depende de US1, US2 y del chat.
- **US4 (Phase 6)**: depende de US1 y US3 (métricas y trazas se enganchan al ejecutor y al caso de uso del chat).
- **Polish (Phase 7)**: depende de las historias deseadas; T079 depende de la evidencia T058.

### User Story Dependencies

- **US1 (P1)**: tras Foundational; sin dependencias de otras historias.
- **US2 (P1)**: tras US1 (mismos controladores y casos de uso).
- **US3 (P1)**: tras US1 y US2; el cliente de chat necesita el contrato publicado (T010).
- **US4 (P2)**: tras US1 y US3.

### Within Each User Story

- Las pruebas se escriben primero y deben fallar antes de implementar.
- Dominio → puertos → adaptadores → casos de uso → controladores/DTO → verificación.

### Parallel Opportunities

- Phase 1: T003, T004, T005, T006.
- Phase 2: T008 con T007; T011–T015 y T019 en paralelo (archivos distintos); T016 en paralelo con ellos; T017 y T018 tras T016.
- US1: T020–T024 (pruebas) en paralelo; T025, T026, T027, T029, T033 en paralelo.
- US3: T041–T046 en paralelo; T052, T053 y T054 en paralelo con la parte de chat.
- US4: T059–T062 y T063–T066 en paralelo.
- Phase 7: T069–T073 y T076 en paralelo.

---

## Parallel Example: User Story 1

```text
# Pruebas de US1 en paralelo (archivos distintos):
T020 ReciprocalRankFusionTests            → shoplab-retrieval-service/.../domain/service/
T021 HybridCorpusFixtures                 → shoplab-retrieval-service/.../support/
T022 JdbcLexicalSearchAdapterIntegrationTests
T023 HybridSearchExecutorTests
T024 KnowledgeHybridControllerTests

# Piezas independientes de implementación:
T025 ReciprocalRankFusion   T026 FusedHit + HybridSearchOutcome   T027 LexicalSearchPort
T029 métricas por defecto   T033 DTO y mapeadores
```

---

## Implementation Strategy

### MVP First (US1 + US2 en `retrieval-service`)

1. Completar Phase 1 (con la puerta T001) y Phase 2.
2. Completar US1 y validar: `searchMode=HYBRID` fusiona ramas de forma determinista.
3. Completar US2 y validar: filtros, aislamiento y retrocompatibilidad.
4. **Detenerse y validar**: el modo es usable y seguro vía API, sin tocar `chat-service`.

### Incremental Delivery

1. Foundational → contrato y `V8` listos (la migración es aditiva y desplegable sola).
2. US1 + US2 → `retrieval-service` desplegable con el modo opcional (sin consumidores todavía).
3. US3 → chat con el modo por configuración (`vector` por defecto) y **evidencia de evaluación**: aquí queda cubierto el tercer criterio de aceptación de Jira.
4. US4 → observabilidad y contratos productor/consumidor.
5. Polish → documentación, ADR, `requests.http` y PRs; activación en `dev` solo con la evidencia.

> **Nota**: US1 y US2 por sí solas no cumplen el criterio de aceptación "comparada contra solo vectorial con las métricas de F2"; ese criterio se cierra con T055–T058 en US3.
