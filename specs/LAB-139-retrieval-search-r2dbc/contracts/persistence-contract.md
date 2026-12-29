# Contrato de persistencia, búsqueda, embeddings y configuración: LAB-139

Este contrato completa el de [LAB-138](../LAB-138-retrieval-documents-r2dbc/contracts/persistence-contract.md) y cierra
la migración a R2DBC de `shoplab-retrieval-service`. **No cambia ningún contrato HTTP, DTO REST, esquema OpenAPI ni
`shoplab-contracts`.**

## 1. Contratos HTTP preservados sin cambios

| Endpoint | Caso de uso | Contrato esperado |
| --- | --- | --- |
| `GET /api/knowledge/search` | `SearchChunksUseCase` (`VECTOR` y `HYBRID`) | Respuesta byte a byte idéntica sin `searchMode` o con `VECTOR`; campos híbridos RRF (`mode`, `degraded`, `degradationReason`, `vectorCandidates`, `lexicalCandidates`, `fusedScore`, `branches`) idénticos en `HYBRID`; mismos filtros LAB-36 y errores `422` (`SLHD_RETR_00014`, `SLHD_RETR_00015`) / `503` |
| `GET /api/knowledge/products/search` | `SearchProductsUseCase` (`VECTOR` y `HYBRID`) | Mismos campos, filtros de catálogo (`category`, `minPrice`, `maxPrice`, `inStock`), RRF y códigos de error |
| `/api/documents`, `/api/knowledge/catalog/sync*` | Casos de uso de LAB-138 | Sin cambios |
| Herramienta MCP de búsqueda | **N/A** | `shoplab-retrieval-service` no tiene servidor MCP aún (LAB-129 FR-025); cuando se añada consumirá `SearchChunksServicePort` |

## 2. Puertos de salida cubiertos en LAB-139 (`application/port/out`)

| Puerto | Operaciones | Implementación `mode=r2dbc` (defecto) | Implementación `mode=jdbc` (vuelta atrás 1 release) | Transacción + `SET LOCAL` (`r2dbc`) | Al cancelar (`r2dbc`) |
| --- | --- | --- | --- | --- | --- |
| `KnowledgeVectorSearchPort` | `search(query, model, limit)`, `search(query, model, limit, filters)` | `R2dbcKnowledgeVectorSearchAdapter` (`..persistence`) | `JdbcKnowledgeVectorSearchAdapter` (`..persistence.jdbc`, condicional `jdbc`) | Sí: `SET LOCAL` literales (`hnsw.iterative_scan=relaxed_order`, `hnsw.ef_search=<cfg>`, `statement_timeout=<branchTimeout>`) | `Wrapped.unwrap()` → `cancelRequest().timeout(2s)` → cierre físico (`timeout(2s)`) → cierre envoltorio (pool invalida) |
| `KnowledgeVectorSearchPort` | `hasChunksFromOtherModels(model)` | `R2dbcKnowledgeVectorSearchAdapter` (`DatabaseClient`) | `JdbcKnowledgeVectorSearchAdapter` | No (lectura puntual) | Se abandona |
| `ProductVectorSearchPort` | `searchProducts(query, model, limit)`, `searchProducts(query, model, limit, filters)` | `R2dbcProductVectorSearchAdapter` (`..persistence`) | `JdbcProductVectorSearchAdapter` (`..persistence.jdbc`, condicional `jdbc`) | Sí: `SET LOCAL` literales (`hnsw.iterative_scan=relaxed_order`, `hnsw.ef_search=<cfg>`, `statement_timeout=<branchTimeout>`) | `Wrapped.unwrap()` → `cancelRequest().timeout(2s)` → cierre físico (`timeout(2s)`) → invalidación en pool |
| `LexicalSearchPort` | `searchKnowledge(...)`, `searchProducts(...)` | `R2dbcLexicalSearchAdapter` (`..persistence`) | `JdbcLexicalSearchAdapter` (`..persistence.jdbc`, condicional `jdbc`) | Sí: `SET LOCAL statement_timeout=<branchTimeout>` | `Wrapped.unwrap()` → `cancelRequest().timeout(2s)` → cierre físico (`timeout(2s)`) → invalidación en pool |
| `EmbeddingPort` | `embed(texts, purpose)`, `modelName()` | `WebClientEmbeddingAdapter` (`..out.embedding`, activo en ambos modos) | El mismo `WebClientEmbeddingAdapter` (no depende de JDBC ni `BlockingCalls`) | N/A (HTTP `WebClient`, `maxInMemorySize = 16 MiB`) | Cancela la petición HTTP en vuelo |

Las consultas cancelables se ejecutan vía `ConnectionFactory.create()` + `Connection.createStatement` (para conservar
`r2dbc-proxy` y permitir `Wrapped.unwrap()` → `cancelRequest()`); `hasChunksFromOtherModels` usa `DatabaseClient`. En
modo `VECTOR`, `SET LOCAL statement_timeout` introduce un límite de 5 s (antes ausente en JDBC; `503 DATABASE_UNAVAILABLE`);
en modo `HYBRID`, `.timeout(branchTimeout)` de `HybridSearchExecutor` vence antes, cancela la sentencia en PostgreSQL y
produce `TimeoutException` (`LEXICAL_TIMEOUT` en la rama léxica).

Todos los errores de base de datos de los adaptadores R2DBC se traducen **fuera** de la transacción vía
`R2dbcPersistenceErrors` a `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, cause)`. Ningún adaptador importa
ni construye `ResponseEntity`. Vectores nulos o de dimensión `!= 1024` lanzan `TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`
antes de adquirir conexión.

## 3. Contrato de `WebClientEmbeddingAdapter` (`EmbeddingPort`)

| Aspecto | Contrato |
| --- | --- |
| Endpoint | `POST {spring.ai.openai.base-url}/embeddings` (mismas propiedades `spring.ai.openai.*` de `application.yml`, `dev` y compose) |
| Códec y timeout | `maxInMemorySize` explícito y acotado a **16 MiB** (`codecs.defaultCodecs().maxInMemorySize(16 * 1024 * 1024)`, soporta lotes de 64 × 1 024 floats ~800 KiB–1,2 MiB sin `DataBufferLimitException`); `spring.ai.openai.timeout` aplicado tanto en Netty `responseTimeout` como en `Mono.timeout(...)` total |
| Cabeceras | `Authorization: Bearer {spring.ai.openai.api-key}`, `Content-Type: application/json`, `x-shoplab-request-id` leído de `GatewayHeaders.REQUEST_ID_CONTEXT_KEY`, `traceparent` única (OTel si `Tracer != NOOP`, manual si `NOOP`) |
| Entrada vacía / Cuerpo | Lista vacía → `Mono.just(List.of())` sin llamada HTTP; si no, `{"model": "<spring.ai.openai.embedding.model>", "input": [...], "user": "purpose:<purpose>"}` |
| Respuesta | Ordenada por `index`, validado `vectors.size() == texts.size()` y `vector.length == 1024` (`EMBEDDING_DIMENSION_MISMATCH`) |
| Errores y logs | Log `WARN` con `status`, `type` y `code` del gateway (nunca textos ni `error.message`); `error.type == "budget_exceeded"` → `EMBEDDING_BUDGET_EXCEEDED`; HTTP `401/403/404/429/5xx` o fallo de red/timeout → `EMBEDDING_SERVICE_UNAVAILABLE`; resto → `EMBEDDING_SERVICE_FAILED` |
| Dependencias y métricas | Se retiran `spring-ai-starter-model-openai`, `spring-ai-bom` y `<spring-ai.version>` de `pom.xml` tras verificar 0 usos restantes (dejan de emitirse observaciones `gen_ai.*` de Spring AI; verificado 0 dependencias en paneles/alertas); nota breve y datada en `docs/adr/0017-embeddings-solo-en-retrieval.md` |

## 4. Contrato de configuración, `DatabaseConfig` y entornos

| Propiedad / Pieza | Modo `r2dbc` (defecto) | Modo `jdbc` (vuelta atrás) |
| --- | --- | --- |
| `shoplab.persistence.mode` (`PersistenceProperties`) | `r2dbc` (case-insensitive; valor inválido impide arrancar nombrando la propiedad; modo logueado al arrancar) | `jdbc` |
| `shoplab.retrieval.search.hnsw-ef-search` (`RetrievalSearchProperties`) | Entero `1..1000`, defecto `40` (igual al defecto de pgvector); aplicado con `SET LOCAL` en cada búsqueda vectorial | No usado por JDBC (o mantenido por compatibilidad sin cambio) |
| Bean `javax.sql.DataSource` | **No existe** (`DatabaseConfig` crea `DriverManagerDataSource` privado sin pool solo para `ModuleSchemaMigrator`, usando `ObjectProvider<JdbcConnectionDetails>` o `DataSourceProperties`) | Creado por `JdbcPersistenceConfig` (`..persistence.jdbc..`) junto con `JdbcTemplate`, `DataSourceTransactionManager` y `TransactionTemplate` |
| `management.endpoint.health.group.readiness.include` | `readinessState,r2dbc` (sin `db`) | `readinessState,r2dbc` |
| `shoplab-infra` (`dev` / `make up`) | **Sin cambios ni PR**: `65b52ed` ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL` hasta LAB-142 | `jdbc` |
| `shoplab-helpdesk/infra/docker-compose.yml` (`make up-all`) | `RETRIEVAL_IMAGE` actualizada a la release de LAB-139 + `R2DBC_URL` (`SHOPLAB_PERSISTENCE_MODE` por defecto `r2dbc`, sobrescribible con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE` para medir JDBC vs R2DBC en LAB-28) | `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc` |

## 5. Contrato de guardas de arquitectura, BlockHound y evaluación

- **ArchUnit (`ArchitectureTests`)**:
  1. `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig"))` — **sin `SpringAiEmbeddingAdapter`**.
  2. Ninguna clase fuera de `..infrastructure.out.persistence.jdbc..` depende de `..infrastructure.out.persistence.jdbc..`.
  3. Prohibido `reactor.core.scheduler.Schedulers` en adaptadores R2DBC (`..infrastructure.out.persistence` fuera de `..jdbc..`) y en `..infrastructure.out.embedding..`.
  4. `BlockingCalls` queda sin llamadores fuera de `..persistence.jdbc..` (listo para borrarse con JDBC en LAB-142).
- **BlockHound**: cero permisos JDBC, cero comodines; retirar `JvmBuiltInsPackageFragmentProvider#findPackage` si ya no
  se requiere al eliminar `openai-java`/`kotlin-reflect`.
- **Evaluación RAG (LAB-28)**: `recall@1/3/5`, `hit@k` y `MRR` sobre `golden.jsonl` **y** `golden-lexical.jsonl --focused`
  (pasando `--kb ../shoplab-helpdesk/data/kb`) en modos `vector` y `hybrid` con `shoplab-eval retrieval` (Ollama +
  `bge-m3`), verificando `retrieval_search_hybrid_degraded_total == 0` en cada pasada híbrida y diff de
  `retrieval-detail.csv`: `r2dbc >= jdbc` y `>= baseline` (`delta >= 0.0000`) registrado en `validation.md` en el mismo
  PR de `shoplab-helpdesk`.
