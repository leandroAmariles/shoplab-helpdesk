# Implementation Plan: Búsqueda vectorial e híbrida con pgvector sobre R2DBC en `retrieval-service`

**Branch**: `feature/LAB-139-retrieval-search-r2dbc` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-139-retrieval-search-r2dbc/spec.md`

## Summary

`shoplab-retrieval-service` completa su migración a R2DBC añadiendo los tres adaptadores reactivos de búsqueda
(`R2dbcKnowledgeVectorSearchAdapter`, `R2dbcProductVectorSearchAdapter` y `R2dbcLexicalSearchAdapter`) con
`DatabaseClient` / `ConnectionFactory` y SQL propio, el códec binario nativo `Vector.of(float[])` (LAB-133 / ADR-0041),
un constructor de filtros compartido libre de `spring-jdbc` (`R2dbcChunkFilterSql`), `SET LOCAL` por transacción de
`hnsw.ef_search` (propiedad configurable con defecto `40`), `hnsw.iterative_scan = relaxed_order` y `statement_timeout`,
y cancelación real en PostgreSQL mediante `R2dbcCancellableSearch` desenvolviendo `PooledConnection → r2dbc-proxy →
PostgresqlConnection` para invocar `cancelRequest()` y descartar la conexión física (LAB-134 / LAB-137 D-3). Además,
por decisión del coordinador, sustituye `SpringAiEmbeddingAdapter` (`BlockingCalls`) por `WebClientEmbeddingAdapter`
reactivo (retirando `spring-ai-starter-model-openai` y `spring-ai-bom` tras verificar que nada más los usa, y anotando
`docs/adr/0017-embeddings-solo-en-retrieval.md`), pasa los 3 adaptadores JDBC de búsqueda a condicionales detrás de
`shoplab.persistence.mode=jdbc`, alinea `DatabaseConfig` + `JdbcPersistenceConfig` + `PersistenceProperties` +
`readiness` (`readinessState,r2dbc`, sin bean `DataSource` en `r2dbc`) al patrón de LAB-136, retira
`SpringAiEmbeddingAdapter` de las exclusiones de ArchUnit dejando `BlockingCalls` usado solo desde `..persistence.jdbc..`,
y documenta el criterio MCP como N/A (sin servidor MCP en el servicio). `shoplab-infra` ya fija `jdbc` en `dev` desde
LAB-138 (`65b52ed`), por lo que la implementación toca únicamente `1) shoplab-retrieval-service` → `2) shoplab-helpdesk`
(compose, nota en ADR-0017 y comparación de métricas LAB-28 en `validation.md` en el mismo PR). Todas las decisiones
están en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21 (`shoplab-retrieval-service`), Python 3 / `uv` (`shoplab-eval` solo para medición LAB-28),
YAML (`shoplab-helpdesk/infra/docker-compose.yml`).

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux, Actuator, Validation, Data R2DBC, `r2dbc-postgresql` 1.1.3 en
`compile`, `r2dbc-pool` 1.0.2, `r2dbc-proxy` 1.1.7, `spring-boot-starter-opentelemetry` con OTLP apagado, `scram` 3.3 por
CVE-2026-53712; JDBC + Flyway conservados para migraciones y modo `jdbc`). Se retiran `spring-ai-starter-model-openai` y
`spring-ai-bom` al migrar `EmbeddingPort` a `WebClient` (tras verificar cero usos restantes). En pruebas:
`spring-boot-testcontainers`, `testcontainers-postgresql`, `testcontainers-r2dbc`, `opentelemetry-sdk-testing`,
`reactor-test`, `blockhound`, `archunit-junit5`, `wiremock-standalone`, `spring-cloud-starter-contract-verifier`.

**Storage**: PostgreSQL 16 + pgvector (`pgvector/pgvector:0.8.7-pg16`), esquema `retrieval` (`search_path:
retrieval,public`). **Sin cambios ni migraciones de esquema** (`V1`–`V8` intactas).

**Testing**: JUnit 5, `StepVerifier` con plazo, Testcontainers (`ReactivePersistenceIntegrationTestBase` + `SharedPostgres`),
`EXPLAIN` sobre índices HNSW/GIN, `pg_stat_activity` determinista para cancelación, WireMock, Spring Cloud Contract,
BlockHound sin permisos JDBC, ArchUnit (`ReactivePersistenceArchitectureRules`), JaCoCo `>= 80 %`, Checkstyle y PMD; más
medición RAG de LAB-28 (`shoplab-eval retrieval`) en local contra Ollama + `bge-m3`.

**Target Platform**: contenedor Linux; `docker compose` local (`make up-all`, `retrieval-service` en `r2dbc`) y k3s local
(`make up` / `dev`, `retrieval-service` en `jdbc` hasta LAB-142).

**Project Type**: microservicio Spring WebFlux existente (`shoplab-retrieval-service`) + compose/ADR/evidencia
(`shoplab-helpdesk`).

**Performance Goals**: no degradar `recall@k` ni `MRR` de LAB-28 respecto a JDBC; cancelación de consulta reflejada en
`pg_stat_activity` en `< 2 s`; medición global de latencia/carga queda para LAB-141.

**Constraints**: cero `.block()` en producción; cero `BlockingCalls` ni `Schedulers.boundedElastic()` fuera de
`..persistence.jdbc..`; cero bean `DataSource` en modo `r2dbc`; sin cambios de contrato HTTP, `shoplab-contracts`,
migraciones Flyway ni `shoplab-infra`; no crear servidor MCP.

**Scale/Scope**: dos repositorios (`shoplab-retrieval-service` y `shoplab-helpdesk`; `shoplab-infra` sin cambios); 3
adaptadores R2DBC de búsqueda, 1 adaptador reactivo de embeddings, 1 constructor de filtros sin `spring-jdbc`, 1 ayudante
de cancelación real, alineación de `DatabaseConfig`/`JdbcPersistenceConfig`/`PersistenceProperties` y actualización de
pruebas de integración existentes que inyectaban `JdbcTemplate`.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: `shoplab-retrieval-service` ya está extraído (ADR-0031, ADR-0033) |
| II. Hexagonal y dominio puro | PASS: puertos, dominio, casos de uso y controladores sin cambios; los adaptadores R2DBC y `WebClientEmbeddingAdapter` viven exclusivamente en `infrastructure/out` |
| III. Identificadores en inglés y errores tipados | PASS: identificadores Java en inglés; errores de BD traducidos vía `R2dbcPersistenceErrors` (`DATABASE_UNAVAILABLE`) y embeddings vía códigos `EMBEDDING_*`, sin `ResponseEntity` en adaptadores |
| IV. Pruebas primero y cobertura (NON-NEGOTIABLE) | PASS: pruebas de adaptadores con `StepVerifier`, `EXPLAIN` HNSW/GIN, `SET LOCAL` aislado, `pg_stat_activity` determinista + reutilización segura, paridad JDBC vs R2DBC, `WebClientEmbeddingAdapter` con WireMock, contratos sin cambios, BlockHound y ArchUnit; JaCoCo `>= 80 %` |
| V. Evaluación RAG | PASS: comparación obligatoria de `recall@k` y `MRR` (LAB-28, `shoplab-eval retrieval`) entre `jdbc` y `r2dbc` en `vector` y `hybrid` sobre el golden dataset, registrada en `validation.md` en el mismo PR |
| VI. Observabilidad y secretos | PASS: `r2dbc-proxy` + OTel (OTLP apagado) conservado en las consultas cancelables (spans `r2dbc.query` sin valores de parámetros), `requestId` y `traceparent` única hacia el gateway de embeddings, sin loguear texto de consultas ni cuerpos de error, `readiness` con `r2dbc` |
| VII. Simplicidad y decisiones documentadas | PASS: sigue ADR-0041, ADR-0038, ADR-0024 y patrón LAB-136; el paso de `EmbeddingPort` de Spring AI a `WebClient` se documenta con una nota breve y datada en ADR-0017 |
| Arranque local (`make up-all` / `make up`) | PASS: `make up-all` corre `retrieval-service` en `r2dbc` con Ollama + `bge-m3`; `make up` mantiene `dev` en `jdbc` sin pasadas extra |

**Re-check tras el diseño**: sin desviaciones ni violaciones de la constitución.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-139-retrieval-search-r2dbc/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── persistence-contract.md
├── checklists/
│   └── requirements.md
├── tasks.md
└── validation.md          # lo crea la implementación (incluye métricas LAB-28)
```

No hay `requests.http`: la historia no añade ni modifica endpoints HTTP.

### Source Code (dos repositorios; `shoplab-infra` sin cambios)

```text
shoplab-retrieval-service/
├── pom.xml                                                                                # retirar spring-ai-starter-model-openai, spring-ai-bom y <spring-ai.version> tras verificar 0 usos
├── README.md                                                                              # documentar modo jdbc|r2dbc, hnsw.ef_search y vuelta atrás
├── src/main/
│   ├── resources/
│   │   └── application.yml                                                                # readinessState,r2dbc (sin db); shoplab.retrieval.search.hnsw-ef-search (defecto 40)
│   └── java/com/shoplab/retrieval/
│       ├── config/
│       │   ├── PersistenceProperties.java                                                 # nuevo (patrón LAB-136): valida shoplab.persistence.mode=jdbc|r2dbc y loguea modo al arrancar
│       │   ├── RetrievalSearchProperties.java                                             # nuevo: shoplab.retrieval.search.hnsw-ef-search (1..1000, defecto 40)
│       │   ├── OpenAiEmbeddingClientProperties.java                                       # nuevo: enlaza spring.ai.openai.* para WebClientEmbeddingAdapter
│       │   └── RetrievalEmbeddingConfig.java                                              # registra PersistenceProperties, RetrievalSearchProperties, OpenAiEmbeddingClientProperties y bean WebClient de embeddings
│       ├── shared/config/
│       │   └── DatabaseConfig.java                                                        # alineado a LAB-136: DriverManagerDataSource privado solo para ModuleSchemaMigrator; CERO bean DataSource en r2dbc
│       └── infrastructure/out/
│           ├── embedding/
│           │   ├── WebClientEmbeddingAdapter.java                                         # nuevo (reemplaza SpringAiEmbeddingAdapter): WebClient reactivo, sin BlockingCalls ni boundedElastic
│           │   └── dto/                                                                   # DTOs explícitos OpenAI request/response/error (sin Map<String, Object>)
│           └── persistence/
│               ├── R2dbcCancellableSearch.java                                            # nuevo: Mono.usingWhen + transacción + SET LOCAL + Wrapped.unwrap() -> cancelRequest() -> close físico -> invalidación pool
│               ├── R2dbcChunkFilterSql.java                                               # nuevo: predicados ADR-0017 / LAB-36 con $n y ANY($n), sin spring-jdbc
│               ├── R2dbcSearchRowMapper.java                                              # nuevo: mapeo común Readable -> SearchResult / ProductSearchResult + formato producto
│               ├── R2dbcKnowledgeVectorSearchAdapter.java                                 # nuevo (mode=r2dbc): KnowledgeVectorSearchPort
│               ├── R2dbcProductVectorSearchAdapter.java                                   # nuevo (mode=r2dbc): ProductVectorSearchPort
│               ├── R2dbcLexicalSearchAdapter.java                                         # nuevo (mode=r2dbc): LexicalSearchPort
│               └── jdbc/
│                   ├── JdbcPersistenceConfig.java                                         # nuevo (patrón LAB-136, mode=jdbc): HikariDataSource, JdbcTemplate, DataSourceTransactionManager, TransactionTemplate
│                   ├── JdbcKnowledgeVectorSearchAdapter.java                              # añadir @ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")
│                   ├── JdbcProductVectorSearchAdapter.java                                # añadir @ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")
│                   └── JdbcLexicalSearchAdapter.java                                      # añadir @ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")
└── src/test/java/com/shoplab/retrieval/
    ├── ArchitectureTests.java                                                             # quitar SpringAiEmbeddingAdapter de exclusiones; prohibir Schedulers en R2DBC y embedding
    ├── ServiceHttpBehaviourTests.java                                                     # actualizar components.db -> components.r2dbc
    ├── blockhound/
    │   ├── HelpdeskBlockHoundIntegration.java                                             # verificar retirada de JvmBuiltInsPackageFragmentProvider al salir openai-java
    │   └── BlockHoundDetectionTests.java                                                  # actualizar comprobación de permisos exactos
    ├── config/
    │   ├── PersistencePropertiesTests.java                                                # nuevo: validación de modo (jdbc|r2dbc, case-insensitive, error en inválido)
    │   └── RetrievalSearchPropertiesTests.java                                            # nuevo: validación hnsw-ef-search (defecto 40, rango 1..1000)
    ├── infrastructure/out/
    │   ├── embedding/
    │   │   └── WebClientEmbeddingAdapterTests.java                                        # nuevo (reemplaza SpringAiEmbeddingAdapterTests): WireMock, headers, errores, 1024-dim, cancelación, BlockHound
    │   └── persistence/
    │       ├── R2dbcChunkFilterSqlTests.java                                              # nuevo: unitarias de predicados y parámetros $n
    │       ├── R2dbcKnowledgeVectorSearchAdapterIntegrationTests.java                     # nuevo: vectorial, filtros, SET LOCAL sin fuga en pool=1, errores, spans r2dbc.query
    │       ├── R2dbcProductVectorSearchAdapterIntegrationTests.java                       # nuevo: productos, filtros precio/stock/categoría, SET LOCAL sin fuga
    │       ├── R2dbcLexicalSearchAdapterIntegrationTests.java                             # nuevo: FTS, tildes, hostiles, degradado queryVector==null, statement_timeout
    │       ├── R2dbcVectorSearchPlanIntegrationTests.java                                 # nuevo: EXPLAIN verificando chunk_knowledge_embedding_hnsw_idx, chunk_product_embedding_hnsw_idx y chunk_lexical_tsv_gin_idx
    │       ├── R2dbcSearchCancellationIntegrationTests.java                               # nuevo: pg_stat_activity determinista bajo bloqueo, reutilización (>= 50 ciclos), cancelación HTTP VECTOR y HYBRID
    │       ├── SearchParityJdbcVsR2dbcIntegrationTests.java                               # nuevo: paridad automatizada JDBC vs R2DBC (VECTOR, filtrada, HYBRID en conocimiento y productos)
    │       ├── PersistenceModeRollbackIntegrationTests.java                               # actualizado: 8 beans JDBC vs 8 beans R2DBC, cero bean DataSource en r2dbc, arranque producción sin @ServiceConnection
    │       ├── (pruebas existentes adaptadas de JdbcTemplate a DatabaseClient / local)    # CatalogFlow, DocumentUpload, EmbeddingFlow, IndexingAcrossInstances, IngestDocumentFlow, FlywayBeforePool, BatchVectorWriteComparison, R2dbc*AdapterIntegrationTests, schema/*
    │       └── jdbc/                                                                      # añadir shoplab.persistence.mode=jdbc a JdbcFilteredVectorStore, JdbcHybridFiltered, JdbcLexicalSearchAdapter

shoplab-helpdesk/
├── docs/adr/0017-embeddings-solo-en-retrieval.md                                          # nota breve y datada sobre sustitución de Spring AI EmbeddingModel por WebClient (sin reescribir ADR)
├── infra/docker-compose.yml                                                               # bump RETRIEVAL_IMAGE a la release de LAB-139 (y R2DBC_URL si no entró con LAB-138)
└── specs/LAB-139-retrieval-search-r2dbc/
    ├── tasks.md                                                                           # marcar tareas completadas al cierre
    └── validation.md                                                                      # evidencia de pruebas, EXPLAIN, pg_stat_activity, métricas LAB-28 (JDBC vs R2DBC) y make up-all / make up
```

**Structure Decision**: se mantiene exactamente el paquete `com.shoplab.retrieval.infrastructure.out.persistence` para los
adaptadores R2DBC (coherente con los 5 adaptadores creados en LAB-138 en `origin/main` `767a79c`) y
`..infrastructure.out.persistence.jdbc` para todo el código JDBC heredado (`JdbcPersistenceConfig`, 8 adaptadores JDBC,
`ChunkFilterSql` y `VectorLiteral`), listo para borrarse entero en LAB-142 junto con `BlockingCalls`.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 0 | `shoplab-helpdesk` *(este PR)* | Especificación, plan, contratos y tareas en `specs/LAB-139-retrieval-search-r2dbc/` | Solo documentación |
| 1 | `shoplab-retrieval-service` | 3 adaptadores R2DBC de búsqueda, `R2dbcChunkFilterSql`, `R2dbcCancellableSearch`, `WebClientEmbeddingAdapter` (retirando Spring AI), 3 JDBC de búsqueda condicionales, `DatabaseConfig` sin `DataSource` en `r2dbc` + `JdbcPersistenceConfig` + `PersistenceProperties`, `readinessState,r2dbc`, ArchUnit + pruebas completas y publicación de release | Publica nueva release (`feat`); el despliegue automático en `dev` sigue en `jdbc` gracias al pin de `shoplab-infra` (`65b52ed`, LAB-138) |
| 2 | `shoplab-helpdesk` *(PR de cierre)* | `infra/docker-compose.yml` (nueva `RETRIEVAL_IMAGE` + `R2DBC_URL` si faltara), nota breve y datada en `docs/adr/0017-embeddings-solo-en-retrieval.md`, `validation.md` (incluyendo comparación LAB-28 `recall@k`/`MRR` JDBC vs R2DBC) y `tasks.md` marcado | Local con `make up-all` corre `retrieval-service` 100 % en `r2dbc` con Ollama y `bge-m3`; `make up` mantiene `dev` en `jdbc` hasta LAB-142 |

**`shoplab-infra`**: sin cambios ni PR (`apps/retrieval-service/base/kustomization.yaml` ya declara `R2DBC_URL` y
`SHOPLAB_PERSISTENCE_MODE=jdbc` en `65b52ed`). El orden de activación en `dev` de ADR-0041 (`eval → catalog → chat →
retrieval`) se ejecutará después en LAB-142.

Los repositorios de servicio no están registrados en Orca: durante la implementación se trabaja en worktrees nuevos
creados con `git worktree add` bajo `C:\Users\Leandro\orca\workspaces\shoplab-retrieval-service\`.

**Contratos compartidos afectados**: [contracts/persistence-contract.md](contracts/persistence-contract.md). No cambian
contratos HTTP, `shoplab-contracts`, eventos ni `frontend/`.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| Una cancelación asíncrona de `cancelRequest()` alcanza a la siguiente sentencia de una conexión reutilizada del pool (ADR-0041) | En `R2dbcCancellableSearch`, tras `cancelRequest()`, cerrar la conexión física `PostgresqlConnection.close()` antes de cerrar el envoltorio para que `r2dbc-pool` la invalide; verificar con `>= 50` ciclos en pool pequeño (`max-size = 1`/`2`) |
| `SET LOCAL hnsw.ef_search`, `hnsw.iterative_scan` o `statement_timeout` se filtran entre conexiones o fallan en sesión nueva | Ejecutar sentencias `SET LOCAL` literales desde valores validados dentro de la misma transacción (`rollback` al cerrar) y comprobar con `current_setting(..., true)` en pool de tamaño `1` usando un `ef_search != 40` tras éxito, error y cancelación |
| `EXPLAIN` sobre tabla pequeña elige `Seq Scan`/`Bitmap Index Scan` en HNSW o ignora GIN si se apaga `enable_bitmapscan` | En `R2dbcVectorSearchPlanIntegrationTests`, ejecutar `VACUUM ANALYZE`, apagar `enable_seqscan` + `enable_bitmapscan` + `enable_sort` **solo** para los índices parciales HNSW (incluyendo `sourceType=PRODUCT`), y apagar **solo** `enable_seqscan` para el GIN `chunk_lexical_tsv_gin_idx` (verificando que no entra por `chunk_lexical_pkey`) |
| `WebClientEmbeddingAdapter` falla en lotes reales de 16–64 vectores por el límite de 256 KiB de WebClient (incluso en `dev` con pin `jdbc`) | Fijar explícitamente `maxInMemorySize(16 * 1024 * 1024)` (mismo patrón que `RetrievalIngestConfig`), `Mono.timeout(timeout)` además de `responseTimeout`, y cubrir en `WebClientEmbeddingAdapterTests` un lote WireMock de 64 × 1 024 floats realistas |
| `cancelRequest()` se cuelga abriendo su conexión TCP de cancelación y bloquea el descarte de la conexión | Acotar `cancelRequest()` y `pg.close()` con `.timeout(Duration.ofSeconds(2)).onErrorComplete()` antes de `connection.close()` |
| Eliminar el bean `DataSource` en `r2dbc` rompe pruebas existentes que autowireaban `JdbcTemplate` o `DataSource` | Auditoría completa en `research.md` D-7: migrar esas pruebas (incluido `HybridCorpusFixtures`) a `DatabaseClient` (o `DataSource` local en comparativas/esquema) y fijar `shoplab.persistence.mode=jdbc` en las 3 pruebas JDBC de búsqueda |
| Pruebas con contexto manual sin `@ServiceConnection` intentan conectar a `localhost:5432` (incidente LAB-138) | Toda prueba con contexto propio pasa `spring.datasource.*` y `spring.r2dbc.*` desde `SharedPostgres.instance()` explícitamente (por `Initializer` o argumentos) |
| Duplicación de cabecera `traceparent` hacia LiteLLM o pérdida de `x-shoplab-request-id` en `WebClientEmbeddingAdapter` | Leer `x-shoplab-request-id` de `GatewayHeaders.REQUEST_ID_CONTEXT_KEY`, inyectar `ObjectProvider<Tracer>` para reenviar `traceparent` solo si `Tracer == NOOP`, y comprobar ambas cabeceras con WireMock |
| Regresión silenciosa o degradación híbrida oculta en la evaluación RAG LAB-28 | Batería de paridad automatizada JDBC vs R2DBC (incluyendo `sourceType=PRODUCT`) + medición LAB-28 con `--kb ../shoplab-helpdesk/data/kb` en `golden.jsonl` y `golden-lexical.jsonl --focused`, exigiendo `retrieval_search_hybrid_degraded_total == 0`, pasada baseline previa a LAB-139 y diff de `retrieval-detail.csv` en `validation.md` en el mismo PR |
| Presupuesto de conexiones en pruebas (`MAX_CONNECTIONS = 600`) | Mantener `spring.r2dbc.pool.max-size=3` en `SharedPostgres.Initializer` y reutilizar contextos compartidos; al desaparecer `HikariDataSource` en modo `r2dbc`, la presión de conexiones en pruebas disminuye respecto a LAB-138 |

## Complexity Tracking

Sin violaciones de la constitución. El cambio de `EmbeddingPort` de `Spring AI EmbeddingModel` síncrono a `WebClient`
reactivo (aprobado por el coordinador) simplifica la pila (elimina `spring-ai-starter-model-openai` y `BlockingCalls`
fuera de JDBC) y se documenta con una nota breve y datada en `docs/adr/0017-embeddings-solo-en-retrieval.md`.
