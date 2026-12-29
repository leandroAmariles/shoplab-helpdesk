# Implementation Plan: Migración a R2DBC de documentos, indexado, arriendo y sincronización de catálogo en `retrieval-service`

**Branch**: `feature/LAB-138-retrieval-documents-r2dbc` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-138-retrieval-documents-r2dbc/spec.md`

## Summary

`shoplab-retrieval-service` migra a R2DBC los adaptadores de persistencia de `document`, `chunk` (escritura de texto y
vectores), `indexing_lock` y `catalog_sync_run`, conservando los adaptadores JDBC una release tras
`shoplab.persistence.mode=jdbc|r2dbc` (defecto `r2dbc`, ADR-0041) y delimitando la frontera con LAB-139 (búsqueda
vectorial y léxica, `ChunkFilterSql` y `SpringAiEmbeddingAdapter`). Por decisión del coordinador, se extraen los puertos
de búsqueda vectorial (`KnowledgeVectorSearchPort`, `ProductVectorSearchPort`) respaldados por JDBC en
`..infrastructure.out.persistence.jdbc..` hasta LAB-139, mientras los 5 adaptadores R2DBC nuevos viven en
`..infrastructure.out.persistence` protegidos por `ReactivePersistenceArchitectureRules` (LAB-135), por una regla
ArchUnit propia que impide depender de `..persistence.jdbc..` y por BlockHound sin permisos JDBC. `DatabaseConfig` lleva
su propio `@EnableConfigurationProperties(DataSourceProperties.class)` e inyecta `ObjectProvider<JdbcConnectionDetails>`
para arrancar en producción con `ConnectionFactory` presente. La escritura de vectores usa una sentencia `UPDATE ... FROM unnest`
por sublote con `Vector[]` (`FORMAT_BINARY`) y `bindNull` en nulos de los chunks de texto, respetando los límites actuales (`<= 500` conocimiento,
`<= 200` catálogo) y midiendo `saveEmbeddings` completo frente a JDBC (CI `<= 1,25×`, evidencia local estricta `<=` con
`>= 7` iteraciones; plan B `unnest` adoptado por decisión del usuario del 29-12-2026); `R2dbcIndexingLockAdapter` usa el reloj de PostgreSQL y libera en
parada ordenada mediante `SmartLifecycle` sin `.block()`; `SyncCatalogUseCase` usa `Flux.expand` sobre `SyncProgress`
con renovación por lote de 64 embeddings; y `retrieval-service` adopta el stack R2DBC estándar de la plantilla (`r2dbc-proxy`
+ `spring-boot-starter-opentelemetry` con OTLP apagado, LAB-134 SC-003), necesario además para desenvolver proxy y pool
en `cancelRequest()` (LAB-139). `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev`
antes de la release (ADR-0041; `make up` seguirá en `jdbc` hasta LAB-142) y `shoplab-helpdesk` añade `R2DBC_URL` junto
con la nueva `RETRIEVAL_IMAGE` en el mismo commit para verificar en local con `make up-all` (Ollama y `bge-m3`). Todas
las decisiones verificadas están en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21 (`shoplab-retrieval-service`); YAML de Kustomize (`shoplab-infra`) y Docker Compose
(`shoplab-helpdesk`).

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux, Actuator, Validation, Flyway, JDBC conservado para Flyway +
convivencia/búsqueda), Spring AI 2.0.2 (`spring-ai-starter-model-openai`). Nuevas dependencias (versiones del BOM 4.1.2,
sin fijar versión a mano): `spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql` (1.1.3, alcance `compile`),
`io.r2dbc:r2dbc-pool` (1.0.2), `io.r2dbc:r2dbc-proxy` (1.1.7), `spring-boot-starter-opentelemetry`; fijación de seguridad
`com.ongres.scram:scram-client` y `scram-common` a `3.3` (desviación LAB-134 por CVE-2026-53712). En pruebas:
`spring-boot-testcontainers`, `testcontainers-r2dbc` (2.0.5), `opentelemetry-sdk-testing`; ya presentes: `reactor-test`,
`testcontainers-postgresql`, `blockhound` `1.0.18.RELEASE`, `archunit-junit5` `1.4.1`.

**Storage**: PostgreSQL 16 + pgvector (`pgvector/pgvector:0.8.7-pg16`), esquema `retrieval` (`search_path:
retrieval,public`). **Sin cambios ni migraciones de esquema** (`V1`–`V8` intactas).

**Testing**: JUnit 5, `StepVerifier`, Testcontainers (`@ServiceConnection` adoptado de LAB-135 + `SharedPostgres` con
`spring.r2dbc.pool.max-size=3` + arranque de producción sin `@ServiceConnection`), BlockHound (`LauncherSessionListener`),
ArchUnit (`ReactivePersistenceArchitectureRules` + regla de aislamiento `..persistence.jdbc..`), OpenTelemetry
`InMemorySpanExporter`, WireMock, Spring Cloud Contract; JaCoCo `>= 80 %`, Checkstyle y PMD (main y test).

**Target Platform**: contenedor Linux; k3s local (`dev` / `make up`, manteniendo `jdbc` hasta LAB-142) y `docker compose`
local (`make up-all`) con Ollama + `bge-m3` (`r2dbc`).

**Project Type**: microservicio Spring WebFlux existente (`shoplab-retrieval-service`) + configuración de despliegue
(`shoplab-infra`) + compose/documentación (`shoplab-helpdesk`).

**Performance Goals**: `saveEmbeddings` completo sobre un lote de 500 chunks de 1 024 dimensiones en R2DBC frente a
`new JdbcEmbeddingStoreAdapter(jdbcTemplate, transactionTemplate)`: aserción en CI `mediana R2DBC <= 1,25 × mediana JDBC`
(`>= 5` muestras tras calentar) y evidencia estricta local en `validation.md` `mediana R2DBC <= mediana JDBC` (`>= 7`
iteraciones); sincronización de catálogo en `Flux.expand` con como máximo 1 página en vuelo.

**Constraints**: cero `.block()` en código de producción; cero `BlockingCalls` o JDBC en adaptadores R2DBC; sin cambios
de contrato HTTP ni pantalla LAB-25; sin tocar migraciones Flyway ni `shoplab-contracts`; búsqueda (`KnowledgeVectorSearchPort`,
`ProductVectorSearchPort`, `LexicalSearchPort`, `ChunkFilterSql`) y `SpringAiEmbeddingAdapter` pasan a LAB-139.

**Scale/Scope**: tres repositorios (`shoplab-infra`, `shoplab-retrieval-service`, `shoplab-helpdesk`); 5 adaptadores
R2DBC nuevos, 2 puertos de búsqueda extraídos, 1 caso de uso refactorizado a `Flux.expand` (`SyncCatalogUseCase`); cero
endpoints HTTP nuevos o modificados.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: `shoplab-retrieval-service` ya está extraído (ADR-0031, ADR-0033, LAB-129) |
| II. Hexagonal y dominio puro | PASS: el dominio no cambia; la separación de puertos de búsqueda refuerza fronteras limpias y los adaptadores R2DBC viven exclusivamente en `infrastructure/out/persistence` detrás de puertos de salida |
| III. Identificadores en inglés y errores tipados | PASS: todos los identificadores Java en inglés; errores de BD traducidos a `TechnicalException(DATABASE_UNAVAILABLE)` y dimensión inválida a `EMBEDDING_DIMENSION_MISMATCH`, sin `ResponseEntity` en adaptadores |
| IV. Pruebas primero y cobertura (NON-NEGOTIABLE) | PASS: base `@ServiceConnection` de LAB-135, arranque sin `@ServiceConnection`, `StepVerifier` + rollback + concurrencia con barrera + contrapresión + comparación 500 chunks + spans/correlación + BlockHound + ArchUnit; cobertura JaCoCo `>= 80 %` |
| V. Evaluación RAG | N/A: no cambian búsqueda, prompts, chunking ni embeddings (la paridad de búsqueda corresponde a LAB-139) |
| VI. Observabilidad y secretos | PASS: `r2dbc-proxy` + `spring-boot-starter-opentelemetry` (OTLP apagado por defecto), verificación del span `query` de `r2dbc-proxy`, cabecera `traceparent` única hacia `catalog-service` y `requestId` en MDC, salud `readiness` con `r2dbc`, sin loguear texto de chunks ni secretos en código |
| VII. Simplicidad y decisiones documentadas | PASS: sigue ADR-0017, ADR-0033 y ADR-0041 (reconociendo la desviación temporal en `SpringAiEmbeddingAdapter` hasta LAB-139); sin ORM ni cambios de esquema |
| Arranque local (`make up-all` / `make up`) | PASS: añadir `R2DBC_URL` junto al bump de `RETRIEVAL_IMAGE` en `infra/docker-compose.yml` mantiene `make up-all` funcionando con Ollama y `bge-m3` en `r2dbc`, mientras `make up` (clúster) permanece en `jdbc` hasta LAB-142 |

**Re-check tras el diseño**: sin cambios. La desviación temporal respecto a ADR-0041 §5 (`BlockingCalls` en
`SpringAiEmbeddingAdapter` hasta LAB-139) queda documentada en `research.md` D-7 por decisión del coordinador.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-138-retrieval-documents-r2dbc/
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
└── validation.md          # lo crea la implementación
```

No hay `requests.http`: la historia no añade ni modifica endpoints HTTP.

### Source Code (tres repositorios)

```text
shoplab-infra/
└── apps/retrieval-service/base/
    └── kustomization.yaml                                                                 # +SHOPLAB_PERSISTENCE_MODE=jdbc (ADR-0041, antes de release)

shoplab-retrieval-service/
├── pom.xml                                                                                # +R2DBC, r2dbc-postgresql, r2dbc-pool, r2dbc-proxy, opentelemetry, scram 3.3, testcontainers-r2dbc, opentelemetry-sdk-testing
├── src/main/
│   ├── resources/
│   │   └── application.yml                                                                # +spring.r2dbc.*, shoplab.persistence.mode, readiness r2dbc,db, otlp metrics off
│   └── java/com/shoplab/retrieval/
│       ├── application/
│       │   ├── port/out/
│       │   │   ├── EmbeddingStorePort.java                                                # acotado a escritura/indexado (DocumentEmbedder)
│       │   │   ├── CatalogChunkStorePort.java                                             # acotado a escritura/sync (SyncCatalog, GetCatalogSyncStatus)
│       │   │   ├── KnowledgeVectorSearchPort.java                                         # nuevo (extraído para SearchChunksUseCase; sigue JDBC hasta LAB-139)
│       │   │   └── ProductVectorSearchPort.java                                           # nuevo (extraído para SearchProductsUseCase; sigue JDBC hasta LAB-139)
│       │   └── usecase/
│       │       ├── SyncCatalogUseCase.java                                                # Flux.expand sobre SyncProgress + renovación de arriendo por página y por lote de 64
│       │       ├── SearchChunksUseCase.java                                               # inyecta KnowledgeVectorSearchPort (sin cambios de lógica)
│       │       └── SearchProductsUseCase.java                                             # inyecta ProductVectorSearchPort (sin cambios de lógica)
│       ├── config/
│       │   └── CatalogConfiguration.java                                                  # verificar que propagateCorrelationHeaders no duplique traceparent con OTel
│       ├── shared/config/
│       │   └── DatabaseConfig.java                                                        # @EnableConfigurationProperties(DataSourceProperties.class) + ObjectProvider<JdbcConnectionDetails> + DataSource + JdbcTemplate + DataSourceTransactionManager + TransactionTemplate + ModuleSchemaMigrator
│       └── infrastructure/out/persistence/
│           ├── R2dbcPersistenceErrors.java                                                # nuevo: traductor común R2dbcException/DataAccessException/TransactionException -> TechnicalException(DATABASE_UNAVAILABLE)
│           ├── R2dbcKnowledgeBaseAdapter.java                                             # nuevo (mode=r2dbc, lotes <= 500 con Statement.add() y bindNull en topic/type/section)
│           ├── R2dbcDocumentCatalogAdapter.java                                           # nuevo (mode=r2dbc, collectList() para no retener conexiones)
│           ├── R2dbcEmbeddingStoreAdapter.java                                            # nuevo (mode=r2dbc, collectList() en findDocuments, ADR-0017 FOR UPDATE + updated_at + lotes <= 500 con Vector.of)
│           ├── R2dbcIndexingLockAdapter.java                                              # nuevo (mode=r2dbc, ADR-0033 reloj BD, lockTtl sin cablear, SmartLifecycle isRunning()+stop() sin .block())
│           ├── R2dbcCatalogChunkStoreAdapter.java                                         # nuevo (mode=r2dbc, catalog_sync_run + lotes <= 200 con Vector.of + ANY($1) + bindNull)
│           └── jdbc/                                                                      # subpaquete aislado (convivencia 1 release + búsqueda hasta LAB-139)
│               ├── JdbcKnowledgeBaseAdapter.java                                          # movido (mode=jdbc)
│               ├── JdbcDocumentCatalogAdapter.java                                        # movido (mode=jdbc)
│               ├── JdbcEmbeddingStoreAdapter.java                                         # movido (mode=jdbc, solo indexado)
│               ├── JdbcIndexingLockAdapter.java                                           # movido (mode=jdbc)
│               ├── JdbcCatalogChunkStoreAdapter.java                                      # movido (mode=jdbc, solo sync/escritura)
│               ├── JdbcKnowledgeVectorSearchAdapter.java                                  # extraído (búsqueda conocimiento + mapFilteredSearchResult, siempre activo hasta LAB-139)
│               ├── JdbcProductVectorSearchAdapter.java                                    # extraído (búsqueda producto + mapSearchResult, siempre activo hasta LAB-139)
│               ├── JdbcLexicalSearchAdapter.java                                          # movido (búsqueda léxica, siempre activo hasta LAB-139)
│               ├── ChunkFilterSql.java                                                    # movido (usado por búsqueda hasta LAB-139)
│               └── VectorLiteral.java                                                     # movido (usado por JDBC hasta LAB-139)
└── src/test/java/com/shoplab/retrieval/
    ├── ArchitectureTests.java                                                             # activa ReactivePersistenceArchitectureRules transitoria + regla anti-dependencia hacia ..persistence.jdbc..
    ├── IndexingAcrossInstancesIntegrationTest.java                                        # import actualizado a ..persistence.jdbc.JdbcIndexingLockAdapter
    ├── architecture/
    │   └── ReactivePersistenceArchitectureRules.java                                      # adoptada de shoplab-service-template (LAB-135)
    ├── blockhound/
    │   ├── HelpdeskBlockHoundIntegration.java                                             # +NativePRNG$RandomIO#implNextBytes (LAB-135, Linux SCRAM), cero JDBC
    │   └── BlockHoundDetectionTests.java                                                  # +verificación cero permisos JDBC, prueba negativa JDBC y positiva R2DBC
    ├── support/
    │   ├── SharedPostgres.java                                                            # añade spring.r2dbc.* y spring.r2dbc.pool.max-size=3 en Initializer
    │   ├── TestDatabaseConfiguration.java                                                 # nuevo (LAB-135): ConnectionFactoryOptionsBuilderCustomizer (search_path)
    │   └── ReactivePersistenceIntegrationTestBase.java                                    # nuevo (LAB-135): @ServiceConnection sobre SharedPostgres.instance()
    ├── application/usecase/
    │   ├── SyncCatalogUseCaseTests.java                                                   # +pruebas Flux.expand contando invocaciones de fetchPage, renovación cada 64 y pérdida de arriendo
    │   ├── SearchChunksUseCaseTests.java                                                  # actualizado a KnowledgeVectorSearchPort
    │   ├── SearchHybridUseCaseTests.java                                                  # actualizado a KnowledgeVectorSearchPort / ProductVectorSearchPort
    │   └── SearchProductsUseCaseTests.java                                                # actualizado a ProductVectorSearchPort
    └── infrastructure/out/persistence/
        ├── R2dbcKnowledgeBaseAdapterIntegrationTests.java                                 # nuevo (StepVerifier, nulos topic/type/section jsonb, lotes > 500, rollback, errores)
        ├── R2dbcDocumentCatalogAdapterIntegrationTests.java                               # nuevo (StepVerifier, orden estable, consumidor lento sin retener pool, cancelación de Flux)
        ├── R2dbcEmbeddingStoreAdapterIntegrationTests.java                                # nuevo (StepVerifier, findDocuments sin retener pool, ADR-0017 FOR UPDATE + updated_at, descarte, markFailed, dimensión)
        ├── R2dbcIndexingLockAdapterIntegrationTests.java                                  # nuevo (reloj BD, expiración, 2 suscriptores paralelos con barrera y espera + DocumentEmbedder, cierre de contexto real SmartLifecycle)
        ├── R2dbcCatalogChunkStoreAdapterIntegrationTests.java                             # nuevo (catalog_sync_run completo, lotes > 200, ANY($1), bindNull, poda)
        ├── BatchVectorWriteComparisonIntegrationTests.java                                # nuevo (saveEmbeddings completo 500 chunks 1024-dim: R2DBC vs new JdbcEmbeddingStoreAdapter; CI <= 1,25x)
        ├── FlywayBeforePoolIntegrationTests.java                                          # nuevo (base vacía sin extensión vector -> ModuleSchemaMigrator -> Vector R2DBC)
        ├── PersistenceModeRollbackIntegrationTests.java                                   # nuevo (mode=jdbc + arranque de producción sin @ServiceConnection + readiness r2dbc)
        ├── R2dbcObservabilityAndCorrelationIntegrationTests.java                          # nuevo (span `query` con InMemorySpanExporter + traceparent única hacia catalog-service + requestId en MDC)
        └── jdbc/                                                                          # pruebas JDBC movidas y ajustadas (lista explícita en T006)

shoplab-helpdesk/
├── infra/docker-compose.yml                                                               # +R2DBC_URL y bump RETRIEVAL_IMAGE en el mismo commit (para make up-all)
└── specs/LAB-138-retrieval-documents-r2dbc/
    └── validation.md                                                                      # evidencia de pruebas, comparación 500 chunks (>= 7 local), readiness dev y make up-all
```

**Structure Decision**: se mantiene intacta la arquitectura hexagonal de `shoplab-retrieval-service`. Aislar todo el
código JDBC heredado y de búsqueda en `com.shoplab.retrieval.infrastructure.out.persistence.jdbc` sigue exactamente el
contrato de LAB-135 (`contracts/testing-contract.md` §4), permitiendo proteger todos los adaptadores R2DBC nuevos en
`..infrastructure.out.persistence` y bloquear cualquier dependencia hacia `..persistence.jdbc..` con una regla ArchUnit
propia.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 1 | `shoplab-infra` | `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/retrieval-service/base/kustomization.yaml` | Reinicia `retrieval-service` en `dev` (sin cambio de comportamiento, ya que `v0.5.1` ignora la variable); prepara `dev` para recibir la release sin activar R2DBC antes de tiempo (ADR-0041; `make up` sigue en `jdbc` hasta LAB-142) |
| 2 | `shoplab-retrieval-service` | Dependencias R2DBC + `r2dbc-proxy` + OTel + `scram` 3.3, separación de puertos, 5 adaptadores R2DBC, JDBC aislado en `..persistence.jdbc..`, `DatabaseConfig` autónomo en producción, `SyncCatalogUseCase` con `Flux.expand`, base de pruebas LAB-135, comparación 500 chunks, observabilidad/correlación, BlockHound y ArchUnit | Publica nueva release (`feat`); el job de despliegue actualiza el tag en `dev`, que sigue en `jdbc` gracias al paso 1 (comprobar `readiness` con `r2dbc` en `dev`) |
| 3 | `shoplab-helpdesk` | `R2DBC_URL` + actualización de `RETRIEVAL_IMAGE` en el mismo commit en `infra/docker-compose.yml`, `validation.md` y cierre de `tasks.md` | Local con `make up-all` (compose) corre `retrieval-service` en modo `r2dbc` con Ollama y `bge-m3` |

Esta spec se revisa y fusiona primero en PR #265 de `shoplab-helpdesk` (solo documentación); la implementación se
fusiona en el orden `1) shoplab-infra → 2) shoplab-retrieval-service → 3) shoplab-helpdesk`. El orden de activación en
`dev` de ADR-0041 (`eval → catalog → chat → retrieval`) no bloquea el desarrollo ni el merge de LAB-138 gracias al paso 1.

**Contratos compartidos afectados**: [contracts/persistence-contract.md](contracts/persistence-contract.md). No cambian
contratos HTTP, eventos, `shoplab-contracts` ni `frontend/`.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| Publicar `shoplab-retrieval-service` con defecto `r2dbc` activa R2DBC en `dev` antes de LAB-139 y fuera del orden de ADR-0041 | Fusionar primero el PR de `shoplab-infra` fijando `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` (paso 1 obligatorio del orden de merge) |
| En producción `DataSourceAutoConfiguration` se desactiva con `ConnectionFactory` y faltan `DataSourceProperties` y `JdbcConnectionDetails` | `DatabaseConfig` declara `@EnableConfigurationProperties(DataSourceProperties.class)` e inyecta `ObjectProvider<JdbcConnectionDetails>`, verificado con prueba de arranque sin `@ServiceConnection` |
| Colisión entre `DataSourceTransactionManager` y `R2dbcTransactionManager` | No usar `@Transactional` sin calificador; inyectar `TransactionalOperator` en adaptadores R2DBC y `TransactionTemplate` en adaptadores JDBC |
| Conexión del pool R2DBC abierta antes de `CREATE EXTENSION vector` (`Cannot encode parameter`) | `ModuleSchemaMigrator` corre como `initMethod` en creación de contexto + `@DependsOn("moduleSchemaMigrator")` en adaptadores + `FlywayBeforePoolIntegrationTests` |
| `bind(i, null)` lanza `IllegalArgumentException` en documentos sin tema o chunks sin sección | Enlazar `topic`, `type` y `section` con `bindNull(i, String.class)` en `R2dbcKnowledgeBaseAdapter` y cubrir ambos casos en `R2dbcKnowledgeBaseAdapterIntegrationTests` |
| Un `Flux` abierto en `findDocuments`/`listDocuments` retiene conexiones del pool durante llamadas lentas | Materializar cabeceras/resúmenes con `collectList()` antes de `concatMap`/emisión y comprobar `r2dbc.pool.acquired == 0` con consumidor pausado |
| Lote de 500 chunks en R2DBC no iguala ni mejora a JDBC | `Statement.add()` por fila medía ≈ 1,7× JDBC; se adopta `UPDATE ... FROM unnest($1::uuid[], $2::vector[])` con `Vector[]` (`FORMAT_BINARY`) por sublote y `rowsUpdated == tamaño` (medido ≈ 0,4–0,5×); CI tolerancia `<= 1,25×` (`>= 5` muestras), evidencia local estricta `<=` (`>= 7` iteraciones) |
| `spring-boot-starter-opentelemetry` duplica cabecera `traceparent` hacia `catalog-service` o altera MDC | Probar en `R2dbcObservabilityAndCorrelationIntegrationTests` una única cabecera `traceparent` con WireMock y `requestId` en el MDC |
| Presupuesto de conexiones en pruebas (`MAX_CONNECTIONS = 600` con Hikari + R2DBC) | Fijar `spring.r2dbc.pool.max-size=3` en `SharedPostgres.Initializer` y revisar el número de contextos en la verificación |
| BlockHound falla en CI Linux por SCRAM `/dev/urandom` o Trivy falla por `scram` 3.2 | Incluir el permiso exacto `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (LAB-135, sin ampliarlo) y fijar `scram-client`/`scram-common` a `3.3` (LAB-134) |
| `SmartLifecycle` no dispara `stop(Runnable)` si `isRunning()` no es `true` | Mantener `running` en `start()`/`stop()` y verificar la liberación cerrando un contexto de Spring real |

## Complexity Tracking

Sin violaciones de la constitución. La excepción transitoria de `SpringAiEmbeddingAdapter` (`BlockingCalls`) en ArchUnit
frente a ADR-0041 §5 queda aprobada por el coordinador como temporal hasta LAB-139 (ver `research.md` D-7).
