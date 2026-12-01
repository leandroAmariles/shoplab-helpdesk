---
description: "Task list for LAB-34 natural language product search implementation"
---

# Tasks: LAB-34 Búsqueda de productos en lenguaje natural

**Input**: Design documents from `/specs/LAB-34-product-natural-language-search/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Obligatorias (Constitución IV). Las pruebas se escriben antes o junto con la implementación, deben ser 100 % deterministas en CI sin depender de Ollama real, y mantener cobertura de líneas JaCoCo ≥ 80 %.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes)
- **[USn]**: Historia de usuario de la especificación a la que pertenece la tarea (`US1`–`US4`)
- **VERIFICAR**: Validación previa de supuestos, contratos o precondiciones
- **APROBACIÓN**: Publicación de artefactos externos, releases o apertura/merge de Pull Requests

**Rutas relativas**:
- `SVC`: `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval`
- `SVCT`: `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval`
- Contratos: `shoplab-contracts/`
- Infraestructura GitOps: `shoplab-infra/`
- Documentación y entorno local: `shoplab-helpdesk/`

---

## Phase 1: Setup

**Purpose**: Preparación de ramas entre repositorios y verificación de contratos y esquema previos.

- [x] T001 Crear la rama `feature/LAB-34-product-natural-language-search` desde `origin/main` en `shoplab-contracts/`, `shoplab-retrieval-service/` y `shoplab-infra/`
- [x] T002 [P] VERIFICAR en `shoplab-contracts/openapi/catalog/v1/catalog-api.yaml` los campos exactos devueltos por `GET /api/catalog/products` (`productId`, `categoryName`, `categoryNameEn`, `referencePrice`, `stock`, `weightG`, `dimensions`, `last`)
- [x] T003 [P] VERIFICAR en `shoplab-retrieval-service/` el estado actual de las migraciones `V1`–`V5`, `ResponseCodeEnum` (`SLHD_RETR_00001`–`00010`), `IndexingGuard` (`indexing_lock`) y `JdbcKnowledgeBaseAdapter`
- [x] T004 [P] Inicializar el archivo de evidencias en `specs/LAB-34-product-natural-language-search/validation.md`

---

## Phase 2: Foundational — Contratos, Esquema `V6`, Dominio y Configuración Base

**Purpose**: Contratos OpenAPI/Java, migración `V6`, modelos de dominio, códigos de error y configuración base requeridos antes de implementar cualquier historia de usuario.

**⚠️ CRITICAL**: Ninguna historia de usuario puede comenzar hasta completar esta fase.

- [x] T005 Ampliar `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml` con `GET /api/knowledge/products/search`, `POST /api/knowledge/catalog/sync`, `GET /api/knowledge/catalog/sync/status` y los esquemas `ProductSearchResponse`, `ProductSearchResult` y `CatalogSyncStatusResponse` según [contracts/http-api.md](contracts/http-api.md)
- [x] T006 [P] Añadir en `shoplab-contracts/generators/java/pom.xml` la generación de la interfaz reactiva `@HttpExchange` para `GET /api/catalog/products` de `catalog-api.yaml` (patrón `spring-http-interface` sobre `WebClient`) y verificar compilación bajo Boot 4.1.2
- [ ] T007 APROBACIÓN Publicar nueva versión minor de `shoplab-contracts` y actualizar la dependencia en `shoplab-retrieval-service/pom.xml` (depende de T005, T006) — *instalado localmente como `1.5.0` en `~/.m2/repository` para compilación; publicación remota pendiente de aprobación*
- [x] T008 Crear migración Flyway `shoplab-retrieval-service/src/main/resources/db/migration/retrieval/V6__catalog_product_chunks.sql` (columnas `source_type`, `external_id`, `content_hash`, `sync_run_id`, documento padre `'catalog:olist'`, backfill `metadata.source_type = 'knowledge'`, secuencia `catalog_chunk_index_seq`, índice único parcial `chunk_product_external_id_uidx`, índices HNSW parciales `chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx`, y tabla `catalog_sync_run`) según [data-model.md](data-model.md)
- [x] T009 [P] Crear modelos y enums inmutables de dominio en `SVC/domain/model/` (`CatalogProductSnapshot`, `ProductDimensions`, `ProductChunkData`, `CatalogSyncCommand`, `CatalogSyncSummary`, `CatalogSyncStatus`, `ProductSearchResult`, `ChunkSourceType`, `CatalogSyncState`) y añadir constantes de catálogo (`CATALOG_LOCK_NAME`, métricas `retrieval.catalog.*`) en `SVC/domain/model/constants/RetrievalConstants.java`
- [x] T010 [P] Añadir los códigos `SLHD_RETR_00011` (`502 Bad Gateway`) y `SLHD_RETR_00012` (`409 Conflict`) en `SVC/shared/exception/ResponseCodeEnum.java` y asegurar su mapeo en `GlobalExceptionHandler` *(incluye además `SLHD_RETR_00013` 422 para validación de parámetros de sync)*
- [x] T011 [P] Crear `SVC/config/CatalogProperties.java` (`@ConfigurationProperties("shoplab.retrieval.catalog")` con `@Validated`) y registrar los valores por defecto en `shoplab-retrieval-service/src/main/resources/application.yml` según [contracts/configuration.md](contracts/configuration.md)
- [ ] T012 [P] Escribir test de integración de migración `V6` con Testcontainers (`pgvector/pgvector:0.8.7-pg16`) en `SVCT/schema/RetrievalSchemaV6IntegrationTests.java` verificando columnas, backfill JSONB, unicidad parcial de `external_id`, tabla `catalog_sync_run` e índices HNSW parciales (depende de T008) — *código implementado; pendiente de ejecutar con Docker Desktop*

**Checkpoint**: Contratos publicados, migración `V6` verificada y base de dominio/configuración lista para desarrollar las historias de usuario.

---

## Phase 3: User Story 1 - Indexar el catálogo de Olist en `retrieval-service` desde la API de `catalog-service` (Priority: P1) 🎯 MVP

**Goal**: Recorrer el catálogo paginado de `catalog-service` vía HTTP, generar chunks descriptivos deterministas con metadatos JSONB y embeddings (`bge-m3`), garantizando idempotencia, exclusión mutua por arriendo y preservación del índice ante fallos parciales.

**Independent Test**: Con WireMock sirviendo páginas de `GET /api/catalog/products`, disparar `POST /api/knowledge/catalog/sync` y comprobar que los chunks se persisten en `retrieval.chunk` con vector de 1024 dimensiones, `embedding_model` y metadatos (`source_type`, `product_id`, `category`, `category_en`, `reference_price`, `stock`, `in_stock`), sin ningún acceso SQL al esquema `catalog`.

### Tests for User Story 1 ⚠️

> **NOTE: Escribir estas pruebas PRIMERO y comprobar que fallan antes de implementar.**

- [x] T013 [P] [US1] Escribir pruebas unitarias en `SVCT/domain/service/CatalogTextFormatterTests.java` cubriendo las 73 categorías, exclusión del `productId` hexadecimal del texto vectorizado, `categoryName == null`, `categoryNameEn == null`, `referencePrice == null`, `stock == 0` (`in_stock: false`) y determinismo del SHA-256 `contentHash`
- [x] T014 [P] [US1] Escribir pruebas de integración WireMock en `SVCT/infrastructure/out/catalog/HttpCatalogClientAdapterTests.java` validando paginación determinista, propagación de `X-Request-Id` y `traceparent`, reintentos ante `503`, timeout y traducción a `TechnicalException(SLHD_RETR_00011)`
- [x] T015 [P] [US1] Escribir pruebas unitarias (`Mockito` + `StepVerifier`) en `SVCT/application/usecase/SyncCatalogUseCaseTests.java` cubriendo recorrido multipágina, omisión de productos sin cambios, actualización de modificados, borrado condicional de obsoletos solo tras corrida completa sin fallos, `maxProducts`, `force`, conflicto por arriendo (`SLHD_RETR_00012`) y preservación del índice ante fallo parcial

### Implementation for User Story 1

- [x] T016 [P] [US1] Crear diccionario versionado `shoplab-retrieval-service/src/main/resources/catalog-category-descriptions.yml` con las 73 categorías de Olist y su descripción natural en español y sinónimos acotados por categoría
- [x] T017 [P] [US1] Definir puertos `SVC/application/port/in/SyncCatalogServicePort.java`, `SVC/application/port/out/CatalogClientPort.java` y `SVC/application/port/out/CatalogChunkStorePort.java`
- [x] T018 [US1] Implementar `SVC/domain/service/CatalogTextFormatter.java` (carga de `catalog-category-descriptions.yml`, texto normalizado sin `productId`, metadatos JSONB estructurados y `contentHash` SHA-256) (depende de T016, T013)
- [x] T019 [US1] Implementar `SVC/infrastructure/out/catalog/HttpCatalogClientAdapter.java` sobre el cliente `@HttpExchange` y `WebClient` (timeout, reintentos, propagación de `X-Request-Id`/`traceparent` y traducción a `SLHD_RETR_00011`) y cablear en `SVC/config/CatalogConfiguration.java` (depende de T007, T017, T014)
- [x] T020 [US1] Implementar persistencia de sincronización en `SVC/infrastructure/out/persistence/JdbcCatalogChunkStoreAdapter.java` vía `BlockingCalls` (upsert por `external_id`, bulk touch de `sync_run_id`, borrado condicional de obsoletos, ciclo de vida de `catalog_sync_run` y reconciliación de corridas huérfanas) (depende de T008, T017)
- [x] T021 [US1] Implementar `SVC/application/usecase/SyncCatalogUseCase.java` con arriendo `'catalog'` (`IndexingGuard`) renovado por página, sublotes de embeddings (`64`) vía `EmbeddingPort`, ejecución asíncrona preservando contexto Reactor (`Mono.deferContextual` + `contextWrite` + `Schedulers.boundedElastic()`) y liberación ordenada en apagado (depende de T018, T019, T020, T015)
- [x] T022 [US1] Implementar `POST /api/knowledge/catalog/sync` (`202 Accepted`, `409`, `422`) en `SVC/infrastructure/in/rest/CatalogSearchController.java` y mapper MapStruct `SVC/infrastructure/in/rest/mapper/CatalogRestMapper.java` (depende de T021)

**Checkpoint**: User Story 1 funcional y verificable de forma independiente (indexación paginada asíncrona, idempotente y segura desde `catalog-service`).

---

## Phase 4: User Story 2 - Búsqueda semántica de productos en lenguaje natural (Priority: P1)

**Goal**: Permitir consultas semánticas en lenguaje natural (`GET /api/knowledge/products/search`) filtrando por `source_type = 'PRODUCT'`, `embedding IS NOT NULL` y `embedding_model` activo, devolviendo productos ordenados por similitud con sus metadatos.

**Independent Test**: Con productos indexados en PostgreSQL, invocar `GET /api/knowledge/products/search?query=zapatillas+para+lluvia&limit=5` y comprobar respuesta `200 OK` ordenada por similitud descendente con `productId`, `category`, `categoryEn`, `referencePrice`, `stock` e `inStock`, además de `422` ante consultas vacías.

### Tests for User Story 2 ⚠️

- [x] T023 [P] [US2] Escribir pruebas unitarias (`Mockito` + `StepVerifier`) en `SVCT/application/usecase/SearchProductsUseCaseTests.java` cubriendo consulta válida ordenada por score, filtro por `embedding_model`, catálogo vacío (`200` lista vacía), validación `422` (`SLHD_RETR_00008`) para `query` vacía/en blanco o `limit` fuera de `1..50`, y propagación de `SLHD_RETR_00009`/`00010`
- [x] T024 [P] [US2] Escribir pruebas `@WebFluxTest` con `@Import(GlobalExceptionHandler.class)` en `SVCT/infrastructure/in/rest/CatalogSearchControllerTests.java` verificando `GET /api/knowledge/products/search`, `POST /api/knowledge/catalog/sync` (`202` y `409`), `GET /api/knowledge/catalog/sync/status`, errores `{code, message, detail}` y cabecera `X-Request-Id`

### Implementation for User Story 2

- [x] T025 [P] [US2] Definir puerto de entrada `SVC/application/port/in/SearchProductsServicePort.java`
- [x] T026 [US2] Implementar búsqueda vectorial de productos en `SVC/infrastructure/out/persistence/JdbcCatalogChunkStoreAdapter.java` (`SET LOCAL hnsw.iterative_scan = relaxed_order`, `WHERE source_type = 'PRODUCT' AND embedding IS NOT NULL AND embedding_model = :model`, mapeo de metadatos JSONB a `ProductSearchResult`) (depende de T020)
- [x] T027 [US2] Implementar `SVC/application/usecase/SearchProductsUseCase.java` (validación previa sin invocar el modelo, embedding de consulta vía `EmbeddingPort`, consulta a `CatalogChunkStorePort`) (depende de T025, T026, T023)
- [x] T028 [US2] Exponer `GET /api/knowledge/products/search` en `SVC/infrastructure/in/rest/CatalogSearchController.java` y cablear el bean en `SVC/config/CatalogConfiguration.java` (depende de T027, T024)

**Checkpoint**: Búsqueda semántica de productos operativa y validada en controlador, caso de uso y persistencia.

---

## Phase 5: User Story 3 - Aislamiento con la base de conocimiento y metadatos para filtros (Priority: P1)

**Goal**: Garantizar que los chunks del catálogo conviven en `retrieval.chunk` sin contaminar `GET /api/knowledge/search` (baseline F2) ni `GET /api/documents` (LAB-25), y con metadatos JSONB indexados por GIN listos para LAB-36.

**Independent Test**: Con documentos de conocimiento y chunks de producto coexistiendo en Testcontainers, comprobar que `GET /api/knowledge/search` solo devuelve `KNOWLEDGE` usando el índice HNSW parcial, `GET /api/documents` excluye `'catalog:olist'`, `GET /api/knowledge/products/search` solo devuelve `PRODUCT`, y las consultas JSONB sobre `metadata` usan el índice GIN.

### Tests for User Story 3 ⚠️

- [ ] T029 [P] [US3] Escribir pruebas de integración con Testcontainers (`pgvector:0.8.7`) en `SVCT/infrastructure/out/persistence/JdbcCatalogChunkStoreAdapterTests.java` verificando coexistencia aislada (`KNOWLEDGE` vs `PRODUCT`), exclusión de `'catalog:olist'` en `GET /api/documents`, consultas JSONB por índice GIN (`metadata @> '{"source_type":"product",...}'`) y verificación `EXPLAIN` de uso de índices HNSW parciales — *código implementado; pendiente de ejecutar con Docker Desktop*

### Implementation for User Story 3

- [x] T030 [US3] Actualizar `SVC/infrastructure/out/persistence/JdbcKnowledgeBaseAdapter.java` y `JdbcEmbeddingStoreAdapter.java` para filtrar `source_type = 'KNOWLEDGE'` en `GET /api/knowledge/search`, `GET /api/documents`, ingesta y reindexado de documentos, activando `SET LOCAL hnsw.iterative_scan = relaxed_order` en la búsqueda de conocimiento (depende de T008, T029)
- [x] T031 [US3] Asegurar en la ingesta de documentos (`POST /api/documents`) la inclusión de `"source_type": "knowledge"` en `chunk.metadata` sin alterar el contrato ni los metadatos de front matter existentes
- [x] T032 [US3] Ampliar `SVCT/architecture/RetrievalArchitectureTests.java` (ArchUnit) verificando pureza hexagonal de las nuevas clases de catálogo y cero dependencias con `catalog-service` ni accesos al esquema `catalog`
- [ ] T033 [US3] Escribir prueba de integración end-to-end determinista en `SVCT/CatalogFlowIntegrationTests.java` (Testcontainers + WireMock `catalog-service` + `DeterministicEmbeddingPort`) validando indexación multipágina → búsqueda de productos → idempotencia → fallo `503` sin purga → aislamiento total con políticas/FAQs (depende de T022, T028, T030, T031) — *código implementado; pendiente de ejecutar con Docker Desktop*

**Checkpoint**: Aislamiento entre conocimiento y catálogo demostrado en persistencia, arquitectura y flujo completo determinista.

---

## Phase 6: User Story 4 - Observabilidad, estado/reindexado y contratos de productor (Priority: P2)

**Goal**: Exponer consulta de estado y reconciliación de corridas huérfanas, instrumentar métricas Prometheus y logs seguros, validar reindexado ante cambio de modelo y verificar contratos Spring Cloud Contract.

**Independent Test**: Consultar `GET /api/knowledge/catalog/sync/status` antes y después de una sincronización (e incluso tras una corrida `RUNNING` huérfana), validar métricas `retrieval.catalog.*`, probar cambio de modelo de embeddings en `CatalogFlowIntegrationTests` y pasar `./mvnw verify`.

### Tests for User Story 4 ⚠️

- [x] T034 [P] [US4] Escribir pruebas unitarias en `SVCT/application/usecase/GetCatalogSyncStatusUseCaseTests.java` cubriendo estado inicial `IDLE`, lectura de corridas `RUNNING`/`COMPLETED`/`FAILED` y reconciliación automática de corrida `RUNNING` huérfana cuando el arriendo `'catalog'` está libre
- [x] T035 [P] [US4] Añadir contratos Spring Cloud Contract en `shoplab-retrieval-service/src/test/resources/contracts/retrieval/` para `GET /api/knowledge/products/search`, `POST /api/knowledge/catalog/sync` (`202` y `409`) y `GET /api/knowledge/catalog/sync/status` (`200`), actualizando `RetrievalContractBase`

### Implementation for User Story 4

- [x] T036 [P] [US4] Definir `SVC/application/port/in/GetCatalogSyncStatusServicePort.java` y `SVC/application/port/out/CatalogMetricsPort.java`, implementar `SVC/application/usecase/GetCatalogSyncStatusUseCase.java` y exponer `GET /api/knowledge/catalog/sync/status` en `CatalogSearchController.java` (depende de T034)
- [x] T037 [P] [US4] Implementar `SVC/infrastructure/out/metrics/MicrometerCatalogMetrics.java` (`retrieval.catalog.sync.products`, `retrieval.catalog.sync.duration`, `retrieval.catalog.search.duration`, `retrieval.catalog.search.results`) e instrumentar casos de uso con `SecureLogger` sin volcar textos masivos ni secretos
- [ ] T038 [US4] Añadir escenario de cambio de `SHOPLAB_RETRIEVAL_EMBEDDING_MODEL_NAME` y reindexado del catálogo en `SVCT/CatalogFlowIntegrationTests.java` validando que no se mezclan vectores de modelos distintos (depende de T033) — *código implementado; pendiente de ejecutar con Docker Desktop*
- [ ] T039 [US4] Ejecutar verificación integral en `shoplab-retrieval-service` (`./mvnw -s .mvn/ci-settings.xml clean verify`: Checkstyle, PMD, ArchUnit, BlockHound, Spring Cloud Contract y JaCoCo ≥ 80 %) (depende de T035, T036, T037, T038) — *parcial: Checkstyle/PMD y 196/196 tests sin Docker en verde; 125 tests Testcontainers y JaCoCo bloqueados hasta iniciar Docker Desktop*

**Checkpoint**: Servicio verificado en CI local con contratos de productor, observabilidad y cobertura ≥ 80 %.

---

## Phase 7: Despliegue, Polish & Validación E2E

**Purpose**: Configuración de entornos (`compose` y `shoplab-infra`), validación E2E contra `bge-m3` y los 32.951 productos de Olist, no regresión F2 y cierre documental.

- [x] T040 [P] Configurar `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL: http://catalog-service:8080` en `shoplab-helpdesk/infra/docker-compose.yml` (y actualizar `RETRIEVAL_IMAGE` al publicar la release)
- [x] T041 [P] Configurar `SHOPLAB_RETRIEVAL_CATALOG_BASE_URL` en `shoplab-infra/apps/retrieval-service/base/configmap.yaml` y añadir regla *egress* hacia `catalog-service:8080` en `shoplab-infra/apps/retrieval-service/overlays/dev/networkpolicy.yaml`; validar con `kubectl kustomize apps/retrieval-service/overlays/dev` *(ConfigMap generado mediante `configMapGenerator` en `base/kustomization.yaml`; `networkpolicy.yaml` ya permite el tráfico hacia `catalog-service:8080`; `kubectl kustomize` validado en verde)*
- [x] T042 [P] Generar `specs/LAB-34-product-natural-language-search/requests.http` cubriendo todos los escenarios y bordes de `spec.md` (sync acotado y completo, conflicto `409`, status, búsqueda `"zapatillas para lluvia"`, consulta vacía `422`, aislamiento `/api/documents` y `/api/knowledge/search`)
- [ ] T043 Ejecutar validación E2E local siguiendo [quickstart.md](quickstart.md): indexar los 32.951 productos de Olist con `bge-m3`, comprobar top-5 relevante para `"zapatillas para lluvia"` (SC-002), verificar idempotencia en segunda corrida (SC-003), confirmar aislamiento de `GET /api/documents` y ejecutar `shoplab-eval retrieval` validando 0 degradación respecto al baseline de F2 (SC-004) (depende de T039, T040)
- [ ] T044 Completar evidencias de CI, rendimiento, consulta `"zapatillas para lluvia"` y evaluación F2 en `specs/LAB-34-product-natural-language-search/validation.md` (depende de T043)
- [x] T045 [P] Actualizar `shoplab-helpdesk/docs/mapa-servicios.md` reflejando el consumo HTTP `retrieval-service → catalog-service` y los nuevos endpoints de catálogo en `retrieval-service` (y registrar ADR-0036 si el equipo decide formalizar el aislamiento HNSW parcial)
- [ ] T046 APROBACIÓN Abrir y verificar en verde los Pull Requests coordinados en `shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-infra` y `shoplab-helpdesk` (comprobando `Synced`/`Healthy` en `dev`) (depende de T039, T041, T044)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: Sin dependencias; inicia de inmediato.
- **Foundational (Phase 2)**: Depende de Phase 1 — **BLOQUEA** todas las historias de usuario (`T005`–`T007` desbloquean al cliente HTTP; `T008`–`T012` desbloquean persistencia, dominio, errores y configuración).
- **User Story 1 (Phase 3 — MVP)**: Depende de Phase 2 (`T007`, `T008`, `T009`, `T010`, `T011`).
- **User Story 2 (Phase 4)**: Depende de Phase 2 y reutiliza el adaptador de persistencia (`T020`) y controlador (`T022`) creados en Phase 3 (modelos y puerto `T025` pueden iniciarse tras Phase 2).
- **User Story 3 (Phase 5)**: Depende de Phase 2 (`T008`) para aislamiento de conocimiento (`T029`–`T031`) y de Phase 3+4 para la prueba integral `CatalogFlowIntegrationTests` (`T033`).
- **User Story 4 (Phase 6)**: Depende de Phase 2 (`T008`, `T009`) para estado/métricas (`T034`–`T037`) y de Phases 3–5 para el reindexado completo y `./mvnw verify` (`T038`–`T039`).
- **Despliegue & Validación E2E (Phase 7)**: Depende de `T039` en verde para ejecutar la validación E2E real y abrir PRs (`T043`–`T046`).

```mermaid
flowchart LR
    P1["Phase 1: Setup (T001-T004)"] --> P2["Phase 2: Foundational (T005-T012)"]
    P2 --> US1["Phase 3: US1 Indexación Catálogo (T013-T022)"]
    US1 --> US2["Phase 4: US2 Búsqueda Semántica (T023-T028)"]
    P2 --> US3["Phase 5: US3 Aislamiento KB/F2 (T029-T033)"]
    US2 --> US3
    US3 --> US4["Phase 6: US4 Estado, Métricas y Contratos (T034-T039)"]
    US4 --> P7["Phase 7: Entornos y Validación E2E (T040-T046)"]
```

### User Story Dependencies

- **US1 (P1)**: Desbloqueada tras Phase 2; entrega el valor MVP de ingesta paginada y vectorización del catálogo desde `catalog-service`.
- **US2 (P1)**: Consume los chunks indexados por US1; sus pruebas unitarias (`T023`, `T024`) y puerto (`T025`) pueden prepararse en paralelo.
- **US3 (P1)**: Garantiza el aislamiento de `KNOWLEDGE` y el índice GIN para LAB-36; el ajuste en `JdbcKnowledgeBaseAdapter` (`T030`) puede avanzar en paralelo tras `V6` (`T008`).
- **US4 (P2)**: Completa observabilidad, estado de sincronización, contratos de productor y verificación integral.

### Within Each User Story

- Escribir pruebas (`Tests` ⚠️) primero y confirmar fallo antes de la implementación.
- Diccionario/puertos/modelos antes de formateadores, adaptadores y casos de uso.
- Casos de uso antes de controladores REST y cableado en configuración.
- Integración end-to-end y verificación estática al cierre de cada incremento.

### Parallel Opportunities

- **Phase 1**: `T002`, `T003` y `T004` pueden ejecutarse en paralelo tras `T001`.
- **Phase 2**: `T006` en paralelo con `T005`; tras `T007`/`T008`, `T009`, `T010`, `T011` y `T012` en paralelo.
- **Phase 3 (US1)**: `T013`, `T014`, `T015`, `T016` y `T017` en paralelo; luego `T018`, `T019` y `T020` en paralelo sobre archivos distintos.
- **Phase 4 (US2)**: `T023`, `T024` y `T025` en paralelo.
- **Phase 6 (US4)**: `T034`, `T035`, `T036` y `T037` en paralelo.
- **Phase 7**: `T040`, `T041`, `T042` y `T045` en paralelo.

---

## Parallel Example

### Foundational (tras `V6` y contratos)

```text
Paralelo:
- T009: Modelos y enums en SVC/domain/model/
- T010: Códigos SLHD_RETR_00011 y SLHD_RETR_00012 en ResponseCodeEnum.java
- T011: CatalogProperties.java y application.yml
- T012: RetrievalSchemaV6IntegrationTests.java
```

### User Story 1 (tests y base en paralelo)

```text
Paralelo:
- T013: CatalogTextFormatterTests.java
- T014: HttpCatalogClientAdapterTests.java
- T015: SyncCatalogUseCaseTests.java
- T016: catalog-category-descriptions.yml
- T017: SyncCatalogServicePort.java, CatalogClientPort.java, CatalogChunkStorePort.java
```

---

## Implementation Strategy

### MVP First (Phases 1–5)

1. Completar **Phase 1 (Setup)** y **Phase 2 (Foundational)** dejando `shoplab-contracts` publicado y `V6` validada.
2. Completar **Phase 3 (US1)** para indexar el catálogo desde `catalog-service`.
3. Completar **Phase 4 (US2)** para habilitar `GET /api/knowledge/products/search` (`"zapatillas para lluvia"`).
4. Completar **Phase 5 (US3)** para blindar el aislamiento con `GET /api/knowledge/search` (F2) y `GET /api/documents` (LAB-25).
5. **STOP y VALIDAR**: Ejecutar `CatalogFlowIntegrationTests` antes de pasar a observabilidad y despliegue.

### Incremental Delivery

1. Añadir **Phase 6 (US4)**: estado/reconciliación (`GET /api/knowledge/catalog/sync/status`), métricas Prometheus, contratos Spring Cloud Contract y `./mvnw clean verify`.
2. Completar **Phase 7**: configuración en `docker-compose.yml` y `shoplab-infra`, generación de `requests.http`, validación E2E real con los 32.951 productos + `shoplab-eval` F2, evidencias en `validation.md` y PRs coordinados.

---

## Notes

- **[P]** indica ausencia de dependencias de archivos entre tareas simultáneas.
- Todas las tareas en `shoplab-retrieval-service` deben respetar líneas ≤ 121 caracteres, cero `.block()` en flujos WebFlux (JDBC vía `BlockingCalls`), Checkstyle, PMD, ArchUnit y JaCoCo ≥ 80 %.
- No modificar `shoplab-gateway` ni `shoplab-ingest`: ambos quedan fuera del alcance de LAB-34.
