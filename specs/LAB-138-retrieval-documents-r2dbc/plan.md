# Implementation Plan: Migración a R2DBC de documentos, indexado, arriendo y sincronización de catálogo en `retrieval-service`

**Branch**: `feature/LAB-138-retrieval-documents-r2dbc` | **Date**: 2026-12-21 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-138-retrieval-documents-r2dbc/spec.md`

## Summary

`shoplab-retrieval-service` migra a R2DBC los adaptadores de persistencia de `document`, `chunk` (escritura de texto y
vectores), `indexing_lock` y `catalog_sync_run`, conservando los adaptadores JDBC una release tras
`shoplab.persistence.mode=jdbc|r2dbc` (defecto `r2dbc`, ADR-0041) y aislando claramente la frontera con LAB-139
(búsqueda vectorial y léxica, `ChunkFilterSql` y `SpringAiEmbeddingAdapter`). Para evitar que los nuevos adaptadores
R2DBC dependan de JDBC, se extraen los puertos de búsqueda vectorial (`KnowledgeVectorSearchPort`,
`ProductVectorSearchPort`) que permanecen en JDBC hasta LAB-139, mientras los 5 adaptadores R2DBC nuevos viven en
`..infrastructure.out.persistence` protegidos por `ReactivePersistenceArchitectureRules` (LAB-135) y BlockHound sin
excepciones JDBC. La escritura de vectores usa lotes nativos `Statement.add()`/`bind` con el códec binario `Vector` de
`r2dbc-postgresql` respetando los límites actuales (`<= 500` conocimiento, `<= 200` catálogo) y con prueba comparativa de
500 chunks frente a JDBC; `R2dbcIndexingLockAdapter` calcula caducidades con el reloj de PostgreSQL y libera en parada
ordenada mediante `SmartLifecycle` sin `.block()`; y `SyncCatalogUseCase` reemplaza su recursión de `Mono` por un `Flux`
paginado con contrapresión (`prefetch = 1`). `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` antes de la
release (ADR-0041) y `shoplab-helpdesk` añade `R2DBC_URL` en `infra/docker-compose.yml` para funcionamiento local con
Ollama y `bge-m3`. Todas las decisiones verificadas están en [research.md](research.md).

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

**Testing**: JUnit 5, `StepVerifier`, Testcontainers (`@ServiceConnection` adoptado de LAB-135 + `SharedPostgres`),
BlockHound (`LauncherSessionListener`), ArchUnit (`ReactivePersistenceArchitectureRules`), Spring Cloud Contract;
JaCoCo `>= 80 %`, Checkstyle y PMD (main y test).

**Target Platform**: contenedor Linux; k3s local (`dev`, manteniendo `jdbc` hasta activación ordenada) y `docker compose`
local con Ollama + `bge-m3` (`r2dbc`).

**Project Type**: microservicio Spring WebFlux existente (`shoplab-retrieval-service`) + configuración de despliegue
(`shoplab-infra`) + compose/documentación (`shoplab-helpdesk`).

**Performance Goals**: lote de 500 chunks con vectores de 1 024 dimensiones escrito por R2DBC (`Statement.add()`/`bind` +
`Vector`) con duración mediana `<=` al adaptador JDBC equivalente; sincronización de catálogo en `Flux` con como máximo
1 página en vuelo (`prefetch = 1`).

**Constraints**: cero `.block()` en código de producción; cero `BlockingCalls` o JDBC en adaptadores R2DBC; sin cambios
de contrato HTTP ni pantalla LAB-25; sin tocar migraciones Flyway ni `shoplab-contracts`; búsqueda (`KnowledgeVectorSearchPort`,
`ProductVectorSearchPort`, `LexicalSearchPort`, `ChunkFilterSql`) y `SpringAiEmbeddingAdapter` fuera de alcance (LAB-139).

**Scale/Scope**: tres repositorios (`shoplab-infra`, `shoplab-retrieval-service`, `shoplab-helpdesk`); 5 adaptadores
R2DBC nuevos, 2 puertos de búsqueda extraídos, 1 caso de uso refactorizado a `Flux` con contrapresión (`SyncCatalogUseCase`);
cero endpoints HTTP nuevos o modificados.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: `shoplab-retrieval-service` ya está extraído (ADR-0031, ADR-0033, LAB-129) |
| II. Hexagonal y dominio puro | PASS: el dominio no cambia; la separación de puertos de búsqueda refuerza fronteras limpias y los adaptadores R2DBC viven exclusivamente en `infrastructure/out/persistence` detrás de puertos de salida |
| III. Identificadores en inglés y errores tipados | PASS: todos los identificadores Java en inglés; errores de BD traducidos a `TechnicalException(DATABASE_UNAVAILABLE)` y dimensión inválida a `EMBEDDING_DIMENSION_MISMATCH`, sin `ResponseEntity` en adaptadores |
| IV. Pruebas primero y cobertura (NON-NEGOTIABLE) | PASS: base `@ServiceConnection` de LAB-135, pruebas `StepVerifier` + rollback + concurrencia de arriendo + contrapresión + comparación de 500 chunks + BlockHound + ArchUnit; cobertura JaCoCo `>= 80 %` |
| V. Evaluación RAG | N/A: no cambian búsqueda, prompts, chunking ni embeddings (la paridad de búsqueda corresponde a LAB-139) |
| VI. Observabilidad y secretos | PASS: `r2dbc-proxy` + `spring-boot-starter-opentelemetry` (exportación OTLP apagada por defecto), correlación `requestId` intacta, salud `readiness` con `r2dbc`, sin loguear texto de chunks ni secretos en código |
| VII. Simplicidad y decisiones documentadas | PASS: sigue ADR-0017, ADR-0033 y ADR-0041; sin ORM ni repositorios extra donde `DatabaseClient`/`Statement` resuelve pgvector y `jsonb`; sin cambios de esquema |
| Arranque local (`make up`) | PASS: añadir `R2DBC_URL` en `infra/docker-compose.yml` mantiene el arranque único `make up` funcionando con Ollama y `bge-m3` |

**Re-check tras el diseño**: sin cambios. No hay violaciones de la constitución que justificar.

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
├── pom.xml                                                                                # +R2DBC, r2dbc-postgresql, r2dbc-pool, r2dbc-proxy, opentelemetry, scram 3.3, testcontainers-r2dbc
├── src/main/
│   ├── resources/
│   │   └── application.yml                                                                # +spring.r2dbc.*, shoplab.persistence.mode, readiness r2dbc, otlp metrics off
│   └── java/com/shoplab/retrieval/
│       ├── application/
│       │   ├── port/out/
│       │   │   ├── EmbeddingStorePort.java                                                # acotado a escritura/indexado (DocumentEmbedder)
│       │   │   ├── CatalogChunkStorePort.java                                             # acotado a escritura/sync (SyncCatalog, GetCatalogSyncStatus)
│       │   │   ├── KnowledgeVectorSearchPort.java                                         # nuevo (extraído para SearchChunksUseCase; sigue JDBC hasta LAB-139)
│       │   │   └── ProductVectorSearchPort.java                                           # nuevo (extraído para SearchProductsUseCase; sigue JDBC hasta LAB-139)
│       │   └── usecase/
│       │       ├── SyncCatalogUseCase.java                                                # Flux paginado con contrapresión + renovación de arriendo por página y lote
│       │       ├── SearchChunksUseCase.java                                               # inyecta KnowledgeVectorSearchPort (sin cambios de lógica)
│       │       └── SearchProductsUseCase.java                                             # inyecta ProductVectorSearchPort (sin cambios de lógica)
│       ├── shared/config/
│       │   └── DatabaseConfig.java                                                        # DataSource explícito + JdbcTemplate + DataSourceTransactionManager + TransactionTemplate + ModuleSchemaMigrator
│       └── infrastructure/out/persistence/
│           ├── R2dbcPersistenceErrors.java                                                # nuevo: traductor común R2dbcException/DataAccessException -> TechnicalException(DATABASE_UNAVAILABLE)
│           ├── R2dbcKnowledgeBaseAdapter.java                                             # nuevo (mode=r2dbc, lotes <= 500 con Statement.add())
│           ├── R2dbcDocumentCatalogAdapter.java                                           # nuevo (mode=r2dbc)
│           ├── R2dbcEmbeddingStoreAdapter.java                                            # nuevo (mode=r2dbc, ADR-0017 FOR UPDATE + updated_at + lotes <= 500 con Vector.of)
│           ├── R2dbcIndexingLockAdapter.java                                              # nuevo (mode=r2dbc, ADR-0033 reloj BD + SmartLifecycle sin .block())
│           ├── R2dbcCatalogChunkStoreAdapter.java                                         # nuevo (mode=r2dbc, catalog_sync_run + lotes <= 200 con Vector.of + ANY($1))
│           └── jdbc/                                                                      # subpaquete aislado (convivencia 1 release + búsqueda hasta LAB-139)
│               ├── JdbcKnowledgeBaseAdapter.java                                          # movido (mode=jdbc)
│               ├── JdbcDocumentCatalogAdapter.java                                        # movido (mode=jdbc)
│               ├── JdbcEmbeddingStoreAdapter.java                                         # movido (mode=jdbc, solo indexado)
│               ├── JdbcIndexingLockAdapter.java                                           # movido (mode=jdbc)
│               ├── JdbcCatalogChunkStoreAdapter.java                                      # movido (mode=jdbc, solo sync/escritura)
│               ├── JdbcKnowledgeVectorSearchAdapter.java                                  # extraído (búsqueda conocimiento, siempre activo hasta LAB-139)
│               ├── JdbcProductVectorSearchAdapter.java                                    # extraído (búsqueda producto, siempre activo hasta LAB-139)
│               ├── JdbcLexicalSearchAdapter.java                                          # movido (búsqueda léxica, siempre activo hasta LAB-139)
│               ├── ChunkFilterSql.java                                                    # movido (usado por búsqueda hasta LAB-139)
│               └── VectorLiteral.java                                                     # movido (usado por JDBC hasta LAB-139)
└── src/test/java/com/shoplab/retrieval/
    ├── ArchitectureTests.java                                                             # activa ReactivePersistenceArchitectureRules con exclusiones transitorias
    ├── architecture/
    │   └── ReactivePersistenceArchitectureRules.java                                      # adoptada de shoplab-service-template (LAB-135)
    ├── blockhound/
    │   ├── HelpdeskBlockHoundIntegration.java                                             # +NativePRNG$RandomIO#implNextBytes (LAB-135, Linux SCRAM), cero JDBC
    │   └── BlockHoundDetectionTests.java                                                  # +verificación cero permisos JDBC, prueba negativa JDBC y positiva R2DBC
    ├── support/
    │   ├── SharedPostgres.java                                                            # añade propiedades spring.r2dbc.* en Initializer para tests existentes
    │   ├── TestDatabaseConfiguration.java                                                 # nuevo (LAB-135): ConnectionFactoryOptionsBuilderCustomizer (search_path)
    │   └── ReactivePersistenceIntegrationTestBase.java                                    # nuevo (LAB-135): @ServiceConnection sobre SharedPostgres.instance()
    ├── application/usecase/
    │   ├── SyncCatalogUseCaseTests.java                                                   # +pruebas Flux contrapresión página a página, renovación por lote y pérdida de arriendo
    │   ├── SearchChunksUseCaseTests.java                                                  # actualizado a KnowledgeVectorSearchPort
    │   ├── SearchHybridUseCaseTests.java                                                  # actualizado a KnowledgeVectorSearchPort / ProductVectorSearchPort
    │   └── SearchProductsUseCaseTests.java                                                # actualizado a ProductVectorSearchPort
    └── infrastructure/out/persistence/
        ├── R2dbcKnowledgeBaseAdapterIntegrationTests.java                                 # nuevo (StepVerifier, lotes > 500, rollback, errores)
        ├── R2dbcDocumentCatalogAdapterIntegrationTests.java                               # nuevo (StepVerifier, orden estable, cancelación de Flux + pool)
        ├── R2dbcEmbeddingStoreAdapterIntegrationTests.java                                # nuevo (StepVerifier, ADR-0017 FOR UPDATE + updated_at, descarte, markFailed, dimensión)
        ├── R2dbcIndexingLockAdapterIntegrationTests.java                                  # nuevo (reloj BD, expiración, 2 suscriptores concurrentes + DocumentEmbedder, SmartLifecycle)
        ├── R2dbcCatalogChunkStoreAdapterIntegrationTests.java                             # nuevo (catalog_sync_run completo, lotes > 200, ANY($1), bindNull, poda)
        ├── BatchVectorWriteComparisonIntegrationTests.java                                # nuevo (lote 500 chunks 1024-dim: R2DBC <= JDBC + verificación bit a bit)
        ├── FlywayBeforePoolIntegrationTests.java                                          # nuevo (base vacía sin extensión vector -> ModuleSchemaMigrator -> Vector R2DBC)
        ├── PersistenceModeRollbackIntegrationTests.java                                   # nuevo (shoplab.persistence.mode=jdbc activa adaptadores JDBC)
        └── jdbc/                                                                          # pruebas JDBC existentes movidas/ajustadas a los paquetes nuevos

shoplab-helpdesk/
├── infra/docker-compose.yml                                                               # +R2DBC_URL en retrieval-service (+imagen tras release)
└── specs/LAB-138-retrieval-documents-r2dbc/
    └── validation.md                                                                      # evidencia de pruebas, comparación 500 chunks y make up
```

**Structure Decision**: se mantiene intacta la arquitectura hexagonal de `shoplab-retrieval-service`. Aislar todo el
código JDBC heredado y de búsqueda en `com.shoplab.retrieval.infrastructure.out.persistence.jdbc` sigue exactamente el
contrato de LAB-135 (`contracts/testing-contract.md` §4), permitiendo proteger todos los adaptadores R2DBC nuevos en
`..infrastructure.out.persistence` sin desproteger el paquete completo.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 1 | `shoplab-infra` | `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/retrieval-service/base/kustomization.yaml` | Reinicia `retrieval-service` en `dev` (sin cambio de comportamiento, ya que la imagen actual ignora la variable); prepara `dev` para recibir la release sin activar R2DBC antes de tiempo (ADR-0041) |
| 2 | `shoplab-retrieval-service` | Dependencias R2DBC + `scram` 3.3, separación de puertos, 5 adaptadores R2DBC, JDBC aislado en `..persistence.jdbc..`, `SyncCatalogUseCase` con `Flux` y contrapresión, base de pruebas LAB-135, comparación 500 chunks, BlockHound y ArchUnit | Publica nueva release (`feat`); el job de despliegue actualiza el tag en `dev`, que sigue en `jdbc` gracias al paso 1 |
| 3 | `shoplab-helpdesk` | `R2DBC_URL` en `infra/docker-compose.yml`, actualización de `RETRIEVAL_IMAGE` (si aplica tras release), `validation.md` y cierre de `tasks.md` | Local (`make up`) corre `retrieval-service` con R2DBC, Ollama y `bge-m3` |

Esta spec se revisa primero en un PR propio de `shoplab-helpdesk` (solo documentación); la implementación se fusiona en
el orden `1) shoplab-infra → 2) shoplab-retrieval-service → 3) shoplab-helpdesk`. El orden de activación en `dev` de
ADR-0041 (`eval → catalog → chat → retrieval`) no bloquea el desarrollo ni el merge de LAB-138 gracias al paso 1.

**Contratos compartidos afectados**: [contracts/persistence-contract.md](contracts/persistence-contract.md). No cambian
contratos HTTP, eventos, `shoplab-contracts` ni `frontend/`.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| Publicar `shoplab-retrieval-service` con defecto `r2dbc` activa R2DBC en `dev` antes de LAB-139 y fuera del orden de ADR-0041 | Fusionar primero el PR de `shoplab-infra` fijando `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` (paso 1 obligatorio del orden de merge) |
| Desactivar `DataSourceAutoConfiguration` al entrar `ConnectionFactory` rompe `ModuleSchemaMigrator` o las búsquedas JDBC de LAB-139 | Declarar explícitamente `DataSource`, `JdbcTemplate`, `DataSourceTransactionManager` y `TransactionTemplate` en `DatabaseConfig`, y cubrir ambos modos en pruebas de integración |
| Colisión entre `DataSourceTransactionManager` y `R2dbcTransactionManager` | No usar `@Transactional` sin calificador; inyectar `TransactionalOperator` en adaptadores R2DBC y `TransactionTemplate` en adaptadores JDBC |
| Conexión del pool R2DBC abierta antes de `CREATE EXTENSION vector` (`Cannot encode parameter`) | `ModuleSchemaMigrator` corre como `initMethod` en creación de contexto + `@DependsOn("moduleSchemaMigrator")` en adaptadores + `FlywayBeforePoolIntegrationTests` |
| Un `Statement.add()` mal colocado deja un binding vacío o ejecuta fila a fila perdiendo rendimiento frente a JDBC | Llamar a `statement.add()` solo antes de cada fila `i > 0` (verificado en bytecode de `r2dbc-postgresql` 1.1.3), usar `Vector.of(float[])` (`FORMAT_BINARY`) y demostrar tiempo `<=` JDBC en `BatchVectorWriteComparisonIntegrationTests` |
| BlockHound falla en CI Linux por SCRAM `/dev/urandom` o Trivy falla por `scram` 3.2 | Incluir el permiso exacto `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (LAB-135) y fijar `scram-client`/`scram-common` a `3.3` (LAB-134) desde el primer commit |
| Liberación de `indexing_lock` al apagar bloquea hilos o llega tras cerrar el pool R2DBC | Implementar `SmartLifecycle.stop(Runnable)` con fase alta y timeout acotado, sin `.block()` |

## Complexity Tracking

Sin violaciones de la constitución.
