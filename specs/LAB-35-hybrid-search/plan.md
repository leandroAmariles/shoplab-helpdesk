# Implementation Plan: LAB-35 Búsqueda híbrida (vectorial + texto completo)

**Branch**: `feature/LAB-35-hybrid-search` | **Date**: 2026-12-02 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-35-hybrid-search/spec.md`

## Summary

Añadir a `shoplab-retrieval-service` un modo de búsqueda **híbrido** opcional (`searchMode=HYBRID`) que ejecuta en
paralelo la búsqueda vectorial vigente y una búsqueda léxica de texto completo, y fusiona ambas listas con **Reciprocal
Rank Fusion** (k = 60, desempate determinista). La rama léxica usa una tabla auxiliar `retrieval.chunk_lexical` con
`tsvector` e índice GIN, mantenida por disparadores y rellenada por la migración `V8` sin reindexar embeddings (medido:
0,9 s frente a 185 s y +170 MB de HNSW si se rellenara una columna de `chunk`). La consulta del usuario se convierte en
una consulta OR de lexemas entrecomillados construida en SQL con el mismo analizador del índice, de modo que nunca se
interpreta como operadores. Si el modelo de embeddings falla, el servicio degrada a solo léxico (y viceversa) sin `500`.

`shoplab-chat-service` pide el modo híbrido por configuración (`SHOPLAB_CHAT_RAG_SEARCH_MODE`, `vector` por defecto) y
conserva el contrato SSE, los umbrales de similitud sobre coseno, la relajación de LAB-36 y la vía `SmallTalk`.
`shoplab-eval` compara ambos modos con las métricas de F2 (hit rate@k, recall@k, MRR) sobre el mismo índice, que es el
criterio de aceptación de Jira, y la activación por defecto en `dev` queda condicionada a esa evidencia.

Las decisiones están en [research.md](./research.md), el esquema y los modelos en [data-model.md](./data-model.md), los
contratos en [contracts/](./contracts/) y la validación paso a paso en [quickstart.md](./quickstart.md).

## Technical Context

**Language/Version**: Java 21 y SQL PostgreSQL 16 (`shoplab-retrieval-service`, `shoplab-chat-service`,
`shoplab-eval-service`); YAML / OpenAPI 3.1 (`shoplab-contracts`); Python 3.12 (`shoplab-eval`)

**Primary Dependencies**: Spring Boot 4.1.x (WebFlux reactivo + JDBC vía `BlockingCalls`), Spring AI 2.0.x
(`EmbeddingModel` vía LiteLLM), Flyway por módulo (`ModuleSchemaMigrator`), Micrometer Prometheus, OpenTelemetry / Langfuse
OTLP, Spring Cloud Contract, `shoplab-contracts` (`@HttpExchange` sobre `WebClient`), MapStruct. Sin dependencias nuevas.

**Storage**: PostgreSQL 16 + `pgvector:0.8.7` en la base `retrieval`: migración aditiva `V8__chunk_full_text_search.sql`
(función `lexical_normalize`, configuración `shoplab_fts`, tabla `chunk_lexical` + GIN + disparadores). Sin cambios en
`chunk`, en sus índices HNSW ni en la base `chat`. El historial de evaluación guarda `search_mode` dentro del JSON
existente `retrieval_config` (sin migración).

**Testing**: JUnit 5, Mockito, Reactor `StepVerifier`, Testcontainers (`pgvector/pgvector:0.8.7-pg16`), WireMock, Spring
Cloud Contract (productor en `retrieval-service`, consumidor en `chat-service`), BlockHound, ArchUnit, Checkstyle, PMD,
JaCoCo ≥ 80 %; `pytest` en `shoplab-eval`; comparación de modos con el dataset golden (120 casos) y un conjunto léxico
curado. Todo determinista, sin Ollama real (`DeterministicEmbeddingPort`).

**Target Platform**: Docker Compose local multi-repo; Kubernetes (`shoplab-dev`) vía Argo CD.

**Project Type**: Microservicios web reactivos (`shoplab-retrieval-service` y `shoplab-chat-service`) con cambios menores
en `shoplab-contracts`, `shoplab-eval-service`, `shoplab-eval`, `shoplab-infra` y `shoplab-helpdesk`.

**Performance Goals**:
- Búsqueda híbrida (`/api/knowledge/search` y `/api/knowledge/products/search`): p95 < 2 s con los 32.951 productos y el
  corpus de políticas indexados, sin contar el arranque en frío del modelo de embeddings (SC-005).
- Modo `VECTOR`: sin empeoramiento de p95 (el camino de código no cambia).

**Constraints**:
- Compatibilidad del 100 % hacia atrás sin `searchMode`: la respuesta es byte a byte la actual y los contratos Spring Cloud
  Contract existentes pasan sin modificarse (SC-004).
- Cero reindexación de embeddings y migración que no interrumpe las lecturas (SC-008, FR-002).
- Consulta parametrizada y sin operadores interpretables (FR-006); validación `422` antes de invocar al modelo de
  embeddings (FR-012); cero texto de consulta o secretos en logs y métricas (SC-007); líneas ≤ 121 caracteres.
- Sin cambios en `shoplab-gateway` ni `shoplab-frontend`; sin motor de búsqueda externo (FR-024).

**Scale/Scope**: ~33.150 chunks (~200 `KNOWLEDGE` + 32.951 `PRODUCT`); cambios acotados en seis repositorios (ver
estructura) y una migración de ~60 líneas SQL.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Antes de Fase 0 | Tras Fase 1 | Cómo se cumple |
|---|---|---|---|
| I. Monolito modular primero | PASS | PASS | Enmendado por ADR-0031 y LAB-130 (monolito retirado). `chat-service` solo consume el contrato HTTP de `retrieval-service`; no comparte tablas ni librerías de dominio. |
| II. Hexagonal y pureza de dominio | PASS | PASS | `ReciprocalRankFusion` y `SearchMode` en dominio puro; `LexicalSearchPort` y `HybridSearchExecutor` separan el caso de uso de JDBC y Micrometer; el acceso al modelo de embeddings sigue detrás de `EmbeddingPort`. Controladores sin lógica: construyen el comando y llaman al puerto de entrada. |
| III. Identificadores en inglés, errores tipados | PASS | PASS | Identificadores, columnas y propiedades en inglés. Nuevo `SLHD_RETR_00015 INVALID_SEARCH_MODE` en `ResponseCodeEnum`, traducido solo en `GlobalExceptionHandler`. |
| IV. Pruebas primero y cobertura ≥ 80 % | PASS | PASS | Unitarias (RRF, ejecutor, degradación), Testcontainers `pgvector` (V8, GIN con `EXPLAIN`, filtros, aislamiento, inyección), WireMock, contratos productor/consumidor, ArchUnit, BlockHound, JaCoCo ≥ 80 %. Todo sin Ollama real. |
| V. RAG guiado por evaluación | PASS | PASS | Comparación de ambos modos con las métricas de F2 sobre el mismo índice (SC-001), conjunto léxico curado (SC-002) y evaluación de calidad del chat; el modo híbrido no se activa por defecto sin esa evidencia (FR-017). Las respuestas conservan las citas `[n]`. |
| VI. Observabilidad y manejo seguro de IA | PASS | PASS | Métricas Micrometer de cardinalidad acotada por modo, rama y causa; atributos Langfuse aditivos; logs estructurados con `X-Request-Id` y sin texto de consulta ni lexemas. |
| VII. Simplicidad y decisiones documentadas | PASS | PASS (con 2 decisiones justificadas) | Sin dependencias ni servicios nuevos. Dos decisiones se apartan del camino más corto y se justifican en Complexity Tracking; ambas se registran en un ADR (ADR-0002 ya prevé `tsvector`/GIN y "búsqueda híbrida con SQL"). |

**Verificación del texto de la Constitución**: "hybrid search is resolved in SQL" se cumple porque ambas ramas, todos los
filtros y el índice viven en PostgreSQL; la fusión opera en memoria sobre ≤ 400 filas ya ordenadas (`research.md` D-4).

## Project Structure

### Documentation (this feature)

```text
specs/LAB-35-hybrid-search/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   └── configuration-observability.md
├── checklists/
│   └── requirements.md
├── tasks.md             # lo genera /speckit-tasks
├── validation.md        # evidencia de evaluación, al cerrar la implementación
└── requests.http        # al cerrar la implementación (regla "http test requests")
```

### Source Code (por repositorio)

```text
shoplab-contracts/
└── openapi/
    ├── retrieval/v1/retrieval-api.yaml               # + searchMode, mode/degraded/…/fusedScore/branches, 422 SLHD_RETR_00015
    └── eval/v1/eval-api.yaml                         # + search_mode opcional en retrieval_config

shoplab-retrieval-service/
├── src/main/java/com/shoplab/retrieval/
│   ├── domain/
│   │   ├── model/
│   │   │   ├── RankFusionSettings.java               # NUEVO
│   │   │   ├── FusedHit.java                         # NUEVO
│   │   │   ├── HybridSearchOutcome.java              # NUEVO
│   │   │   ├── constants/RetrievalConstants.java     # AJUSTE: métricas, k, candidatos
│   │   │   └── enums/{SearchMode,RetrievalBranch,DegradationReason}.java   # NUEVOS
│   │   └── service/ReciprocalRankFusion.java         # NUEVO: función pura
│   ├── application/
│   │   ├── port/in/{SearchChunksServicePort,SearchProductsServicePort}.java  # AJUSTE: parámetro de modo
│   │   ├── port/out/
│   │   │   ├── LexicalSearchPort.java                # NUEVO
│   │   │   └── {EmbeddingMetricsPort,CatalogMetricsPort}.java   # AJUSTE: métricas híbridas (default vacío)
│   │   └── usecase/
│   │       ├── HybridSearchExecutor.java             # NUEVO: embebe, ejecuta ramas en paralelo, degrada, fusiona
│   │       ├── SearchChunksUseCase.java              # AJUSTE: delega en el ejecutor si mode = HYBRID
│   │       ├── SearchProductsUseCase.java            # AJUSTE: ídem
│   │       └── MetadataFilterValidator.java          # AJUSTE: parseSearchMode
│   ├── infrastructure/
│   │   ├── in/rest/
│   │   │   ├── KnowledgeSearchController.java        # AJUSTE: parámetro searchMode
│   │   │   ├── CatalogSearchController.java          # AJUSTE: ídem
│   │   │   ├── dto/{KnowledgeSearch*,ProductSearch*}.java       # AJUSTE: campos opcionales (NON_NULL)
│   │   │   └── util/mapper/{KnowledgeSearchResponseMapper,CatalogResponseMapper}.java  # AJUSTE
│   │   └── out/
│   │       ├── persistence/
│   │       │   ├── JdbcLexicalSearchAdapter.java     # NUEVO: consulta de dos niveles
│   │       │   ├── ChunkFilterSql.java               # NUEVO: predicados de filtro compartidos (extraídos)
│   │       │   ├── JdbcEmbeddingStoreAdapter.java    # AJUSTE: usa ChunkFilterSql
│   │       │   └── JdbcCatalogChunkStoreAdapter.java # AJUSTE: usa ChunkFilterSql
│   │       └── metrics/{MicrometerEmbeddingMetrics,MicrometerCatalogMetrics}.java  # AJUSTE
│   ├── config/RetrievalHybridProperties.java         # NUEVO (@ConfigurationProperties)
│   └── shared/exception/ResponseCodeEnum.java        # + SLHD_RETR_00015
├── src/main/resources/
│   ├── application.yml                               # + shoplab.retrieval.hybrid.*
│   └── db/migration/retrieval/V8__chunk_full_text_search.sql   # NUEVO
├── README.md                                         # AJUSTE: modo híbrido
└── src/test/
    ├── java/com/shoplab/retrieval/
    │   ├── domain/service/ReciprocalRankFusionTests.java
    │   ├── application/usecase/HybridSearchExecutorTests.java        # incluye cada fila de degradación
    │   ├── infrastructure/in/rest/KnowledgeHybridControllerTests.java
    │   ├── infrastructure/out/persistence/JdbcLexicalSearchAdapterIntegrationTests.java  # Testcontainers + EXPLAIN
    │   └── schema/RetrievalSchemaV8IntegrationTests.java             # relleno, disparadores, GIN, sin spanish.stop
    └── resources/contracts/retrieval/                # 4 contratos SCC nuevos (ver contracts/http-api.md §5)

shoplab-chat-service/
├── src/main/java/com/shoplab/chat/
│   ├── domain/model/{RetrievedContext.java,enums/SearchMode.java}    # NUEVOS
│   ├── application/
│   │   ├── port/out/{KnowledgeContextPort,ChatMetricsPort,TurnTrace}.java   # AJUSTE
│   │   └── usecase/{StreamChatUseCase,ContextSelector}.java          # AJUSTE: modo, degradado sin umbral
│   ├── infrastructure/out/
│   │   ├── knowledge/HttpKnowledgeSearchClient.java                  # AJUSTE: searchMode, degraded
│   │   ├── metrics/MicrometerChatMetrics.java                        # AJUSTE
│   │   └── tracing/LangfuseChatTrace.java                            # AJUSTE: atributos retrieval_*
│   └── config/RagProperties.java                                     # AJUSTE: searchMode
├── src/main/resources/application.yml                                # + shoplab.chat.rag.search-mode
└── src/test/java/com/shoplab/chat/
    ├── application/usecase/StreamChatHybridTests.java                # modo, relajación, degradado, SmallTalk, toggle
    └── infrastructure/out/knowledge/HttpKnowledgeSearchClientHybridTests.java   # WireMock + stubs SCC

shoplab-eval-service/
└── src/main/java/com/shoplab/eval/
    ├── domain/model/RetrievalConfig.java                             # AJUSTE: searchMode opcional
    └── infrastructure/{in/rest/dto/RetrievalConfigRequest.java,
                        in/rest/util/mapper/{EvalRunRequestMapper,EvalHistoryMapper}.java,
                        out/persistence/JdbcEvalHistoryAdapter.java}  # AJUSTE

shoplab-eval/
├── golden-lexical.jsonl                                              # NUEVO: conjunto léxico curado + control
└── src/shoplab_eval/{search_client.py,retrieval_run.py,store_payload.py,__main__.py}   # AJUSTE: --search-mode

shoplab-infra/
└── apps/chat-service/base/configmap.yaml             # SHOPLAB_CHAT_RAG_SEARCH_MODE (por defecto vector; hybrid tras la evidencia)

shoplab-helpdesk/
├── infra/docker-compose.yml                          # SHOPLAB_CHAT_RAG_SEARCH_MODE en chat-service
├── docs/{mapa-servicios.md,base-conocimiento.md}     # la búsqueda híbrida deja de estar "prevista"; se corrige "BM25"
├── docs/adr/00NN-busqueda-hibrida-tsvector-rrf.md    # NUEVO (número libre al integrar)
└── specs/LAB-35-hybrid-search/                       # artefactos spec-kit, validation.md y requests.http
```

**Structure Decision**: Se mantiene la arquitectura multi-repo (ADR-0031) y hexagonal (Constitución II) sin servicios
nuevos ni cambios en `shoplab-gateway` o `shoplab-frontend`. Toda la lógica nueva de recuperación vive en
`shoplab-retrieval-service`; `chat-service` solo elige el modo y respeta su contrato; los cambios en
`shoplab-contracts`, `shoplab-eval-service` y `shoplab-eval` son aditivos y mínimos.

## Fases de entrega

| Fase | Contenido | Repos | Historia | Puerta para seguir |
|---|---|---|---|---|
| **0. Prerrequisito** | Integrar LAB-36 (filtros por metadatos) y LAB-130 en `main`; crear las ramas de LAB-35 desde ahí | todos | — | `main` con `V7`, `MetadataFilterCriteria` y `eval-service` extraído |
| **A. Contratos** | `searchMode` y campos aditivos en `retrieval-api.yaml`; `search_mode` opcional en `eval-api.yaml`; regenerar clientes | `shoplab-contracts` | US2, US4 | `./mvnw verify` y `check-openapi-compatibility.sh` sin cambios incompatibles; artefacto publicado |
| **B. Núcleo de recuperación** | `V8`; `ReciprocalRankFusion`; `JdbcLexicalSearchAdapter` y `ChunkFilterSql`; `HybridSearchExecutor` con degradación; `SearchMode` en controladores y DTO; `SLHD_RETR_00015`; métricas; 4 contratos SCC productor | `shoplab-retrieval-service` | US1, US2, US4 | `./mvnw verify` verde (V8 con datos de V7, GIN en `EXPLAIN`, filtros, aislamiento, degradación, contratos existentes sin tocar, Checkstyle, PMD, ArchUnit, BlockHound, JaCoCo ≥ 80 %); stubs publicados |
| **C. Chat** | `SearchMode` y `RetrievedContext`; `search-mode` en `RagProperties`; cliente HTTP, `ContextSelector` degradado, métricas y trazas | `shoplab-chat-service` | US3, US4 | `./mvnw verify` verde (modo `vector` idéntico al previo, `hybrid`, relajación, degradado, consumidor SCC, JaCoCo ≥ 80 %) |
| **D. Evaluación** | `--search-mode`, `search_mode` en el historial, `golden-lexical.jsonl`; ejecutar `retrieval` en ambos modos (golden y léxico) y `quality` en ambos modos; `validation.md` | `shoplab-eval`, `shoplab-eval-service` | US3 | SC-001 y SC-002 cumplidos y calidad sin degradación; si no, el modo queda en `vector` y se abre ajuste vía `/loop-spec` |
| **E. Entornos y cierre** | Variable en compose/`shoplab-infra`; E2E de `quickstart.md`; medición de p95 (SC-005); docs, ADR y `requests.http` | `shoplab-infra`, `shoplab-helpdesk` | US1–US4 | SC-001 a SC-008 verificados; `hybrid` activado por defecto en `dev` solo con la evidencia de la fase D |

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| **LAB-36 y LAB-130 aún no integradas** (los repos están en sus ramas) | LAB-35 depende de `MetadataFilterCriteria`, `V7` y el contrato filtrado; conflictos al rebasar | Fase 0 como puerta explícita; las ramas de LAB-35 se crean tras la integración; el cambio en `eval-service` es un campo opcional. |
| **Ruido léxico en el catálogo**: el texto de cada producto repite "producto, categoría, precio, stock…" | Una consulta con "stock" o "precio" casaría con los 32.951 productos y desordenaría RRF | Términos ignorados configurables para `PRODUCT` (`research.md` D-5); `inStock`/`minPrice`/`maxPrice` ya cubren esa intención por metadatos; prueba de integración con consulta "stock precio". |
| **Sin stemming**: `devolución` no casa con `devoluciones` | La rama léxica pierde variantes morfológicas | La rama vectorial las cubre (US1, escenario 2); SC-001/SC-002 miden el efecto neto; si faltara, se evalúa un paso posterior (fuera de LAB-35). |
| **Umbral de coseno descarta hits solo léxicos** en el chat | Se pierde parte del beneficio de la rama léxica aunque la recuperación mida bien | La medición LAB-28 mide antes del umbral y no lo vería: la puerta D incluye `quality` de extremo a extremo en ambos modos; si hiciera falta, un umbral propio del modo híbrido vía `/loop-spec`. |
| **Dos conexiones JDBC por petición híbrida** | Contención del pool (10 por defecto) bajo carga | Tiempo máximo por rama; escala del proyecto holgada; la prueba de latencia de la fase E lo comprueba antes de activar `hybrid` por defecto. |
| **Consulta léxica cara sobre términos muy comunes** (miles de filas casan) | p95 > 2 s | Consulta de dos niveles (el coseno solo se calcula para los candidatos), `ts_rank_cd` con normalización de longitud y `EXPLAIN` en las pruebas; términos ignorados del catálogo. |
| **`V8` falla en una imagen sin `spanish.stop`** | `retrieval-service` no arranca | `ModuleSchemaMigrator` aborta nombrando el módulo; prueba específica; la imagen `pgvector` de compose y de Testcontainers lo incluye (verificado). |
| **Hacer `score` anulable rompería el contrato** | Clientes generados fallan | `score` sigue obligatorio con el coseno; en degradado vale `0.0` y `degraded = true` lo señala; documentado en `contracts/http-api.md`. |
| **Hipótesis de SC-002 (30 %) sin respaldo** | Criterio inalcanzable o trivial | Se confirma con el conjunto léxico curado en la fase D antes de declararlo; `research.md` D-5 lo marca como hipótesis. |

## Complexity Tracking

> Decisiones que se apartan de la opción más corta, justificadas (Constitución VII).

| Decisión | Por qué se necesita | Alternativa más simple rechazada porque |
|---|---|---|
| Tabla auxiliar `chunk_lexical` en lugar de una columna `tsvector` en `chunk` | El relleno de una columna sobre 33.151 filas con vector tardó **185 s** y engordó los HNSW de 518 a 688 MB; la tabla auxiliar tardó 0,9 s sin tocar `chunk` (`research.md` D-1) | Incumple FR-002 (la migración reescribiría los vectores y degradaría las búsquedas vigentes) |
| Fusión RRF en la aplicación (dominio puro) con dos consultas en paralelo, en vez de una CTE SQL única | Tiempo máximo, fallo y latencia **por rama**, degradación cuando falla el embedding y prueba unitaria determinista de la fusión (FR-004, FR-013, FR-019, FR-021); las ramas y los filtros siguen en PostgreSQL | Una CTE única no permite degradar ni medir por rama: si una rama falla, falla todo |
