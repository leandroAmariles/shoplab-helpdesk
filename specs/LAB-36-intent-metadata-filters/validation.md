# Validation Evidence: LAB-36 Filtros por metadatos según la intención

**Branch**: `feature/LAB-36-intent-metadata-filters` (en `shoplab-helpdesk`, `shoplab-contracts`, `shoplab-retrieval-service`, `shoplab-chat-service` y `shoplab-infra`)  
**Date**: 2026-12-01  

## Resumen de verificación

Implementación de código, pruebas unitarias/WebFlux/WireMock/SCC productor, métricas, trazas, documentación y
`requests.http` terminados. En local Docker Desktop **no estaba en ejecución**, así que las pruebas con Testcontainers
no corrieron; **sí corrieron en el CI** de los PRs (`pipeline / verify`), ver la sección siguiente. Siguen sin ejecutarse
la publicación de stubs, el consumidor SCC, el E2E y la comparación F2.

## Validado en el CI de los PRs (2026-12-02)

`pipeline / verify` en verde en `shoplab-retrieval-service` #15 y `shoplab-chat-service` #7, con Docker, JaCoCo ≥ 80 %,
Checkstyle, PMD y Qodana. Es la primera ejecución real de `V7`, del SQL filtrado y de las pruebas de integración de chat.
Cuatro defectos que las pruebas locales sin Docker no podían ver, corregidos en esos PRs:

| Defecto | Causa | Corrección |
|---|---|---|
| Búsqueda filtrada siempre fallaba con «database is not available» | El operador JSONB `?` (`metadata ? 'reference_price'`) dentro de `NamedParameterJdbcTemplate` se lee como placeholder posicional y Spring rechaza mezclarlo con los nombrados; el adaptador lo oculta como fallo de base de datos | Se quitó el `?` redundante (`jsonb_typeof(...)` ya lo cubre), también en los predicados de los índices de `V7` |
| `JdbcFilteredVectorStoreIntegrationTests` fallaba al sembrar | `document_index_state_chk` exige `indexed_at` si `index_status = 'INDEXED'` | El fixture lo rellena |
| ~190 pruebas de integración de chat con 500 | Los dobles del puerto de búsqueda solo implementaban la variante sin filtros y el chat ahora llama a la filtrada | `StubKnowledgeContext`, `EmptyKnowledgeContextConfig` y el helper `KnowledgeContexts.answering` |
| `TraceSpecialTurnsIntegrationTests` sin spans | El `InMemorySpanExporter` estático compartido se paraba al cerrar un contexto expulsado de la caché de Spring (más de 32 contextos) | `RecordedSpansConfig` envuelve el exportador con `shutdown()` sin efecto |
| Qodana (`--fail-threshold 0`) | Dos regex de `RuleBasedIntentClassifier` | `[yea]` y un grupo no capturante superfluo fuera |

## Verificado

| Qué | Resultado | Cómo |
|---|---|---|
| T002 — firma de `KnowledgeSearchApi` 1.7.0 | `searchKnowledge(query, limit, sourceType, topics, documentType, category, minPrice, maxPrice, inStock)` | `javap` sobre `~/.m2/.../shoplab-contracts-1.7.0.jar`; `chat-service` compila contra ella |
| T003 — estado de `retrieval-service` | `V6` presente, `SLHD_RETR_00013` era el último código, `JdbcKnowledgeBaseAdapter`, `SearchChunksUseCase`, `SearchProductsUseCase` existentes | lectura del código antes de modificar |
| T004 — flujo vigente de `chat-service` | `StreamChatUseCase`, `SmallTalk`, `ConversationHistory`, `HttpKnowledgeSearchClient` (nombre real del adaptador), `MicrometerChatMetrics`, `LangfuseChatTrace` | lectura del código |
| `retrieval-service`: validador, controladores WebFlux, enum de códigos | 10 + 4 + 1 pruebas en verde | `./mvnw -o test -Dtest=MetadataFilterValidatorTests,KnowledgeFilterControllerTests,ResponseCodeEnumTests` |
| `retrieval-service`: contratos Spring Cloud Contract productor | `RetrievalTest` generado: **12 pruebas en verde**, 13 contratos (incluye los 5 de LAB-36) | `./mvnw -o clean test -Dtest=RetrievalTest` |
| `retrieval-service`: Checkstyle y PMD | 0 violaciones | `./mvnw -o checkstyle:check pmd:check` |
| `chat-service`: clasificador, mapper, historial, enrutado, fallback, métricas, trazas, adaptador HTTP | en verde: `RuleBasedIntentClassifierTests` (23), `IntentFilterMapperTests` (5), `ConversationHistoryIntentTests` (13), `StreamChatIntentRoutingTests` (14), `StreamChatIntentFallbackTests` (5), `ChatIntentMetricsTracingTests` (9), `LangfuseChatTraceIntentTests` (5), `HttpKnowledgeContextAdapterFilterTests` (8) | `./mvnw -o test -Dtest=…` |
| `chat-service`: no regresión del flujo anterior | `StreamChatUseCaseTests` (53) y el resto de las pruebas unitarias en verde con el constructor anterior (sin enrutado) | suite completa: 1052 pruebas, **0 fallos de aserción**; los 188 errores están en 34 clases que cargan `SharedPostgres`/`ApplicationContext` (Docker) |
| `chat-service`: Checkstyle y PMD | 0 violaciones | `./mvnw -o checkstyle:check pmd:check` |

Un fallo real encontrado y corregido durante la verificación: al mover la selección de fragmentos dentro de la búsqueda,
un error del `ContextSelector` se contaba como recuperación fallida (`StreamChatUseCaseTests.aFailureOfTheSelectorIsNotCountedAsAFailedRetrieval`).
El `doOnError` quedó limitado a la búsqueda y la prueba vuelve a pasar.

## No ejecutado / pendiente

| Tarea | Motivo |
|---|---|
| T006 — `./mvnw test` en `shoplab-contracts/generators/java` | El módulo no tiene `mvnw` y offline faltaba `maven-surefire-plugin:3.6.1`. Lo cubre el CI de contracts (`Package Generation Dry-Run` en verde) y la publicación 1.7.0 generó los tres paquetes |
| T007 — publicar `shoplab-contracts` | **Hecho**: release 1.7.0 fusionada y paquete publicado a mano con `Publish Packages` (el job npm falló una vez y pasó al reintentar). La publicación automática queda en contracts #27 |
| T008, T015, T019 — `V7`, SQL filtrado y `EXPLAIN` con `hnsw.iterative_scan` | **Hecho en el CI**: `JdbcFilteredVectorStoreIntegrationTests` pasa contra `pgvector/pgvector:0.8.7-pg16` (V7, filtros `KNOWLEDGE` y `PRODUCT`, precios nulos, `EXPLAIN`) |
| T024 — `./mvnw clean verify` de `retrieval-service` y stubs | `verify` en verde en el CI de #15 (JaCoCo, Checkstyle, PMD, Testcontainers). Falta publicar los stubs `com.shoplab:shoplab-retrieval-service:<versión>:stubs` (**APROBACIÓN**: publica en GitHub Packages) |
| T034 — consumidor SCC (`RetrievalFilterContractConsumerTests`) | Depende de los stubs de T024 |
| T039 — `ChatIntentRoutingIntegrationTests` (SSE completo) | Prueba de integración sobre `SharedPostgres`; no escrita porque no se puede ejecutar |
| T045 — `./mvnw clean verify` de `chat-service` | **Hecho en el CI**: `verify` en verde en #7 (1053 pruebas, JaCoCo ≥ 80 %, Checkstyle, PMD, Qodana) |
| T046 — auditoría de logs y `/actuator/prometheus` | Requiere el stack en marcha; cubierta en parte por `ChatIntentMetricsTracingTests` y `StreamChatIntentFallbackTests` |
| T050, T051 — E2E real con 32.951 productos, `bge-m3` y `shoplab-eval` F2 | Requieren Docker, Ollama y el catálogo indexado; **sin baseline F2 comparado, SC-005 no está verificado** |
| T052 — revisión de `checklists/requirements.md` y decisión sobre ADR-0037 | Pendiente de decisión del equipo |
| T053, T054 — PRs coordinados y cierre en Jira | **APROBACIÓN**; nada de esto está commiteado ni subido salvo la especificación |

## Desviaciones respecto a `tasks.md`

- `HttpKnowledgeContextAdapter` es en el repo `HttpKnowledgeSearchClient`; `KnowledgeController` es `KnowledgeSearchController`;
  `GlobalExceptionHandler` vive en `shared/infrastructure/in/rest/handler/`; las métricas de retrieval se añadieron a
  `EmbeddingMetricsPort`/`MicrometerEmbeddingMetrics`, no a un `RetrievalMetricsPort` nuevo.
- `FilteredSearchQuery` y `FilteredChunkResult` no se crearon: el filtrado reutiliza `SearchResult` y `ProductSearchResult`.
- En `shoplab-infra` no existe `configmap.yaml`; la variable `SHOPLAB_CHAT_INTENT_ROUTING_ENABLED=true` se añadió al
  `configMapGenerator` de `apps/chat-service/base/kustomization.yaml`.
- `StreamChatUseCase` conserva el constructor anterior (sin clasificador) para no tocar las pruebas existentes; con él el
  flujo es exactamente el de antes de LAB-36.

## Reglas a revisar por una persona

- Léxico y reglas de `IntentRoutingConstants` (es/pt): el 90 % de exactitud de SC-001 sobre un conjunto curado propio no se ha medido
  con un conjunto externo.
- Umbral de similitud `0.45` para `PRODUCT` (research.md): validar con `"zapatillas para lluvia"` y `bge-m3` reales.
