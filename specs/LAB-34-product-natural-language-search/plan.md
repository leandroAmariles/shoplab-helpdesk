# Implementation Plan: LAB-34 Búsqueda de productos en lenguaje natural

**Branch**: `feature/LAB-34-product-natural-language-search` | **Date**: 2026-12-01 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-34-product-natural-language-search/spec.md`

## Summary

Indexar los 32.951 productos del catálogo de Olist dentro de `shoplab-retrieval-service` consumiendo exclusivamente la API HTTP paginada de `shoplab-catalog-service` (`GET /api/catalog/products`, contrato en `shoplab-contracts`), sin acceso directo al esquema ni a la base de datos `catalog` (ADR-0015, ADR-0031), y habilitar la búsqueda semántica de productos en lenguaje natural con `bge-m3` (`vector(1024)`).

El diseño amplía `retrieval.chunk` con la migración aditiva `V6__catalog_product_chunks.sql` (columna `source_type`, `external_id`, `content_hash`, `sync_run_id`, tabla `catalog_sync_run` e índices HNSW parciales para `KNOWLEDGE` y `PRODUCT` junto con `hnsw.iterative_scan`), transforma determinísticamente cada producto en texto legible mediante un diccionario versionado de las 73 categorías de Olist sin ruido hexadecimal del ID, ejecuta la sincronización de forma asíncrona (`202 Accepted`) protegida por el arriendo `indexing_lock` (`name = 'catalog'`), y expone los nuevos endpoints bajo `/api/knowledge/**` para reutilizar `shoplab-gateway` sin cambios. Decisiones técnicas detalladas en [research.md](./research.md) y esquema en [data-model.md](./data-model.md).

## Technical Context

**Language/Version**: Java 21 y SQL PostgreSQL 16 (`shoplab-retrieval-service`); YAML/OpenAPI 3.1 (`shoplab-contracts`)

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux reactivo + JDBC vía `BlockingCalls`), Spring AI 2.0.2 (`EmbeddingModel` hacia LiteLLM/`bge-m3`), Flyway, Micrometer Prometheus, Spring Cloud Contract 5.0.3, `shoplab-contracts` (`@HttpExchange` sobre `WebClient`), Kustomize/Argo CD (`shoplab-infra`)

**Storage**: PostgreSQL 16 + `pgvector:0.8.7` en la base `retrieval` (rol `retrieval`), migración aditiva `V6__catalog_product_chunks.sql`; cero acceso a la base `catalog`

**Testing**: JUnit 5, Mockito, Reactor `StepVerifier`, Testcontainers (`pgvector/pgvector:0.8.7-pg16`), WireMock (`catalog-service` simulado), doble determinista de `EmbeddingPort` (1024 dims), Spring Cloud Contract (productor), BlockHound, ArchUnit, Checkstyle, PMD, JaCoCo ≥ 80 %; validación E2E con `shoplab-eval` (F2)

**Target Platform**: Docker Compose local multi-repo (`LAB-110`); Kubernetes (`shoplab-dev`) vía Argo CD en `dev`

**Project Type**: Microservicio web reactivo (`shoplab-retrieval-service`) con cambios coordinados en 4 repositorios (`shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-infra`, `shoplab-helpdesk`)

**Performance Goals**:
- Búsqueda semántica de productos (`GET /api/knowledge/products/search`): p95 < 2 s (SC-005), sin contar arranque en frío de Ollama.
- Lectura paginada de `catalog-service` (`size = 200`): ≤ 5 s totales en local; cálculo de embeddings por sublotes de `64` renovando el arriendo en cada página.

**Constraints**:
- Soberanía estricta de datos (ADR-0015, ADR-0031): cero consultas SQL o credenciales hacia `catalog`.
- Dimensión fija `vector(1024)` (`bge-m3`); cero bloqueos en hilos Netty (`BlockingCalls`); líneas ≤ 121 caracteres; sin volcado de payloads completos ni secretos en logs.
- Aislamiento total respecto a `GET /api/knowledge/search` (F2) y `GET /api/documents` (LAB-25).

**Scale/Scope**: 32.951 productos en 73 categorías de Olist conviviendo con ~24 documentos (~200 chunks) de políticas y FAQs; sin cambios en `shoplab-gateway` ni `shoplab-ingest`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Antes de Fase 0 | Tras Fase 1 | Cómo se cumple |
|---|---|---|---|
| I. Monolito modular primero | PASS | PASS | Enmendado por ADR-0031 y LAB-130 (monolito retirado). Toda la lógica vive en `shoplab-retrieval-service` consumiendo `shoplab-catalog-service` vía OpenAPI HTTP sin acoplamiento de bases de datos. |
| II. Hexagonal y pureza de dominio | PASS | PASS | Puertos de entrada (`SyncCatalogServicePort`, `GetCatalogSyncStatusServicePort`, `SearchProductsServicePort`) y salida (`CatalogClientPort`, `CatalogChunkStorePort`, `EmbeddingPort`) desacoplan el dominio de HTTP/WebClient, JDBC y Spring AI. |
| III. Identificadores en inglés, errores tipados | PASS | PASS | Clases, métodos, columnas SQL, propiedades y claves JSONB en inglés. Nuevos códigos `SLHD_RETR_00011` y `SLHD_RETR_00012` en `ResponseCodeEnum` traducidos únicamente en `GlobalExceptionHandler`. |
| IV. Pruebas primero y cobertura ≥ 80 % | PASS | PASS | Suite determinista en CI (Mockito + `StepVerifier` + Testcontainers `pgvector` + WireMock + `DeterministicEmbeddingPort` + Spring Cloud Contract) sin Ollama real; umbral JaCoCo ≥ 80 %. |
| V. RAG guiado por evaluación | PASS | PASS | Índices HNSW parciales por `source_type` + `hnsw.iterative_scan = relaxed_order` garantizan 0 % degradación en `GET /api/knowledge/search`; se valida empíricamente con `shoplab-eval` (F2) y la consulta `"zapatillas para lluvia"`. |
| VI. Observabilidad y manejo seguro de IA | PASS | PASS | `X-Request-Id` y `traceparent` propagados a `catalog-service` y preservados en ejecución asíncrona (`deferContextual` + `contextWrite`); métricas `retrieval.catalog.*` y `SecureLogger` sin secretos ni payloads masivos. |
| VII. Simplicidad y decisiones documentadas | PASS | PASS | Reutiliza `retrieval.chunk`, `indexing_lock` y `/api/knowledge/**` (cero cambios en gateway, sin Kafka hasta LAB-57); decisiones registradas en `research.md` (y opcionalmente ADR-0036 al cierre si se consolida como patrón duradero). |

Sin violaciones que justificar.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-34-product-natural-language-search/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   ├── http-api.md
│   ├── catalog-client.md
│   └── configuration.md
├── checklists/
│   └── requirements.md
└── tasks.md             # lo genera /speckit-tasks
```

### Source Code (por repositorio)

```text
shoplab-contracts/
├── openapi/retrieval/v1/retrieval-api.yaml        # + /api/knowledge/products/search, /catalog/sync, /catalog/sync/status
└── generators/java/pom.xml                        # + cliente reactivo @HttpExchange para catalog-api.yaml (GET /api/catalog/products)

shoplab-retrieval-service/
├── src/main/java/com/shoplab/retrieval/
│   ├── domain/
│   │   ├── model/
│   │   │   ├── CatalogProductSnapshot.java        # NUEVO
│   │   │   ├── ProductDimensions.java             # NUEVO
│   │   │   ├── ProductChunkData.java              # NUEVO
│   │   │   ├── CatalogSyncCommand.java            # NUEVO
│   │   │   ├── CatalogSyncSummary.java            # NUEVO
│   │   │   ├── CatalogSyncStatus.java             # NUEVO
│   │   │   ├── ProductSearchResult.java           # NUEVO
│   │   │   ├── constants/RetrievalConstants.java  # + métricas/claves catálogo, lock 'catalog'
│   │   │   └── enums/
│   │   │       ├── ChunkSourceType.java           # NUEVO (KNOWLEDGE, PRODUCT)
│   │   │       └── CatalogSyncState.java          # NUEVO (IDLE, RUNNING, COMPLETED, FAILED)
│   │   └── service/ (o application/usecase/)
│   │       ├── CatalogTextFormatter.java          # NUEVO: texto determinista desde 73 categorías + hash SHA-256
│   │       ├── SyncCatalogUseCase.java            # NUEVO: paginación, lotes, arriendo 'catalog', borrado seguro
│   │       ├── GetCatalogSyncStatusUseCase.java   # NUEVO: lectura + reconciliación de corrida huérfana
│   │       ├── SearchProductsUseCase.java         # NUEVO: validación, embedding de consulta, búsqueda vectorial
│   │       └── SearchChunksUseCase.java           # AJUSTE: aislamiento source_type = 'KNOWLEDGE'
│   ├── application/port/
│   │   ├── in/
│   │   │   ├── SyncCatalogServicePort.java        # NUEVO
│   │   │   ├── GetCatalogSyncStatusServicePort.java # NUEVO
│   │   │   └── SearchProductsServicePort.java     # NUEVO
│   │   └── out/
│   │       ├── CatalogClientPort.java             # NUEVO
│   │       ├── CatalogChunkStorePort.java         # NUEVO
│   │       └── CatalogMetricsPort.java            # NUEVO
│   ├── infrastructure/
│   │   ├── in/rest/
│   │   │   ├── CatalogSearchController.java       # NUEVO: /api/knowledge/products/search y /catalog/sync*
│   │   │   └── mapper/CatalogRestMapper.java      # NUEVO (MapStruct)
│   │   └── out/
│   │       ├── catalog/HttpCatalogClientAdapter.java # NUEVO: @HttpExchange sobre WebClient + X-Request-Id/traceparent
│   │       ├── persistence/
│   │       │   ├── JdbcCatalogChunkStoreAdapter.java # NUEVO: upsert, touch, prune, iterative_scan search
│   │       │   └── JdbcKnowledgeBaseAdapter.java  # AJUSTE: filtrar source_type = 'KNOWLEDGE' en search y listDocuments
│   │       └── metrics/MicrometerCatalogMetrics.java # NUEVO
│   ├── config/
│   │   ├── CatalogProperties.java                 # NUEVO (@ConfigurationProperties)
│   │   └── CatalogConfiguration.java              # NUEVO (WebClient + beans)
│   └── shared/exception/ResponseCodeEnum.java     # + SLHD_RETR_00011, SLHD_RETR_00012
├── src/main/resources/
│   ├── catalog-category-descriptions.yml          # NUEVO: diccionario determinista de las 73 categorías de Olist
│   ├── application.yml                            # + shoplab.retrieval.catalog.*
│   └── db/migration/retrieval/
│       └── V6__catalog_product_chunks.sql         # NUEVO
└── src/test/
    ├── java/com/shoplab/retrieval/
    │   ├── application/usecase/ (SyncCatalogUseCaseTests, SearchProductsUseCaseTests, CatalogTextFormatterTests)
    │   ├── infrastructure/in/rest/CatalogSearchControllerTests.java
    │   ├── infrastructure/out/catalog/HttpCatalogClientAdapterTests.java
    │   ├── infrastructure/out/persistence/JdbcCatalogChunkStoreAdapterTests.java
    │   └── CatalogFlowIntegrationTests.java       # Flujo completo con Testcontainers + WireMock + DeterministicEmbeddingPort
    └── resources/contracts/retrieval/             # Contratos Spring Cloud Contract para los nuevos endpoints

shoplab-infra/
└── apps/retrieval-service/
    ├── base/configmap.yaml                        # + SHOPLAB_RETRIEVAL_CATALOG_BASE_URL
    └── overlays/dev/networkpolicy.yaml            # + egress hacia catalog-service:8080

shoplab-helpdesk/
├── infra/docker-compose.yml                       # + SHOPLAB_RETRIEVAL_CATALOG_BASE_URL en retrieval-service
└── specs/LAB-34-product-natural-language-search/  # Documentación spec-kit y requests.http tras implementar
```

**Structure Decision**: Toda la lógica de indexación de catálogo y búsqueda vectorial pertenece a `shoplab-retrieval-service` (ADR-0017, ADR-0033). `shoplab-contracts` define el contrato HTTP ampliado de `retrieval` y genera el cliente `@HttpExchange` hacia `catalog-service`; `shoplab-infra` y `shoplab-helpdesk` solo propagan la URL de `catalog-service` y el permiso de salida en `NetworkPolicy`. Tanto `shoplab-gateway` (ya enruta `/api/knowledge/**`) como `shoplab-ingest` (sin embeddings) permanecen intactos.

## Fases de entrega

| Fase | Contenido | Repos | Historia | Puerta para seguir |
|---|---|---|---|---|
| **A. Contratos** | Ampliar `retrieval-api.yaml` (`/api/knowledge/products/search`, `/catalog/sync`, `/catalog/sync/status`) y generar cliente `@HttpExchange` para `catalog-api.yaml` | `shoplab-contracts` | US1, US2, US4 | Build de contratos verde; artefacto versionado publicado |
| **B. Esquema, dominio y cliente HTTP** | Migración `V6`, modelos/puertos de dominio, `CatalogTextFormatter` + `catalog-category-descriptions.yml`, `HttpCatalogClientAdapter`, aislamiento de `KNOWLEDGE` en `JdbcKnowledgeBaseAdapter` | `shoplab-retrieval-service` | US1, US3 | Testcontainers `V6` + WireMock + aislamiento de `KNOWLEDGE` en verde |
| **C. Casos de uso, API REST y pruebas** | `SyncCatalogUseCase` (asíncrono con arriendo `'catalog'`), `GetCatalogSyncStatusUseCase`, `SearchProductsUseCase`, `CatalogSearchController`, métricas, errores `SLHD_RETR_*`, contratos Spring Cloud Contract | `shoplab-retrieval-service` | US1, US2, US3, US4 | `./mvnw verify` en verde (Checkstyle, PMD, ArchUnit, BlockHound, JaCoCo ≥ 80 %) |
| **D. Entornos y validación E2E** | Variables en `docker-compose.yml`, ConfigMap y `NetworkPolicy` en `shoplab-infra`; sincronización real de los 32.951 productos, prueba `"zapatillas para lluvia"`, idempotencia y verificación F2 con `shoplab-eval` | `shoplab-infra`, `shoplab-helpdesk` | US1–US4 | SC-001 a SC-007 demostrados; `requests.http` generado en esta carpeta |

## Riesgos y mitigaciones

| Riesgo | Impacto | Mitigación |
|---|---|---|
| **Olist carece de títulos y descripciones de producto** | Consultas como `"zapatillas para lluvia"` podrían obtener baja similitud si solo se indexa el slug técnico (`fashion_calcados`) | `CatalogTextFormatter` normaliza nombres PT/EN y enriquece determinísticamente las 73 categorías mediante `catalog-category-descriptions.yml`, excluyendo el `productId` hexadecimal del texto vectorizado; validado empíricamente con `bge-m3` en Fase D. |
| **Tiempo de cómputo para 32.951 embeddings en CPU** | Una sincronización completa puede tardar decenas de minutos y exceder timeouts HTTP | Ejecución asíncrona (`202 Accepted`) en `Schedulers.boundedElastic()`, sublotes configurables (`64`), consulta de progreso (`catalog_sync_run`), idempotencia por `content_hash` y soporte de `maxProducts` para pruebas rápidas. |
| **Degradación de recall HNSW en consultas de conocimiento (F2)** | Con 32.951 productos y ~200 chunks de conocimiento en la misma tabla, un índice HNSW global devolvería menos candidatos de políticas | Índices HNSW parciales dedicados (`chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx`) + `SET LOCAL hnsw.iterative_scan = relaxed_order`; verificado con `EXPLAIN` en CI y `shoplab-eval retrieval` en E2E. |
| **Límites de tasa o presupuesto en la clave virtual de LiteLLM** | ~515 llamadas consecutivas a embeddings podrían disparar `429` o timeouts | Tamaño de lote configurable (`64`), timeout configurable, reintentos acotados y verificación previa del presupuesto de `retrieval-<entorno>` en `keys.yaml` (actualmente $5.00/día con costo $0 para `bge-m3` local). |
| **Fallo de `catalog-service` a mitad de una sincronización** | Un borrado prematuro eliminaría productos válidos del índice existente | La purga de obsoletos solo se ejecuta cuando `last == true && maxProducts == null && failedCount == 0`; ante cualquier fallo previo, los chunks vigentes permanecen intactos. |
| **Reinicio del pod durante sincronización (`RUNNING` huérfana)** | El estado reportaría `RUNNING` indefinidamente o bloquearía nuevas corridas | El arriendo en `indexing_lock` expira a los 90 s (TTL con reloj de BD) y `GetCatalogSyncStatusUseCase` / `SyncCatalogUseCase` reconcilian corridas `RUNNING` huérfanas a `FAILED` cuando el arriendo está libre. |

## Complexity Tracking

Sin violaciones a la Constitución que justificar. La tabla `catalog_sync_run` y los dos índices HNSW parciales son las incorporaciones mínimas necesarias para soportar ejecución asíncrona observable de 32.951 productos y garantizar la no regresión de F2 (Principio V).
