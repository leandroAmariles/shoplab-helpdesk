---
description: "Task list for LAB-36 intent-based metadata filters implementation"
---

# Tasks: LAB-36 Filtros por metadatos según la intención

**Input**: Design documents from `/specs/LAB-36-intent-metadata-filters/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md), [contracts/](contracts/), [quickstart.md](quickstart.md)

**Tests**: Obligatorias (Constitución IV). Las pruebas se escriben antes o junto con la implementación, deben ser 100 % deterministas en CI sin depender de Ollama real, y mantener cobertura de líneas JaCoCo ≥ 80 %.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Puede ejecutarse en paralelo (archivos distintos, sin dependencias pendientes)
- **[USn]**: Historia de usuario de la especificación a la que pertenece la tarea (`US1`–`US4`)
- **VERIFICAR**: Validación previa de supuestos, contratos o precondiciones
- **APROBACIÓN**: Publicación de artefactos externos, releases o apertura/merge de Pull Requests

**Rutas relativas**:
- `RETR`: `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval`
- `RETRT`: `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval`
- `CHAT`: `shoplab-chat-service/src/main/java/com/shoplab/chat`
- `CHATT`: `shoplab-chat-service/src/test/java/com/shoplab/chat`
- Contratos: `shoplab-contracts/`
- Infraestructura GitOps: `shoplab-infra/`
- Documentación y entorno local: `shoplab-helpdesk/`

---

## Phase 1: Setup

**Purpose**: Preparación de ramas entre repositorios y verificación de contratos, puertos y servicios existentes.

- [ ] T001 Crear la rama `feature/LAB-36-intent-metadata-filters` desde `origin/main` en `shoplab-contracts/`, `shoplab-retrieval-service/`, `shoplab-chat-service/` y `shoplab-infra/`
- [ ] T002 [P] VERIFICAR en `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml` y en `shoplab-contracts/generators/java/` la firma vigente y versión publicada de `KnowledgeSearchApi`
- [ ] T003 [P] VERIFICAR en `shoplab-retrieval-service/` el estado de `V6__catalog_product_chunks.sql`, `ResponseCodeEnum` (hasta `SLHD_RETR_00013`), `JdbcKnowledgeBaseAdapter`, `SearchChunksUseCase` y `SearchProductsUseCase`
- [ ] T004 [P] VERIFICAR en `shoplab-chat-service/` el flujo vigente de `StreamChatUseCase`, `SmallTalk`, `ConversationHistory`, `HttpKnowledgeContextAdapter`, `MicrometerChatMetrics` y `LangfuseChatTrace`, e inicializar el archivo de evidencias en `specs/LAB-36-intent-metadata-filters/validation.md`

---

## Phase 2: Foundational — Contratos OpenAPI, Migración `V7`, Dominio y Configuración Base

**Purpose**: Contratos OpenAPI/Java, migración `V7`, modelos de dominio en `retrieval-service` y `chat-service`, códigos de error y configuración base requeridos antes de iniciar cualquier historia de usuario.

**⚠️ CRITICAL**: Ninguna historia de usuario puede comenzar hasta completar esta fase.

- [ ] T005 Ampliar `shoplab-contracts/openapi/retrieval/v1/retrieval-api.yaml` con los parámetros opcionales de filtro en `GET /api/knowledge/search` (`sourceType`, `topics`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`) y en `GET /api/knowledge/products/search` (`category`, `minPrice`, `maxPrice`, `inStock`), además del error `422 SLHD_RETR_00014`, según [contracts/http-api.md](contracts/http-api.md)
- [ ] T006 Regenerar y verificar la interfaz reactiva `@HttpExchange` `KnowledgeSearchApi` en `shoplab-contracts/generators/java/` bajo Spring Boot 4.1.2 ejecutando `./mvnw test` (depende de T005)
- [ ] T007 APROBACIÓN Publicar nueva versión minor de `shoplab-contracts` y actualizar la versión de dependencia en `shoplab-retrieval-service/pom.xml` y `shoplab-chat-service/pom.xml` (depende de T005, T006)
- [ ] T008 Crear migración Flyway aditiva `shoplab-retrieval-service/src/main/resources/db/migration/retrieval/V7__chunk_metadata_filter_indexes.sql` con índices B-tree parciales sobre `chunk.metadata` (`topic`, `type`, `lower(category)`, `lower(category_en)`, `in_stock`, `reference_price` protegido con `jsonb_typeof = 'number'`) según [data-model.md](data-model.md)
- [ ] T009 [P] Crear modelos y enums inmutables de dominio en `RETR/domain/model/` (`KnowledgeTopic`, `KnowledgeDocumentType`, `MetadataFilterCriteria`, `FilteredSearchQuery`, `FilteredChunkResult`) y añadir constantes de validación y métricas de filtro en `RETR/domain/model/constants/RetrievalConstants.java`
- [ ] T010 [P] Añadir el código `SLHD_RETR_00014` (`INVALID_METADATA_FILTER`, `422 Unprocessable Content`) en `RETR/shared/exception/ResponseCodeEnum.java` y asegurar la traducción de `MethodArgumentTypeMismatchException` y errores de conversión de parámetros de filtro a `422 SLHD_RETR_00014` en `RETR/infrastructure/in/rest/handler/GlobalExceptionHandler.java`
- [ ] T011 [P] Crear `RETR/config/RetrievalFilterProperties.java` (`@ConfigurationProperties(prefix = "shoplab.retrieval.filters")` con `@Validated`) y registrar valores por defecto en `shoplab-retrieval-service/src/main/resources/application.yml` según [contracts/configuration-observability.md](contracts/configuration-observability.md)
- [ ] T012 [P] Crear modelos y enums inmutables de dominio en `CHAT/domain/model/` (`QueryIntent`, `IntentFallbackReason`, `IntentFilterHints`, `IntentClassificationRequest`, `IntentClassification`, `RetrievalFilterCriteria`) y la interfaz `CHAT/application/port/out/IntentClassifierPort.java` según [contracts/intent-classifier-port.md](contracts/intent-classifier-port.md)
- [ ] T013 [P] Crear `CHAT/config/IntentRoutingProperties.java` (`@ConfigurationProperties(prefix = "shoplab.chat.intent-routing")` con `@Validated`) y registrar valores por defecto en `shoplab-chat-service/src/main/resources/application.yml` según [contracts/configuration-observability.md](contracts/configuration-observability.md)

**Checkpoint**: Base lista — las fases de `VectorStore` (`US2`) y clasificador de intención (`US1`) pueden comenzar en paralelo.

---

## Phase 3: User Story 2 — Aplicar filtros por metadatos en el `VectorStore` de `retrieval-service` (Priority: P1) 🎯 MVP-VectorStore

**Goal**: Habilitar en `retrieval-service` búsquedas vectoriales filtradas por `sourceType` (`KNOWLEDGE` | `PRODUCT`) y metadatos JSONB (`topics`, `documentType`, `category`, `minPrice`, `maxPrice`, `inStock`) usando `hnsw.iterative_scan`, validación por lista blanca (`422 SLHD_RETR_00014`), compatibilidad hacia atrás total y contratos Spring Cloud Contract.

**Independent Test**: Contra PostgreSQL 16 + `pgvector` en Testcontainers con `V7` aplicada, ejecutar búsquedas filtradas `KNOWLEDGE` y `PRODUCT` verificando cero fugas entre orígenes, manejo seguro de `reference_price == null`, uso de `hnsw.iterative_scan` + `EXPLAIN`, lista vacía `200 OK` y rechazo `422 SLHD_RETR_00014` en el controlador sin invocar `EmbeddingPort`.

### Tests for User Story 2 ⚠️

> **NOTE: Escribir estas pruebas primero y verificar que fallen antes de implementar.**

- [ ] T014 [P] [US2] Crear pruebas unitarias de validación por lista blanca en `RETRT/application/usecase/MetadataFilterValidatorTests.java` cubriendo `sourceType` inválido, `topics` y `documentType` fuera de lista blanca, `category` vacía/larga/con caracteres inválidos, `minPrice`/`maxPrice` negativos o `minPrice > maxPrice` e incompatibilidad entre orígenes → `BusinessException(SLHD_RETR_00014)`
- [ ] T015 [P] [US2] Crear pruebas de integración en `RETRT/infrastructure/out/persistence/JdbcFilteredVectorStoreIntegrationTests.java` con Testcontainers (`pgvector/pgvector:0.8.7-pg16`) validando `V7`, filtros `KNOWLEDGE` (`topics`, `documentType`), filtros `PRODUCT` (`category` PT/EN, `minPrice`/`maxPrice` con `reference_price == null`, `inStock`), invariante `embedding_model` (ADR-0017), `hnsw.iterative_scan = relaxed_order` con `EXPLAIN` y 0 % de fuga cruzada
- [ ] T016 [P] [US2] Crear pruebas WebFlux en `RETRT/infrastructure/in/rest/KnowledgeFilterControllerTests.java` (`@WebFluxTest` + `@Import(GlobalExceptionHandler.class)`) validando compatibilidad sin filtros en `/api/knowledge/search` y `/api/knowledge/products/search`, respuestas filtradas `200 OK`, resultado vacío `200 OK` y rechazo `422 SLHD_RETR_00014` sin invocar `EmbeddingPort`

### Implementation for User Story 2

- [ ] T017 [US2] Implementar `RETR/application/usecase/MetadataFilterValidator.java` con validación estricta por lista blanca y normalización de criterios antes de vectorizar (depende de T009, T011, T014)
- [ ] T018 [US2] Ampliar `RETR/application/port/in/SearchChunksServicePort.java`, `RETR/application/port/in/SearchProductsServicePort.java` y `RETR/application/port/out/KnowledgeBasePort.java` con `MetadataFilterCriteria` conservando las sobrecargas compatibles hacia atrás (depende de T009)
- [ ] T019 [US2] Implementar la consulta SQL parametrizada de búsqueda vectorial filtrada en `RETR/infrastructure/out/persistence/JdbcKnowledgeBaseAdapter.java` (`SET LOCAL hnsw.iterative_scan = relaxed_order`, guardas nulo-seguras con `jsonb_typeof`, proyección legible de `title` y `section` para `PRODUCT`, y ejecución vía `BlockingCalls`) (depende de T008, T015, T018)
- [ ] T020 [US2] Actualizar `RETR/application/usecase/SearchChunksUseCase.java` y `RETR/application/usecase/SearchProductsUseCase.java` para validar mediante `MetadataFilterValidator` antes de invocar `EmbeddingPort` y delegar en `KnowledgeBasePort` filtrado (depende de T017, T018)
- [ ] T021 [US2] Actualizar `RETR/infrastructure/in/rest/KnowledgeController.java`, `RETR/infrastructure/in/rest/CatalogSearchController.java` y el mapper MapStruct `RETR/infrastructure/in/rest/mapper/RetrievalRestMapper.java` para enlazar los parámetros de filtro hacia los casos de uso y respuestas DTO (depende de T007, T010, T016, T020)
- [ ] T022 [US2] Ampliar `RETR/application/port/out/RetrievalMetricsPort.java` y `RETR/infrastructure/out/metrics/MicrometerRetrievalMetrics.java` con las métricas `retrieval.search.filtered` y `retrieval.search.filter.validation.errors` y logging seguro con `SecureLogger` (sin texto de consulta ni secretos) (depende de T009, T020)
- [ ] T023 [US2] Añadir contratos productor Spring Cloud Contract en `shoplab-retrieval-service/src/test/resources/contracts/retrieval/` (`shouldReturnFilteredKnowledgeChunks.yml`, `shouldReturnFilteredProductChunks.yml`, `shouldReturnEmptyListWhenFilterMatchesNothing.yml`, `shouldRejectInvalidMetadataFilter.yml`, `shouldReturnFilteredCatalogProducts.yml`) y actualizar `RetrievalContractBase` (depende de T021)
- [ ] T024 [US2] Ejecutar `./mvnw clean verify` en `shoplab-retrieval-service/` (unitarias, Testcontainers `pgvector`, SCC productor, Checkstyle, PMD, ArchUnit, BlockHound y JaCoCo ≥ 80 %) e instalar/publicar stubs `com.shoplab:shoplab-retrieval-service:<versión>:stubs` *(APROBACIÓN si publica en GitHub Packages remoto)* (depende de T022, T023)

**Checkpoint**: `retrieval-service` filtra `VectorStore` por intención/metadatos con contratos verificados y cobertura ≥ 80 %.

---

## Phase 4: User Story 1 — Clasificar la intención del mensaje del cliente en `chat-service` (Priority: P1)

**Goal**: Implementar la clasificación determinista y bilingüe (`es`/`pt`) de intención (`POLICY`, `PRODUCT`, `ORDER`) detrás de `IntentClassifierPort` (intercambiable para `LAB-121`), con extracción segura de pistas de filtro y mapeo a criterios de recuperación.

**Independent Test**: Ejecutar pruebas unitarias de `RuleBasedIntentClassifier` e `IntentFilterMapper` sobre un conjunto curado de mensajes en español y portugués (incluyendo mensajes mixtos, desambiguación `"devolver zapatos"` → `POLICY`, extracción de `minPrice`/`maxPrice`/`inStock`, baja confianza y `0 %` de falsos positivos sobre cortesías `SmallTalk` de LAB-114).

### Tests for User Story 1 ⚠️

> **NOTE: Escribir estas pruebas primero y verificar que fallen antes de implementar.**

- [ ] T025 [P] [US1] Crear pruebas unitarias en `CHATT/infrastructure/out/intent/RuleBasedIntentClassifierTests.java` cubriendo conjunto curado `es`/`pt` de `POLICY`, `PRODUCT`, `ORDER`, mensajes mixtos (`"hola, busco zapatillas para lluvia"`), desambiguación normativa (`"devolver zapatos"` → `POLICY`), extracción determinista de `topics`/`documentType`/`minPrice`/`maxPrice`/`inStock`/`category`, umbral de baja confianza, determinismo entre ejecuciones y 0 % falsos positivos en cortesías `SmallTalk`
- [ ] T026 [P] [US1] Crear pruebas unitarias en `CHATT/application/usecase/IntentFilterMapperTests.java` validando el mapeo de `POLICY`, `PRODUCT` y `ORDER` hacia `RetrievalFilterCriteria`, respaldo ante baja confianza/desactivado, umbrales de similitud separados (`0.60` vs `0.45`) y criterios de relajación dentro del mismo `sourceType`

### Implementation for User Story 1

- [ ] T027 [US1] Crear constantes de léxico ponderado, reglas de desambiguación y patrones de extracción segura en `CHAT/domain/model/constants/IntentRoutingConstants.java` (depende de T012)
- [ ] T028 [US1] Implementar `CHAT/infrastructure/out/intent/RuleBasedIntentClassifier.java` (`IntentClassifierPort`) en CPU pura con `Mono.fromSupplier(...)`, normalización Unicode NFD, puntuación determinista y extracción de `IntentFilterHints` (depende de T012, T025, T027)
- [ ] T029 [US1] Implementar `CHAT/application/usecase/IntentFilterMapper.java` para traducir `IntentClassification` + `IntentRoutingProperties` en `RetrievalFilterCriteria` inicial, umbral de similitud aplicable y filtro relajado opcional de un paso (depende de T012, T013, T026)
- [ ] T030 [US1] Registrar los beans de `IntentClassifierPort` (`RuleBasedIntentClassifier`) e `IntentFilterMapper` en `CHAT/config/ChatConfig.java` (depende de T028, T029)

**Checkpoint**: Clasificador de intención y mapeador de filtros probados de forma aislada en `chat-service`.

---

## Phase 5: User Story 3 — Enrutar el flujo de chat con filtros por intención sin romper SSE, citas ni F2 (Priority: P1)

**Goal**: Integrar el clasificador de intención y los filtros de metadatos en `StreamChatUseCase`, `ConversationHistory` y `HttpKnowledgeContextAdapter` preservando el contrato SSE (`sources`, `token`, `done`, `error`), la precedencia de `SmallTalk`, el cambio de intención multi-turno y el aislamiento de `ORDER` en F3.

**Independent Test**: Con `chat-service` probado mediante `StreamChatIntentRoutingTests`, WireMock, consumidor Spring Cloud Contract contra los stubs de `retrieval-service` y prueba de integración WebFlux SSE (`ChatIntentRoutingIntegrationTests`), verificar el envío exacto de filtros por intención, relajación controlada de un paso, citas `[n]` para productos y restauración exacta del flujo previo con `enabled = false`.

### Tests for User Story 3 ⚠️

> **NOTE: Escribir estas pruebas primero y verificar que fallen antes de implementar.**

- [ ] T031 [P] [US3] Crear pruebas unitarias en `CHATT/application/usecase/ConversationHistoryIntentTests.java` verificando que el cambio de intención entre turnos (`POLICY` → `PRODUCT` y viceversa) no contamina `searchText` con el turno previo, mientras que los seguimientos breves dependientes (`"¿y más baratas?"`, `"¿y en stock?"`) conservan el contexto
- [ ] T032 [P] [US3] Crear pruebas unitarias en `CHATT/application/usecase/StreamChatIntentRoutingTests.java` cubriendo precedencia `SmallTalk`, enrutado `POLICY`/`PRODUCT`/`ORDER`, relajación controlada de un solo paso dentro del mismo `sourceType`, `relax-explicit-product-filters=false`, umbral `0.45` en `PRODUCT`, `ORDER` basado solo en políticas sin fabricar datos y conmutación con `enabled = false`
- [ ] T033 [P] [US3] Crear pruebas WireMock en `CHATT/infrastructure/out/knowledge/HttpKnowledgeContextAdapterFilterTests.java` verificando codificación de parámetros de filtro en `KnowledgeSearchApi`, propagación de `X-Request-Id`/`traceparent`, mapeo de `PRODUCT` a `ContextFragment` con `title`/`section` legibles, lista vacía `200` y traducción de `422`/`503`/timeout a `KnowledgeRetrievalException` (`SLHD_CHAT_00004`)
- [ ] T034 [P] [US3] Crear pruebas de consumidor Spring Cloud Contract en `CHATT/infrastructure/out/knowledge/RetrievalFilterContractConsumerTests.java` consumiendo los stubs de `shoplab-retrieval-service` (`T024`) para búsquedas filtradas `KNOWLEDGE`/`PRODUCT`, lista vacía `200` y `422 SLHD_RETR_00014`

### Implementation for User Story 3

- [ ] T035 [US3] Ampliar `CHAT/application/port/out/KnowledgeContextPort.java` con `retrieve(String query, int limit, RetrievalFilterCriteria filters)` conservando el método previo por compatibilidad (depende de T012)
- [ ] T036 [US3] Actualizar `CHAT/infrastructure/out/knowledge/HttpKnowledgeContextAdapter.java` para invocar `KnowledgeSearchApi` (de `shoplab-contracts`, `T007`) con `RetrievalFilterCriteria` y construir `ContextFragment` legibles para resultados `KNOWLEDGE` y `PRODUCT` (depende de T007, T033, T034, T035)
- [ ] T037 [US3] Actualizar `CHAT/application/usecase/ConversationHistory.java` para detectar cambio de intención respecto al último turno no-`SmallTalk` y distinguir seguimientos cortos dependientes del contexto (depende de T012, T031)
- [ ] T038 [US3] Actualizar `CHAT/application/usecase/StreamChatUseCase.java` para orquestar `SmallTalk` → `IntentClassifierPort` → `IntentFilterMapper` → recuperación filtrada con `KnowledgeContextPort` + relajación controlada de un paso + umbral de similitud según `sourceType`, preservando la delimitación de prompts de LAB-114 y el contrato SSE (depende de T028, T029, T030, T032, T036, T037)
- [ ] T039 [US3] Crear prueba de integración WebFlux SSE `CHATT/ChatIntentRoutingIntegrationTests.java` verificando flujo completo `POST /api/chat` (`sources`, `token`, `done`) para `POLICY`, `PRODUCT`, `ORDER`, `SmallTalk`, cambio de intención multi-turno e interruptor `enabled = false` (depende de T038)

**Checkpoint**: Flujo extremo a extremo del chat enrutado por intención operativo y compatible con SSE y citas existentes.

---

## Phase 6: User Story 4 — Observabilidad, Degradación Controlada y Gates CI (Priority: P2)

**Goal**: Garantizar resiliencia con timeout/fallback sin errores `500`, emitir métricas Micrometer acotadas y atributos Langfuse OTLP preparados para `LAB-121`, y verificar todos los gates de CI de `shoplab-chat-service` sin Ollama real.

**Independent Test**: Simular excepción y timeout del clasificador verificando degradación controlada a `KNOWLEDGE`, inspeccionar `MeterRegistry` y `TurnTrace` en pruebas unitarias/integración y ejecutar `./mvnw clean verify` en `shoplab-chat-service/` con cobertura JaCoCo ≥ 80 %.

### Tests for User Story 4 ⚠️

> **NOTE: Escribir estas pruebas primero y verificar que fallen antes de implementar.**

- [ ] T040 [P] [US4] Crear pruebas en `CHATT/ChatIntentMetricsTracingTests.java` verificando contadores/temporizadores `shoplab.chat.intent.*` con etiquetas acotadas y los atributos OTLP en `TurnTrace` (`intent`, `intent_confidence`, `intent_classifier`, `intent_fallback`, `filter_source_type`, `filter_applied`, `filter_relaxed`)
- [ ] T041 [P] [US4] Crear pruebas de resiliencia en `CHATT/application/usecase/StreamChatIntentFallbackTests.java` simulando excepción y timeout (`> classifier-timeout`) de `IntentClassifierPort`, comprobando degradación controlada a `KNOWLEDGE` sin devolver `500`

### Implementation for User Story 4

- [ ] T042 [US4] Reforzar en `CHAT/application/usecase/StreamChatUseCase.java` el `timeout(classifierTimeout)` y `.onErrorResume(...)` de `IntentClassifierPort` con respaldo a `KNOWLEDGE` y registro seguro con `SecureLogger` sin texto del mensaje (depende de T038, T041)
- [ ] T043 [P] [US4] Ampliar `CHAT/application/port/out/ChatMetricsPort.java` y `CHAT/infrastructure/out/metrics/MicrometerChatMetrics.java` con `shoplab.chat.intent.classifications`, `shoplab.chat.intent.filter.relaxations` y `shoplab.chat.intent.classification.duration` según [contracts/configuration-observability.md](contracts/configuration-observability.md) (depende de T040)
- [ ] T044 [P] [US4] Ampliar `CHAT/application/port/out/TurnTrace.java` y `CHAT/infrastructure/out/tracing/LangfuseChatTrace.java` con los atributos aditivos de intención y filtros en los spans `chat-turn` y `retrieval` (depende de T040)
- [ ] T045 [US4] Ejecutar `./mvnw clean verify` en `shoplab-chat-service/` verificando pruebas unitarias, WireMock, consumidor SCC, WebFlux SSE, Checkstyle, PMD, ArchUnit, BlockHound y cobertura JaCoCo ≥ 80 % (depende de T039, T042, T043, T044)
- [ ] T046 [P] [US4] Auditar logs y salidas de `/actuator/prometheus` en `shoplab-retrieval-service` y `shoplab-chat-service` comprobando cero exposición de textos de mensajes de clientes, números de pedido o secretos (Constitución VI, SC-007)

**Checkpoint**: Ambos microservicios cumplen todos los gates deterministas de CI, observabilidad y resiliencia.

---

## Phase 7: Polish, Entornos, Validación E2E y No Regresión F2

**Purpose**: Configuración en entornos, documentación operativa, batería `requests.http`, validación E2E real con `bge-m3` + `shoplab-eval` F2 y cierre coordinado entre repositorios.

- [ ] T047 [P] Exponer opcionalmente `SHOPLAB_CHAT_INTENT_ROUTING_ENABLED` (default `true`) en `shoplab-helpdesk/infra/docker-compose.yml` (servicio `chat-service`) y en `shoplab-infra/apps/chat-service/base/configmap.yaml`
- [ ] T048 [P] Actualizar `shoplab-helpdesk/docs/chat-streaming.md` y `shoplab-helpdesk/docs/mapa-servicios.md` documentando el enrutado por intención, propiedades `SHOPLAB_CHAT_INTENT_ROUTING_*`, métricas Prometheus, atributos Langfuse y parámetros de filtro en `/api/knowledge/search`
- [ ] T049 [P] Generar `specs/LAB-36-intent-metadata-filters/requests.http` cubriendo todos los FR y escenarios (`POLICY`, `PRODUCT`, `ORDER`, filtros válidos, lista vacía `200`, `422 SLHD_RETR_00014`, `SmallTalk`, cambio de intención multi-turno) conforme a la regla `http-test-requests` del repositorio
- [ ] T050 Ejecutar la validación E2E completa de [quickstart.md](quickstart.md) contra Docker Compose local con el catálogo de 32.951 productos y las 24 políticas/FAQs (`bge-m3` y `llama3.2:3b`), verificar métricas en Prometheus y trazas en Langfuse, y registrar evidencias en `specs/LAB-36-intent-metadata-filters/validation.md` (depende de T024, T045, T047)
- [ ] T051 Ejecutar la suite de evaluación RAG de F2 (`uv run python -m shoplab_eval retrieval` y `quality`) en `../shoplab-eval` comparando contra el baseline previo a LAB-36 para confirmar 0 % de degradación (Constitución V, SC-005), registrando resultados en `specs/LAB-36-intent-metadata-filters/validation.md` (depende de T050)
- [ ] T052 [P] Revisar [checklists/requirements.md](checklists/requirements.md) y evaluar si corresponde documentar la decisión en `shoplab-helpdesk/docs/adr/0037-filtros-por-metadatos-segun-intencion.md`
- [ ] T053 APROBACIÓN Abrir y fusionar los Pull Requests coordinados en orden (`shoplab-contracts` → `shoplab-retrieval-service` → `shoplab-chat-service` → `shoplab-infra` → `shoplab-helpdesk`) con títulos Conventional Commits `type(scope): [LAB-36] ...` y checks de CI en verde (depende de T048, T049, T051, T052)
- [ ] T054 Verificar cierre de criterios de aceptación de Jira `LAB-36` y limpieza final del árbol de trabajo (`git status --short`)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Phase 1 (Setup)**: Sin dependencias — inicia de inmediato (`T001`–`T004`).
- **Phase 2 (Foundational)**: Depende de Phase 1 — **BLOQUEA** todas las historias de usuario (`T005`–`T013`).
- **Phase 3 (`US2` — `VectorStore` filtrado en `retrieval-service`)**: Depende de Phase 2 (`T007`, `T008`, `T009`, `T010`, `T011`). Entrega stubs de contrato en `T024`.
- **Phase 4 (`US1` — Clasificador de intención en `chat-service`)**: Depende de Phase 2 (`T012`, `T013`). Puede ejecutarse **en paralelo** con Phase 3.
- **Phase 5 (`US3` — Enrutado del chat y contrato SSE)**: Depende de Phase 3 (`T007`, `T024` para pruebas de consumidor SCC) y Phase 4 (`T028`, `T029`, `T030`).
- **Phase 6 (`US4` — Observabilidad, resiliencia y gates CI)**: Depende de Phase 5 (`T038`, `T039`).
- **Phase 7 (Polish, Entornos y Validación E2E)**: Depende de Phase 3 (`T024`) y Phase 6 (`T045`, `T046`).

```mermaid
flowchart LR
    P1["Phase 1: Setup (T001-T004)"] --> P2["Phase 2: Foundational (T005-T013)"]
    P2 --> US2["Phase 3: US2 VectorStore Filtrado (T014-T024)"]
    P2 --> US1["Phase 4: US1 Clasificador Intencion (T025-T030)"]
    US2 --> US3["Phase 5: US3 Enrutado Chat SSE (T031-T039)"]
    US1 --> US3
    US3 --> US4["Phase 6: US4 Observabilidad y Resiliencia (T040-T046)"]
    US4 --> P7["Phase 7: Entornos y Validacion E2E F2 (T047-T054)"]
```

### User Story Dependencies

- **US2 (P1)**: Desbloqueada inmediatamente tras Phase 2; entrega filtrado validado en `retrieval-service` reutilizable por cualquier cliente.
- **US1 (P1)**: Desbloqueada tras Phase 2; independiente de `retrieval-service` gracias a `IntentClassifierPort` y `IntentFilterMapper`.
- **US3 (P1)**: Integra `US1` y `US2` en `chat-service` verificando contratos consumidor/productor, SSE, citas y memoria multi-turno.
- **US4 (P2)**: Completa resiliencia ante fallos del clasificador, métricas Prometheus, atributos Langfuse y gates finales de `chat-service`.

### Within Each User Story

- Escribir pruebas (`Tests` ⚠️) primero y confirmar fallo antes de la implementación.
- Modelos, constantes y validadores antes de puertos y casos de uso.
- Casos de uso antes de adaptadores HTTP/persistencia y controladores.
- Contratos Spring Cloud Contract productor (`T023`–`T024`) antes del consumidor (`T034`).

### Parallel Opportunities

- **Phase 1**: `T002`, `T003` y `T004` en paralelo tras `T001`.
- **Phase 2**: `T009`, `T010`, `T011`, `T012` y `T013` en paralelo tras `T005`/`T008`.
- **Phase 3 (`US2`) & Phase 4 (`US1`)**: Ambas fases pueden avanzar simultáneamente en repositorios distintos (`shoplab-retrieval-service` y `shoplab-chat-service`); dentro de `US2`, `T014`, `T015` y `T016` corren en paralelo; dentro de `US1`, `T025` y `T026` corren en paralelo.
- **Phase 5 (`US3`)**: `T031`, `T032`, `T033` y `T034` en paralelo.
- **Phase 6 (`US4`)**: `T040` y `T041` en paralelo; luego `T043`, `T044` y `T046` en paralelo.
- **Phase 7**: `T047`, `T048`, `T049` y `T052` en paralelo.

---

## Parallel Example

### Foundational (tras `T005`–`T008`)

```text
Paralelo en retrieval-service y chat-service:
- T009: Modelos/enums y RetrievalConstants en RETR/domain/model/
- T010: SLHD_RETR_00014 en ResponseCodeEnum.java y GlobalExceptionHandler.java
- T011: RetrievalFilterProperties.java y application.yml
- T012: Modelos/enums y IntentClassifierPort.java en CHAT/
- T013: IntentRoutingProperties.java y application.yml
```

### Fases paralelas por servicio (`US2` + `US1`)

```text
Stream A (shoplab-retrieval-service — US2):
- T014, T015, T016 en paralelo -> T017 -> T018 -> T019 -> T020 -> T021 -> T022 -> T023 -> T024

Stream B (shoplab-chat-service — US1):
- T025, T026 en paralelo -> T027 -> T028 -> T029 -> T030
```

---

## Implementation Strategy

### MVP First (Phases 1–5)

1. Completar **Phase 1 (Setup)** y **Phase 2 (Foundational)** publicando `shoplab-contracts` y validando `V7`.
2. Ejecutar **Phase 3 (`US2`)** y **Phase 4 (`US1`)** en paralelo hasta dejar el `VectorStore` filtrado y el clasificador unitariamente en verde.
3. Completar **Phase 5 (`US3`)** integrando `StreamChatUseCase` y `HttpKnowledgeContextAdapter`.
4. **STOP y VALIDAR**: Confirmar `ChatIntentRoutingIntegrationTests` y `RetrievalFilterContractConsumerTests` en verde.

### Incremental Delivery

1. Añadir **Phase 6 (`US4`)**: timeout/respaldo del clasificador, métricas Micrometer, atributos Langfuse OTLP y `./mvnw clean verify` en `shoplab-chat-service`.
2. Completar **Phase 7**: configuración opcional, documentación, `requests.http`, validación E2E con los 32.951 productos, evaluación `shoplab-eval` F2 sin regresión y PRs coordinados.

---

## Notes

- **[P]** indica ausencia de dependencias de archivos entre tareas simultáneas.
- Todas las tareas Java deben respetar líneas ≤ 121 caracteres, cero `.block()` en flujos WebFlux (JDBC vía `BlockingCalls`), Checkstyle, PMD, ArchUnit, BlockHound y JaCoCo ≥ 80 %.
- No modificar `shoplab-gateway`, `shoplab-frontend`, `shoplab-ingest` ni `shoplab-catalog-service`: quedan fuera del alcance de LAB-36.
- La interfaz `IntentClassifierPort` queda lista para que `LAB-121` conecte `ml-service` (`LAB-120`) sin cambios en el dominio ni en el contrato de filtros.
