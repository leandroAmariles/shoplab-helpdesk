# Implementation Plan: LAB-36 Filtros por metadatos según la intención

**Branch**: `feature/LAB-36-intent-metadata-filters` | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-36-intent-metadata-filters/spec.md`

## Summary

Introducir la clasificación de intención (`POLICY`, `PRODUCT`, `ORDER`) en `shoplab-chat-service` detrás del puerto hexagonal `IntentClassifierPort` (inicialmente mediante un clasificador determinista bilingüe `es`/`pt` con extracción segura de pistas de filtro y preparado para conectarse a `ml-service` en `LAB-121`), y habilitar el filtrado por metadatos JSONB en el `VectorStore` de `shoplab-retrieval-service` (`source_type`, `topics`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`) usando los índices HNSW parciales, `hnsw.iterative_scan = relaxed_order` e índice GIN existentes desde LAB-19 y LAB-34 sin reindexar los 32.951 productos de Olist.

Las decisiones arquitectónicas detalladas viven en [research.md](./research.md), el esquema SQL y modelos de dominio en [data-model.md](./data-model.md), los contratos HTTP/puerto/observabilidad en [contracts/](./contracts/) y la validación paso a paso en [quickstart.md](./quickstart.md).

## Technical Context

**Language/Version**: Java 21 y SQL PostgreSQL 16 (`shoplab-retrieval-service`, `shoplab-chat-service`); YAML / OpenAPI 3.1 (`shoplab-contracts`)

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux reactivo + JDBC vía `BlockingCalls`), Spring AI 2.0.2 (`EmbeddingModel` y `ChatClient` vía LiteLLM), Flyway, Micrometer Prometheus, OpenTelemetry / Langfuse OTLP, Spring Cloud Contract 5.0.3, `shoplab-contracts` (`@HttpExchange` sobre `WebClient`), MapStruct

**Storage**: PostgreSQL 16 + `pgvector:0.8.7` en la base `retrieval` (migración aditiva `V7__chunk_metadata_filter_indexes.sql`); sin cambios de esquema en la base `chat`

**Testing**: JUnit 5, Mockito, Reactor `StepVerifier`, Testcontainers (`pgvector/pgvector:0.8.7-pg16`), WireMock, Spring Cloud Contract (productor en `retrieval-service`, consumidor en `chat-service`), BlockHound, ArchUnit, Checkstyle, PMD, JaCoCo ≥ 80 %; validación E2E y no regresión F2 con `shoplab-eval`

**Target Platform**: Docker Compose local multi-repo (`LAB-110`); Kubernetes (`shoplab-dev`) vía Argo CD en `dev`

**Project Type**: Microservicios web reactivos (`shoplab-retrieval-service` y `shoplab-chat-service`) con actualización de contrato en `shoplab-contracts` y configuración/documentación en `shoplab-infra` y `shoplab-helpdesk`

**Performance Goals**:
- Búsqueda vectorial filtrada (`GET /api/knowledge/search` y `GET /api/knowledge/products/search`): p95 < 2 s (SC-006, sin contar arranque en frío del modelo de embeddings).
- Clasificación de intención determinista en `chat-service`: < 50 ms p95 en CPU, sin llamadas de red ni bloqueo en hilos Netty.

**Constraints**:
- Cero reindexación del catálogo de 32.951 productos de LAB-34; compatibilidad del 100 % hacia atrás cuando no se envían filtros.
- Validación estricta por lista blanca en `retrieval-service` (`422 SLHD_RETR_00014`) antes de invocar `EmbeddingPort`; cero SQL dinámico no parametrizado.
- Precedencia estricta de `SmallTalk` (LAB-114); degradación controlada sin `500` ante fallo o baja confianza del clasificador; cero texto de mensajes o secretos en logs y métricas; líneas ≤ 121 caracteres; sin cambios en `shoplab-gateway` ni `shoplab-frontend`.

**Scale/Scope**: ~33.150 chunks en `retrieval.chunk` (~200 `KNOWLEDGE` + 32.951 `PRODUCT`); cambios acotados en `shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service`, `shoplab-infra` (opcional config) y `shoplab-helpdesk`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Antes de Fase 0 | Tras Fase 1 | Cómo se cumple |
|---|---|---|---|
| I. Monolito modular primero | PASS | PASS | Enmendado por ADR-0031 y LAB-130 (monolito retirado). Cada servicio respeta su frontera: `chat-service` clasifica y enruta consumiendo únicamente el contrato HTTP de `retrieval-service` (`shoplab-contracts`), sin compartir tablas ni librerías de dominio. |
| II. Hexagonal y pureza de dominio | PASS | PASS | `IntentClassifierPort`, `KnowledgeContextPort` y `MetadataFilterValidator` separan el dominio puro (`QueryIntent`, `IntentClassification`, `MetadataFilterCriteria`) de adaptadores HTTP, JDBC y Micrometer/OTLP. |
| III. Identificadores en inglés, errores tipados | PASS | PASS | Identificadores, enums, columnas, propiedades y parámetros en inglés. Nuevo código `SLHD_RETR_00014` en `ResponseCodeEnum` de `retrieval-service`, traducido únicamente en `GlobalExceptionHandler` propagando `X-Request-Id`. |
| IV. Pruebas primero y cobertura ≥ 80 % | PASS | PASS | Suite determinista en CI sin Ollama real: unitarias, Testcontainers `pgvector` (con `EXPLAIN`, `V7` y precios nulos), WireMock, contratos Spring Cloud Contract productor/consumidor, Checkstyle, PMD, ArchUnit, BlockHound y JaCoCo ≥ 80 %. |
| V. RAG guiado por evaluación | PASS | PASS | Se garantiza 0 % degradación en `shoplab-eval` (F2) mediante compatibilidad exacta sin filtros, umbral separado para `PRODUCT` (`0.45`), relajación dentro del mismo `sourceType` e índices HNSW parciales + `iterative_scan`. |
| VI. Observabilidad y manejo seguro de IA | PASS | PASS | Métricas Micrometer de cardinalidad acotada, trazas Langfuse OTLP aditivas (`intent`, `intent_confidence`, `intent_classifier`, `intent_fallback`, `filter_*`) y `SecureLogger` sin texto de usuario ni secretos. |
| VII. Simplicidad y decisiones documentadas | PASS | PASS | Clasificador determinista inicial detrás de puerto intercambiable para `LAB-121`, extensión aditiva de `/api/knowledge/search` (sin tocar gateway ni frontend) y migración `V7` ligera sin reindexar; decisiones en `research.md`. |

Sin violaciones que justificar.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-36-intent-metadata-filters/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── intent-classifier-port.md
│   └── configuration-observability.md
├── checklists/
│   └── requirements.md
└── tasks.md             # lo genera /speckit-tasks
```

### Source Code (por repositorio)

```text
shoplab-contracts/
└── openapi/retrieval/v1/retrieval-api.yaml        # + parámetros de filtro en /api/knowledge/search y /api/knowledge/products/search

shoplab-retrieval-service/
├── src/main/java/com/shoplab/retrieval/
│   ├── domain/
│   │   ├── model/
│   │   │   ├── KnowledgeTopic.java                # NUEVO (SHIPPING, RETURNS, WARRANTY, PAYMENTS, PRIVACY)
│   │   │   ├── KnowledgeDocumentType.java         # NUEVO (POLICY, FAQ)
│   │   │   ├── MetadataFilterCriteria.java        # NUEVO
│   │   │   ├── FilteredSearchQuery.java           # NUEVO
│   │   │   └── FilteredChunkResult.java           # NUEVO
│   │   └── service/ (o application/usecase/)
│   │       ├── MetadataFilterValidator.java       # NUEVO: validación estricta por lista blanca
│   │       ├── SearchChunksUseCase.java           # AJUSTE: acepta MetadataFilterCriteria
│   │       └── SearchProductsUseCase.java         # AJUSTE: delega filtros de producto validados
│   ├── application/port/
│   │   ├── in/
│   │   │   ├── SearchChunksServicePort.java       # AJUSTE: sobrecarga / parámetro de filtro
│   │   │   └── SearchProductsServicePort.java     # AJUSTE: parámetro de filtro de producto
│   │   └── out/
│   │       ├── KnowledgeBasePort.java             # AJUSTE: búsqueda vectorial filtrada
│   │       └── RetrievalMetricsPort.java          # AJUSTE: métricas de búsqueda filtrada y errores de validación
│   ├── infrastructure/
│   │   ├── in/rest/
│   │   │   ├── KnowledgeController.java           # AJUSTE: binding de parámetros de filtro en /api/knowledge/search
│   │   │   ├── CatalogSearchController.java       # AJUSTE: binding de filtros en /api/knowledge/products/search
│   │   │   ├── handler/GlobalExceptionHandler.java # AJUSTE: traducción de mismatch/conversión a SLHD_RETR_00014
│   │   │   └── mapper/RetrievalRestMapper.java    # AJUSTE (MapStruct)
│   │   └── out/
│   │       ├── persistence/
│   │       │   └── JdbcKnowledgeBaseAdapter.java  # AJUSTE: consulta parametrizada + iterative_scan + título legible PRODUCT
│   │       └── metrics/MicrometerRetrievalMetrics.java # AJUSTE: retrieval.search.filtered*
│   ├── config/RetrievalFilterProperties.java      # NUEVO (@ConfigurationProperties)
│   └── shared/exception/ResponseCodeEnum.java     # + SLHD_RETR_00014 (INVALID_METADATA_FILTER, 422)
├── src/main/resources/
│   ├── application.yml                            # + shoplab.retrieval.filters.*
│   └── db/migration/retrieval/
│       └── V7__chunk_metadata_filter_indexes.sql  # NUEVO: índices B-tree parciales sobre chunk.metadata
└── src/test/
    ├── java/com/shoplab/retrieval/
    │   ├── application/usecase/MetadataFilterValidatorTests.java
    │   ├── infrastructure/in/rest/KnowledgeFilterControllerTests.java
    │   └── infrastructure/out/persistence/JdbcFilteredVectorStoreIntegrationTests.java # Testcontainers + EXPLAIN + nulos
    └── resources/contracts/retrieval/             # Contratos SCC productor para búsqueda filtrada y 422

shoplab-chat-service/
├── src/main/java/com/shoplab/chat/
│   ├── domain/model/
│   │   ├── QueryIntent.java                       # NUEVO (POLICY, PRODUCT, ORDER)
│   │   ├── IntentFallbackReason.java              # NUEVO (NONE, LOW_CONFIDENCE, ERROR, TIMEOUT, DISABLED)
│   │   ├── IntentFilterHints.java                 # NUEVO
│   │   ├── IntentClassificationRequest.java       # NUEVO
│   │   ├── IntentClassification.java              # NUEVO
│   │   └── RetrievalFilterCriteria.java           # NUEVO
│   ├── application/
│   │   ├── port/out/
│   │   │   ├── IntentClassifierPort.java          # NUEVO (intercambiable en LAB-121)
│   │   │   ├── KnowledgeContextPort.java          # AJUSTE: retrieve(String query, int limit, RetrievalFilterCriteria filters)
│   │   │   ├── ChatMetricsPort.java               # AJUSTE: recordIntentClassification / recordFilterRelaxation
│   │   │   └── TurnTrace.java                     # AJUSTE: atributos aditivos de intención y filtros
│   │   └── usecase/
│   │       ├── IntentFilterMapper.java            # NUEVO: mapeo intención -> RetrievalFilterCriteria + relajación
│   │       ├── ConversationHistory.java           # AJUSTE: detección de cambio de intención y seguimiento breve
│   │       └── StreamChatUseCase.java             # AJUSTE: SmallTalk -> IntentClassifierPort -> recuperación filtrada
│   ├── infrastructure/out/
│   │   ├── intent/
│   │   │   └── RuleBasedIntentClassifier.java     # NUEVO: clasificador determinista bilingüe (es/pt) + extracción de pistas
│   │   ├── knowledge/
│   │   │   └── HttpKnowledgeContextAdapter.java   # AJUSTE: envía filtros en KnowledgeSearchApi + sección legible PRODUCT
│   │   ├── metrics/MicrometerChatMetrics.java     # AJUSTE: shoplab.chat.intent.*
│   │   └── tracing/LangfuseChatTrace.java         # AJUSTE: atributos OTLP intent_* y filter_*
│   └── config/
│       ├── IntentRoutingProperties.java           # NUEVO (@ConfigurationProperties)
│       └── ChatConfig.java                        # Registro de beans de intención
├── src/main/resources/application.yml             # + shoplab.chat.intent-routing.*
└── src/test/java/com/shoplab/chat/
    ├── application/usecase/
    │   ├── IntentFilterMapperTests.java
    │   ├── StreamChatIntentRoutingTests.java      # POLICY, PRODUCT, ORDER, relajación, fallback, multi-turno, toggle
    │   └── ConversationHistoryIntentTests.java
    ├── infrastructure/out/intent/RuleBasedIntentClassifierTests.java
    ├── infrastructure/out/knowledge/
    │   ├── HttpKnowledgeContextAdapterFilterTests.java # WireMock
    │   └── RetrievalFilterContractConsumerTests.java   # Stubs SCC de retrieval-service
    └── ChatIntentMetricsTracingTests.java

shoplab-infra/
└── apps/chat-service/base/configmap.yaml          # Opcional: SHOPLAB_CHAT_INTENT_ROUTING_ENABLED=true

shoplab-helpdesk/
├── infra/docker-compose.yml                       # Opcional: SHOPLAB_CHAT_INTENT_ROUTING_ENABLED en chat-service
└── specs/LAB-36-intent-metadata-filters/          # Artefactos spec-kit + requests.http al cierre de implementación
```

**Structure Decision**: Se mantiene la arquitectura multi-repo (ADR-0031) y hexagonal (Constitución II) sin crear servicios nuevos ni tocar `shoplab-gateway` ni `shoplab-frontend`. `shoplab-contracts` centraliza la ampliación retrocompatible de OpenAPI; `shoplab-retrieval-service` concentra toda validación y ejecución SQL parametrizada sobre el `VectorStore`; `shoplab-chat-service` orquesta la clasificación detrás de `IntentClassifierPort`, el mapeo de filtros, la relajación de un paso y las métricas/trazas listas para `LAB-121`.

## Fases de entrega

| Fase | Contenido | Repos | Historia | Puerta para seguir |
|---|---|---|---|---|
| **A. Contratos** | Ampliar `openapi/retrieval/v1/retrieval-api.yaml` con parámetros opcionales de filtro en `/api/knowledge/search` y `/api/knowledge/products/search`, y regenerar `KnowledgeSearchApi` | `shoplab-contracts` | US2, US3, US4 | Build de `shoplab-contracts` verde; artefacto publicado y deserializando en Boot 4 |
| **B. Filtrado en `VectorStore`** | Migración `V7`, `MetadataFilterCriteria`, `MetadataFilterValidator`, `SLHD_RETR_00014`, consulta SQL parametrizada con `hnsw.iterative_scan` y manejo nulo-seguro de `reference_price`, métricas y contratos Spring Cloud Contract productor | `shoplab-retrieval-service` | US2, US4 | `./mvnw verify` verde (Testcontainers `pgvector` + `EXPLAIN`, Checkstyle, PMD, ArchUnit, BlockHound, JaCoCo ≥ 80 %); stubs publicados |
| **C. Clasificador y enrutado** | `QueryIntent`, `IntentClassifierPort`, `RuleBasedIntentClassifier`, `IntentFilterMapper`, integración en `StreamChatUseCase` y `ConversationHistory`, `HttpKnowledgeContextAdapter` consumidor, métricas Micrometer y atributos Langfuse | `shoplab-chat-service` | US1, US3, US4 | `./mvnw verify` verde (clasificador, relajación, fallback, multi-turno, WireMock, consumidor SCC, Checkstyle, PMD, ArchUnit, JaCoCo ≥ 80 %) |
| **D. Entornos, E2E y no regresión** | Variables opcionales en compose/`shoplab-infra`, validación E2E con `POLICY`/`PRODUCT`/`ORDER` sobre los 32.951 productos y `bge-m3`, verificación F2 con `shoplab-eval`, generación de `requests.http` (y ADR-0037 si se consolida patrón) | `shoplab-infra`, `shoplab-helpdesk` | US1–US4 | SC-001 a SC-007 verificados; `shoplab-eval` sin regresión frente al baseline F2 |

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| **Sobre-filtrado o relajación errónea entre políticas y catálogo** | Responder con políticas cuando se buscaba un producto o mezclar productos en preguntas de pedidos | La relajación ocurre a lo sumo 1 vez **dentro del mismo `sourceType`**; `PRODUCT` nunca relaja hacia `KNOWLEDGE` y `ORDER` nunca consulta `PRODUCT`. |
| **Puntuación de similitud en chunks sintéticos `PRODUCT` frente al umbral `0.60` de F2** | Consultas válidas de catálogo quedarían descartadas por el umbral calibrado para documentos largos | Propiedad dedicada `product-similarity-threshold` (`0.45` por defecto), independiente de `shoplab.chat.rag.similarity-threshold` (`0.60`), validada en Fase D con `"zapatillas para lluvia"`. |
| **Subpoblación de resultados HNSW con filtros selectivos** | Filtros como `maxPrice` + `inStock` devuelven menos de `limit` filas aunque existan | `SET LOCAL hnsw.iterative_scan = relaxed_order` + índices B-tree parciales en `V7`, verificados con `EXPLAIN` y casos selectivos en Testcontainers. |
| **Pegajosidad de intención en conversaciones multi-turno** | Una pregunta inicial de política atrapa un giro posterior hacia búsqueda de productos | Se clasifica primero el turno actual aislado; si cambia la intención respecto al turno anterior, no se antepone la pregunta previa a `searchText`. |
| **Casteo JSONB cuando `reference_price` es nulo en Olist** | Error SQL en tiempo de ejecución al evaluar `(metadata->>'reference_price')::numeric` | Guardas explícitas `metadata ? 'reference_price' AND jsonb_typeof(metadata->'reference_price') = 'number'` tanto en consulta como en índice parcial `V7`. |
| **Deriva de contrato entre LAB-36 y `LAB-121` (`ml-service`)** | Retrabajo en `StreamChatUseCase` al conectar el modelo de scikit-learn | `IntentClassifierPort` reactivo y `IntentClassification` ya modelan confianza, origen, respaldo y pistas opcionales; `LAB-121` solo añade un nuevo adaptador HTTP. |

## Complexity Tracking

Sin violaciones a la Constitución que justificar. La migración aditiva `V7` (índices B-tree parciales sin tocar vectores) y el puerto `IntentClassifierPort` son la solución mínima necesaria para garantizar consultas selectivas rápidas en `pgvector` y desacoplar `LAB-121`.
