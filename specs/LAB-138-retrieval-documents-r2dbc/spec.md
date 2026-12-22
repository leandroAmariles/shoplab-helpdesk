# Feature Specification: Migración a R2DBC de documentos, indexado, arriendo y sincronización de catálogo en `retrieval-service`

**Feature Branch**: `feature/LAB-138-retrieval-documents-r2dbc`

**Created**: 2026-12-21

**Status**: Draft

**Input**: User description: "LAB-138. Como administrador de la base de conocimiento, quiero que el registro de documentos y el indexado de embeddings usen persistencia reactiva, para que una ingesta grande no agote los hilos de boundedElastic ni frene las búsquedas." Depende de LAB-134, LAB-135, LAB-129 y ADR-0041.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Registro, listado e indexado de documentos y chunks con R2DBC manteniendo ADR-0017 (Priority: P1)

Como administrador de la base de conocimiento, quiero que subir, listar e indexar documentos de conocimiento use adaptadores R2DBC sobre `retrieval.document` y `retrieval.chunk` manteniendo el guardado atómico por documento de ADR-0017, para que una ingesta grande no consuma hilos bloqueantes de `boundedElastic` y ninguna reingesta concurrente mezcle vectores antiguos con texto nuevo.

**Why this priority**: Es el flujo principal de escritura e indexado de la base de conocimiento; sustituye los tres adaptadores JDBC centrales (`document`, `chunk` texto y `chunk` vectores) y preserva la consistencia optimista exigida por ADR-0017.

**Independent Test**: Ejecutar con `shoplab.persistence.mode=r2dbc` contra PostgreSQL + pgvector (Testcontainers) las pruebas de integración de `R2dbcKnowledgeBaseAdapter`, `R2dbcDocumentCatalogAdapter` y `R2dbcEmbeddingStoreAdapter` con `StepVerifier`, verificando ingesta, reingesta, listado, guardado atómico con `FOR UPDATE` + `updated_at`, descarte tras reingesta concurrente y marcado de error sin tocar vectores previos.

**Acceptance Scenarios**:

1. **Given** `retrieval-service` en modo `r2dbc` y un documento troceado por `ingest`, **When** se guarda mediante `KnowledgeBasePort.replaceDocument`, **Then** en una única transacción reactiva (`TransactionalOperator`) se realiza el upsert de `retrieval.document` (`RETURNING id, (xmax = 0) AS inserted`), se eliminan sus chunks previos y se insertan los nuevos sin vector con sus metadatos `jsonb` (`source_type = 'knowledge'`, `document`, `section`, `position`, `topic`, `type`), dejando el documento en estado `PENDING` con `index_error = NULL`, `indexed_at = NULL` y `updated_at = now()`.
2. **Given** documentos en estados `PENDING`, `INDEXED` y `ERROR` además del documento interno `catalog:olist`, **When** se consulta `DocumentCatalogPort.listDocuments`, **Then** devuelve un `Flux<DocumentSummary>` solo con `source_type = 'KNOWLEDGE'`, con su conteo real de chunks (con o sin vector), causa de error y marcas de tiempo en orden estable `updated_at DESC, id`.
3. **Given** un documento pendiente leído con `findDocuments(scope, model)` cuyos embeddings se calculan fuera de toda transacción de base de datos, **When** `EmbeddingStorePort.saveEmbeddings` persiste los vectores, **Then** abre una transacción reactiva corta que bloquea la fila del documento (`SELECT updated_at FROM retrieval.document WHERE id = $1 FOR UPDATE`), comprueba que `updated_at` coincide exactamente con la versión leída, actualiza todos los chunks con sus vectores y modelo, verifica que cada chunk actualizó una fila y marca el documento `INDEXED` con `indexed_at = now()` y `index_error = NULL`, devolviendo `true`.
4. **Given** un documento que fue reingerido mientras se calculaban sus vectores (su `updated_at` cambió o sus chunks fueron reemplazados), **When** `saveEmbeddings` ejecuta la transacción corta, **Then** detecta la discrepancia, revierte la transacción (`setRollbackOnly`), no guarda ningún vector ni cambia el estado a `INDEXED`, y devuelve `false` para que el indexador lo descarte.
5. **Given** un fallo del modelo de embeddings al procesar un documento, **When** se llama a `markFailed(document, reason)`, **Then** actualiza `index_status = 'ERROR'`, `index_error = reason` e `indexed_at = NULL` solo si `updated_at` sigue coincidiendo, sin modificar vectores previos; y cualquier error de base de datos en estos adaptadores se traduce a `TechnicalException` (`SLHD_DBAS_00001`), sin devolver `ResponseEntity`.

---

### User Story 2 - Escritura de vectores por lotes con `Statement.add()` y paridad de rendimiento frente a JDBC (Priority: P1)

Como operador del servicio de recuperación, quiero que la escritura de chunks y vectores en R2DBC use lotes nativos del driver (`Statement.add()` y `bind` por fila con el códec binario `Vector` de `r2dbc-postgresql`) sin superar los tamaños de lote actuales, para que un lote de 500 chunks tarde igual o menos que con JDBC.

**Why this priority**: Una escritura fila a fila en R2DBC degradaría el tiempo de indexado respecto a `JdbcTemplate.batchUpdate`; el criterio de aceptación exige explícitamente lotes `Statement.add()`/`bind` y rendimiento igual o mejor en 500 chunks.

**Independent Test**: Ejecutar la prueba comparativa dedicada contra PostgreSQL 16 + pgvector (`pgvector/pgvector:0.8.7-pg16`) insertando/actualizando un lote de 500 chunks de 1024 dimensiones con el adaptador R2DBC y con el adaptador JDBC conservado, comprobando integridad exacta de vectores, respeto al tamaño máximo de lote (`<= 500` conocimiento, `<= 200` catálogo) y duración del lote R2DBC menor o igual que JDBC.

**Acceptance Scenarios**:

1. **Given** un documento con más chunks que el tamaño de lote actual (`500` para conocimiento; `200` para productos del catálogo), **When** se insertan chunks de texto o se escriben vectores por R2DBC, **Then** el adaptador divide la escritura en sublotes que nunca superan el límite actual y ejecuta cada sublote en una única sentencia preparada mediante `Statement.bind(...)` por fila y `Statement.add()` dentro de la transacción activa (`DatabaseClient.inConnection`).
2. **Given** vectores de 1024 dimensiones (`float[1024]`), **When** el adaptador R2DBC enlaza los parámetros de `embedding`, **Then** los codifica con el códec binario nativo del driver (`io.r2dbc.postgresql.codec.Vector.of(vector)`, y `bindNull(..., Vector.class)` cuando corresponda) sin construir literales de texto `::public.vector`, y rechaza vectores nulos o de dimensión distinta a 1024 con `TechnicalException(EMBEDDING_DIMENSION_MISMATCH)` antes de abrir transacción.
3. **Given** un documento con 500 chunks pendientes en PostgreSQL + pgvector, **When** se mide en las mismas condiciones (calentamiento previo y varias iteraciones) la escritura del lote de 500 vectores de 1024 dimensiones por R2DBC frente a JDBC, **Then** el tiempo mediano de R2DBC es menor o igual que el de JDBC y los 500 vectores almacenados coinciden bit a bit con los enviados.

---

### User Story 3 - Arriendo reactivo de `indexing_lock` con reloj de base de datos y exclusión mutua concurrente (Priority: P1)

Como operador de un despliegue con varias instancias (o con `dev` y local compartiendo PostgreSQL, ADR-0033), quiero que el arriendo de `retrieval.indexing_lock` opere sobre R2DBC usando el reloj de la base de datos y se renueve antes de cada lote, para que dos instancias en paralelo nunca indexen a la vez y una instancia caída libere el turno automáticamente al caducar el arriendo.

**Why this priority**: Sin exclusión mutua reactiva verificada, dos instancias o ejecuciones paralelas duplicarían llamadas a Ollama/LiteLLM y competirían sobre `retrieval.chunk` y `retrieval.document`.

**Independent Test**: Ejecutar las pruebas de integración de `R2dbcIndexingLockAdapter` y una prueba de concurrencia con dos suscriptores simultáneos invocando el flujo de indexado contra la misma base PostgreSQL, comprobando adquisición exclusiva, renovación antes de cada lote, expiración por reloj de base, detención al perder el arriendo y liberación en parada ordenada.

**Acceptance Scenarios**:

1. **Given** ningún arriendo activo en `retrieval.indexing_lock` (o uno cuya columna `locked_until < now()`), **When** dos suscriptores concurrentes invocan `tryAcquire(lockName)` o `DocumentEmbedder.run(...)` en paralelo contra la misma base, **Then** exactamente uno obtiene el testigo (`owner`) y ejecuta el indexado mientras el segundo recibe vacío / `skippedRun` y nunca indexa a la vez.
2. **Given** un arriendo adquirido con TTL de 90 s (calculado exclusivamente con `now() + make_interval(secs => $...)` en PostgreSQL), **When** el indexado procesa un documento dividido en varios lotes de embeddings, **Then** renueva el arriendo (`renew`) antes de cada lote; si otro dueño tomó el arriendo o éste ya expiró (`renew` devuelve `false`), la ejecución se detiene sin persistir vectores.
3. **Given** un arriendo activo cuyo titular no renueva, **When** supera su `locked_until` según el reloj de PostgreSQL, **Then** `isHeld` devuelve `false` y un nuevo titular puede adquirirlo mediante `tryAcquire`.
4. **Given** una instancia que mantiene uno o varios arriendos en curso, **When** recibe una parada ordenada del contexto de Spring, **Then** libera sus arriendos activos de forma no bloqueante (sin `.block()`) antes de cerrar el pool R2DBC; si la liberación falla, el error no bloquea el apagado y el arriendo caduca por sí solo.

---

### User Story 4 - Sincronización del catálogo (`catalog_sync_run` y chunks de producto) con R2DBC, `Flux` y contrapresión (Priority: P1)

Como administrador del catálogo de productos, quiero que el estado de `retrieval.catalog_sync_run` y la escritura de chunks de producto usen R2DBC y que `SyncCatalogUseCase` recorra las páginas del catálogo mediante un `Flux` con contrapresión, para procesar decenas de miles de productos página a página sin cargar todo el catálogo en memoria ni agotar hilos de `boundedElastic`.

**Why this priority**: El catálogo Olist supera los 32 000 productos (~165 páginas); reemplazar la recursión de `Mono` por un `Flux` regulado por demanda y persistir por R2DBC evita picos de memoria y libera `boundedElastic`.

**Independent Test**: Ejecutar las pruebas unitarias e integración de `R2dbcCatalogChunkStoreAdapter` y `SyncCatalogUseCase` (con `StepVerifier` y un `CatalogClientPort` instrumentado sobre múltiples páginas), comprobando que nunca se solicita la página `N+1` antes de terminar de escribir la página `N`, que `catalog_sync_run` registra creación, progreso, finalización, fallo y reconciliación de huérfanos, y que el upsert por lotes (`<= 200`) y la poda de obsoletos funcionan bajo R2DBC.

**Acceptance Scenarios**:

1. **Given** una sincronización de catálogo iniciada con `POST /api/knowledge/catalog/sync`, **When** `SyncCatalogUseCase` recorre `catalog-service` sobre un catálogo multipágina, **Then** utiliza un `Flux` dirigido por demanda (`prefetch = 1` / `concatMap(..., 1)`) que solicita, embebe y persiste una página antes de pedir la siguiente, sin acumular todas las páginas ni productos en memoria.
2. **Given** una página con productos sin cambios (mismo `content_hash` y modelo, con `force = false`) y productos nuevos o modificados, **When** `R2dbcCatalogChunkStoreAdapter` procesa la página, **Then** consulta hashes existentes (`findExistingHashes`), actualiza `sync_run_id` de los sin cambios (`touchSyncRunId`), hace upsert por lotes (`<= 200`, `Statement.add()` + `Vector.of(...)`) de los modificados (`upsertProductChunks`) y actualiza el progreso en `retrieval.catalog_sync_run` (`updateSyncProgress`).
3. **Given** una sincronización completa sin límite `maxProducts` y sin fallos, **When** termina la última página, **Then** elimina los productos obsoletos (`deleteStaleProducts`), marca la corrida como `COMPLETED` (`completeSyncRun`) y libera el arriendo `catalog_sync`. Si falla en mitad del proceso, marca `FAILED` con `error_code` y `error_detail` (`failSyncRun`) y libera el arriendo.
4. **Given** una corrida en estado `RUNNING` cuyo arriendo `catalog_sync` ya expiró, **When** se consulta `GET /api/knowledge/catalog/sync/status` o se dispara una nueva sincronización, **Then** `reconcileOrphanRunningRuns` la marca como `FAILED` con el código `SLHD_RETR_SYNC_INTERRUPTED` usando R2DBC.

---

### User Story 5 - Compatibilidad de contratos, convivencia `jdbc|r2dbc`, frontera con LAB-139 y garantías de arquitectura (Priority: P1)

Como equipo de ingeniería y operaciones, quiero conservar sin cambios la pantalla de documentos (LAB-25) y todos los contratos HTTP, mantener el adaptador JDBC durante una release seleccionable con `shoplab.persistence.mode=jdbc|r2dbc`, delimitar claramente el alcance respecto a LAB-139 y verificar con BlockHound y ArchUnit que el nuevo código R2DBC no bloquea ni importa JDBC, para desplegar con vuelta atrás inmediata y sin regresiones.

**Why this priority**: Garantiza la estrategia de migración gradual de ADR-0041 (vuelta atrás con una sola propiedad, sin tocar `dev` antes de tiempo) y evita que regresiones JDBC entren en los adaptadores nuevos.

**Independent Test**: Levantar el servicio y ejecutar `./mvnw -B -ntp verify` en `shoplab-retrieval-service` tanto en modo `r2dbc` (defecto) como en prueba de modo `jdbc` (`@TestPropertySource`), verificando contratos REST (`/api/documents`, `/api/knowledge/catalog/sync*`), BlockHound sin excepciones JDBC, regla ArchUnit transitoria y arranque local con `docker compose` (`Ollama` + `bge-m3`).

**Acceptance Scenarios**:

1. **Given** los endpoints `POST /api/documents`, `GET /api/documents`, `POST /api/knowledge/catalog/sync` y `GET /api/knowledge/catalog/sync/status` y la pantalla de documentos (LAB-25), **When** `retrieval-service` corre con `shoplab.persistence.mode=r2dbc` (valor por defecto), **Then** las rutas, códigos de estado (`201`, `200`, `202`, `409`, `413`, `415`, `422`, `503`), payloads JSON y códigos de error `SLHD_*` permanecen idénticos.
2. **Given** la propiedad `shoplab.persistence.mode=jdbc`, **When** arranca `retrieval-service`, **Then** activa los adaptadores JDBC conservados (aislados en `..infrastructure.out.persistence.jdbc..`) sin cambios de esquema y el servicio funciona de forma equivalente al comportamiento previo (vuelta atrás de ADR-0041).
3. **Given** la separación de fronteras entre LAB-138 y LAB-139, **When** `retrieval-service` corre con `shoplab.persistence.mode=r2dbc`, **Then** el registro, listado, indexado, arriendo y sincronización de catálogo corren por R2DBC mientras las búsquedas vectoriales y léxicas (`KnowledgeVectorSearchPort`, `ProductVectorSearchPort`, `LexicalSearchPort`, `ChunkFilterSql`) y `SpringAiEmbeddingAdapter` siguen sin migrar hasta LAB-139 sin interferir con el flujo de escritura reactivo.
4. **Given** la suite de verificación `./mvnw -B -ntp verify` de `shoplab-retrieval-service`, **When** se ejecuta con Docker, **Then** pasan todas las pruebas (heredando la base `@ServiceConnection` de LAB-135), BlockHound vigila la suite sin permisos JDBC (con el permiso documentado `/dev/urandom` de LAB-135 en Linux), la regla ArchUnit `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(...)` protege todos los adaptadores R2DBC nuevos con exclusiones transitorias acotadas a los componentes de convivencia/LAB-139, y se cumplen JaCoCo `>= 80 %`, Checkstyle y PMD.
5. **Given** el entorno local con `docker compose` (`shoplab-helpdesk/infra/docker-compose.yml`), Ollama y `bge-m3`, **When** se arranca con `make up`, **Then** `retrieval-service` recibe `R2DBC_URL`, migra su esquema con Flyway antes de abrir conexiones del pool R2DBC y permite subir, indexar y listar documentos; y en `shoplab-infra` (`dev`), `SHOPLAB_PERSISTENCE_MODE=jdbc` queda fijado antes de publicar la release (ADR-0041).

---

### Edge Cases

- **Reingesta concurrente durante cálculo de embeddings**: un documento se reingiere (cambia `updated_at` y se reemplazan sus `chunk.id`) mientras `DocumentEmbedder` calcula vectores; `saveEmbeddings` debe bloquear el documento con `FOR UPDATE`, detectar la diferencia de `updated_at` (o alguna fila con `rowsUpdated == 0`), revertir toda la transacción (`setRollbackOnly()`) y devolver `false` sin modificar estado ni vectores.
- **Lotes mayores al tamaño máximo (`> 500` en conocimiento, `> 200` en catálogo) y lotes vacíos**: un documento con 1 250 chunks debe dividirse en sublotes de `500 + 500 + 250` (nunca `> 500`); una lista vacía en `findExistingHashes`, `touchSyncRunId` o `upsertProductChunks` debe devolver `Map.of()` o `0` sin abrir sentencia ni consulta `IN ()` vacía.
- **Dimensión de vector inválida o nula**: si un vector es `null` o su longitud difiere de `1024`, tanto `saveEmbeddings` como `upsertProductChunks` deben lanzar `TechnicalException(EMBEDDING_DIMENSION_MISMATCH)` antes de ejecutar SQL.
- **Orden Flyway antes del pool R2DBC (ADR-0041 / LAB-134)**: `ModuleSchemaMigrator` debe ejecutar `CREATE EXTENSION IF NOT EXISTS vector` antes de que el pool R2DBC abra su primera conexión; de lo contrario, el driver no descubre el OID del tipo `vector` y falla con `Cannot encode parameter`. Como `IndexOnStartupRunner` corre en `ApplicationRunner`, no debe disparar consultas R2DBC antes de que termine `ModuleSchemaMigrator` (ya garantizado porque `ModuleSchemaMigrator` corre como `initMethod` en creación de contexto).
- **Convivencia de dos gestores de transacciones y `DataSource` explícito**: al añadir `ConnectionFactory`, Spring Boot desactiva la autoconfiguración de `DataSource` (comprobado en LAB-133 y LAB-134). Mientras convivan `shoplab.persistence.mode=jdbc` y las búsquedas JDBC de LAB-139, `DatabaseConfig` debe declarar explícitamente `DataSource`, `DataSourceTransactionManager`, `JdbcTemplate` y `TransactionTemplate`, coexistiendo con `R2dbcTransactionManager` y `TransactionalOperator` sin ambigüedades (los adaptadores R2DBC usan `TransactionalOperator` inyectado explícitamente, nunca `@Transactional` ambiguo).
- **Contrapresión en `SyncCatalogUseCase` con `maxProducts`, última página vacía o fallo a mitad**: si `maxProducts` corta a mitad de una página, no se solicita la página siguiente ni se ejecuta `deleteStaleProducts`; si una página intermedia falla (HTTP, modelo o BD), el flujo cancela la lectura de páginas restantes, registra `FAILED` en `catalog_sync_run` y libera el arriendo `catalog_sync`.
- **Pérdida del arriendo en mitad de un documento o página larga**: si `renew` devuelve `false` antes de un lote de embeddings o antes de procesar una página/lote del catálogo, la ejecución debe abortar de inmediato sin escribir vectores obsoletos ni liberar un arriendo que ya pertenece a otro dueño.
- **`search_path` con `@ServiceConnection` y con `application.yml`**: `spring.r2dbc.properties.schema: retrieval,public` es obligatorio para que el tipo `vector` y sus operadores (en `public`) sean visibles junto a las tablas del esquema `retrieval`; en pruebas con `@ServiceConnection`, `TestDatabaseConfiguration` debe copiar `R2dbcProperties.getProperties()` vía `ConnectionFactoryOptionsBuilderCustomizer` (LAB-135).
- **BlockHound en Linux (`/dev/urandom`) y `scram` 3.3 (CVE-2026-53712)**: `r2dbc-postgresql` 1.1.3 requiere fijar `com.ongres.scram:scram-client` y `scram-common` en `3.3` (desviación LAB-134) para pasar Trivy, y en Linux la autenticación SCRAM sobre el bucle de eventos lee `/dev/urandom`, por lo que `HelpdeskBlockHoundIntegration` debe añadir únicamente el permiso exacto `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (LAB-135), sin permisos JDBC ni comodines.
- **Límite de `Statement.add()` con parámetros `IN` dinámicos**: en `R2dbcCatalogChunkStoreAdapter.findExistingHashes` y `touchSyncRunId`, PostgreSQL R2DBC admite arrays nativos (`external_id = ANY($1)` con `String[]`) en lugar de construir listas `IN ($1, $2, ...)`, manteniendo una única sentencia cacheable independiente del tamaño de página.
- **Conversión `jsonb` en R2DBC**: en `R2dbcCatalogChunkStoreAdapter.upsertProductChunks`, el parámetro `metadataJson` (`String`) se enlaza con `CAST($5 AS jsonb)` (o `$5::jsonb` / `Json.of(...)`), preservando la misma estructura JSON y los índices GIN/parciales de `V6` y `V7`.

## Requirements *(mandatory)*

### Functional Requirements

**Configuración R2DBC, dependencias y convivencia (`shoplab-retrieval-service`)**

- **FR-001**: `shoplab-retrieval-service/pom.xml` DEBE incorporar `spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql` (alcance `compile`), `io.r2dbc:r2dbc-pool`, `io.r2dbc:r2dbc-proxy` y `spring-boot-starter-opentelemetry` (sin versiones fijas; resueltas por el BOM de Spring Boot 4.1.2), más la fijación de `com.ongres.scram:scram-client` y `com.ongres.scram:scram-common` a `3.3` (desviación CVE-2026-53712 de LAB-134), y en ámbito `test` `spring-boot-testcontainers`, `testcontainers-r2dbc` y `opentelemetry-sdk-testing`. No DEBE subir versiones ajenas.
- **FR-002**: `shoplab-retrieval-service/src/main/resources/application.yml` DEBE configurar `spring.r2dbc.*` (`url: ${R2DBC_URL:r2dbc:postgresql://localhost:5432/retrieval}`, credenciales, `properties.schema: retrieval,public` y las cotas del pool de LAB-134: `initial-size: 2`, `max-size: 10`, `max-idle-time: 10m`, `max-acquire-time: 5s`, `validation-query: SELECT 1`), `shoplab.persistence.mode: ${SHOPLAB_PERSISTENCE_MODE:r2dbc}`, `management.otlp.metrics.export.enabled: false` (sin declarar endpoint OTLP) y el grupo de salud `readiness` incluyendo `r2dbc` junto a `readinessState` (y `db` mientras conviva `DataSource`).
- **FR-003**: `DatabaseConfig` DEBE declarar explícitamente el `DataSource` JDBC (Hikari desde `spring.datasource.*`), `JdbcTemplate`, `DataSourceTransactionManager` y `TransactionTemplate` necesarios mientras convivan `shoplab.persistence.mode=jdbc` y las búsquedas JDBC de LAB-139, asegurando que `ModuleSchemaMigrator` ejecute las migraciones Flyway (incluida `CREATE EXTENSION IF NOT EXISTS vector`) antes de que el pool R2DBC o cualquier bean abra conexiones.
- **FR-004**: El servicio DEBE soportar la propiedad `shoplab.persistence.mode=jdbc|r2dbc` con valor por defecto `r2dbc` (ADR-0041): en modo `r2dbc` (`havingValue = "r2dbc", matchIfMissing = true`) se activan los adaptadores R2DBC de esta historia; en modo `jdbc` (`havingValue = "jdbc"`) se activan los adaptadores JDBC equivalentes conservados durante una release en el subpaquete `..infrastructure.out.persistence.jdbc..`.

**Frontera de puertos con LAB-139**

- **FR-005**: Los puertos que hoy mezclan escritura/sincronización con búsqueda (`EmbeddingStorePort` y `CatalogChunkStorePort`) DEBEN separarse en puertos de escritura/indexado/sincronización (migrados en LAB-138 bajo `shoplab.persistence.mode`) y puertos dedicados de búsqueda vectorial (`KnowledgeVectorSearchPort` para `SearchChunksUseCase` y `ProductVectorSearchPort` para `SearchProductsUseCase`), que permanecen respaldados por sus adaptadores JDBC en `..infrastructure.out.persistence.jdbc..` junto con `JdbcLexicalSearchAdapter` y `ChunkFilterSql` hasta LAB-139. Ningún adaptador R2DBC en `..infrastructure.out.persistence` DEBE depender de JDBC ni de `BlockingCalls`.

**Adaptadores R2DBC de `document`, `chunk`, `indexing_lock` y `catalog_sync_run`**

- **FR-006**: `R2dbcKnowledgeBaseAdapter` (`KnowledgeBasePort`) DEBE implementar `replaceDocument(ParsedDocument)` en una única transacción reactiva (`TransactionalOperator`): upsert de `retrieval.document` con `RETURNING id, (xmax = 0) AS inserted` restableciendo `index_status = 'PENDING'`, `index_error = NULL`, `indexed_at = NULL` y `updated_at = now()`; borrado de los chunks anteriores del documento; e inserción de los nuevos chunks sin vector en sublotes `<= 500` mediante `Statement.add()`/`bind`, preservando exactamente el cálculo de `topic`, `type` y metadatos `jsonb`.
- **FR-007**: `R2dbcDocumentCatalogAdapter` (`DocumentCatalogPort`) DEBE implementar `listDocuments()` devolviendo un `Flux<DocumentSummary>` sobre `retrieval.document` (`source_type = 'KNOWLEDGE'`) unido a `retrieval.chunk`, con `chunk_count`, `index_status`, `index_error`, `updated_at`, `indexed_at` y orden estable `updated_at DESC, id`.
- **FR-008**: `R2dbcEmbeddingStoreAdapter` (`EmbeddingStorePort`) DEBE implementar `findDocuments(IndexScope, String)`, `saveEmbeddings(PendingDocument, List<ChunkEmbedding>, String)` y `markFailed(PendingDocument, String)` sobre R2DBC manteniendo íntegramente ADR-0017:
  - Los embeddings se calculan fuera de toda transacción de base de datos.
  - `saveEmbeddings` valida dimensiones (`1024` -> `EMBEDDING_DIMENSION_MISMATCH`) antes de abrir transacción; luego abre una transacción corta con `TransactionalOperator` que bloquea `retrieval.document` (`FOR UPDATE`), comprueba igualdad exacta de `updated_at` con `document.version()`, actualiza `retrieval.chunk` en sublotes `<= 500` con `Statement.add()`/`bind` y `io.r2dbc.postgresql.codec.Vector.of(...)`, verifica que cada fila afectó `1` registro y marca el documento `INDEXED`; si `updated_at` difiere o alguna fila devuelve `0`, marca `setRollbackOnly()` y emite `false`.
  - `markFailed` actualiza a `ERROR` solo cuando `updated_at` coincide y deja intactos los vectores previos.
- **FR-009**: `R2dbcIndexingLockAdapter` (`IndexingLockPort`) DEBE implementar `tryAcquire`, `renew`, `release` e `isHeld` sobre `retrieval.indexing_lock` calculando todas las caducidades exclusivamente con el reloj de PostgreSQL (`now() + make_interval(secs => $...)`, TTL por defecto 90 s, ADR-0033), y liberar los arriendos retenidos en parada ordenada mediante `SmartLifecycle` asíncrono sin `.block()` antes del cierre del pool R2DBC.
- **FR-010**: `R2dbcCatalogChunkStoreAdapter` (`CatalogChunkStorePort`) DEBE implementar con R2DBC todas las operaciones de escritura de chunks de producto y ciclo de vida de `retrieval.catalog_sync_run` (`findCatalogDocumentId`, `findExistingHashes`, `touchSyncRunId`, `upsertProductChunks` en sublotes `<= 200` usando `Statement.add()`/`bind` + `Vector.of(...)` y validando dimensión 1024, `deleteStaleProducts`, `createSyncRun`, `updateSyncProgress`, `completeSyncRun`, `failSyncRun`, `findLatestSyncRun`, `reconcileOrphanRunningRuns`).
- **FR-011**: Todos los adaptadores R2DBC DEBEN traducir los fallos de acceso a datos (`DataAccessException`, `R2dbcException`, `TransactionException`) a `TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, error)` sin importar ni construir `ResponseEntity` (constitución III).

**Sincronización del catálogo con `Flux` y contrapresión**

- **FR-012**: `SyncCatalogUseCase` DEBE recorrer las páginas de `CatalogClientPort.fetchPage(page, pageSize)` mediante un `Flux` dirigido por contrapresión (`prefetch = 1` / `concatMap(..., 1)`), de forma que nunca solicite la página `N+1` hasta haber procesado, embebido y persistido la página `N` ni cargue el catálogo completo en memoria, renovando el arriendo `catalog_sync` antes de cada página y antes de cada lote de embeddings y deteniendo la corrida si pierde el arriendo.

**Contratos HTTP, pruebas, BlockHound, ArchUnit y despliegue**

- **FR-013**: La pantalla de documentos (LAB-25) y los endpoints HTTP (`/api/documents`, `/api/knowledge/catalog/sync`, `/api/knowledge/catalog/sync/status`, más los de búsqueda) NO DEBEN sufrir ningún cambio de contrato, esquema JSON ni código de error `SLHD_*`, y NO DEBE añadirse ninguna migración de esquema Flyway.
- **FR-014**: `shoplab-retrieval-service` DEBE incorporar la base de pruebas reactivas de LAB-135 (`ReactivePersistenceIntegrationTestBase` con `@ServiceConnection` para R2DBC + `TestDatabaseConfiguration` que preserva `search_path: retrieval,public`) y probar con `StepVerifier` y Docker (`pgvector/pgvector:0.8.7-pg16`):
  - cada uno de los cinco adaptadores R2DBC (éxito, vacío, error traducido a `DATABASE_UNAVAILABLE`, rollback transaccional, descarte optimista por `updated_at`, cancelación de `Flux` sin fuga de pool);
  - concurrencia real del arriendo con dos suscriptores paralelos demostrando que nunca indexan a la vez;
  - contrapresión página a página de `SyncCatalogUseCase` con `Flux`;
  - comparación de tiempo de escritura de un lote de 500 chunks de 1024 dimensiones (R2DBC `Statement.add()` + `Vector` frente a JDBC `batchUpdate`), verificando tiempo R2DBC `<=` JDBC;
  - ejecución bajo `shoplab.persistence.mode=jdbc` verificando la vuelta atrás.
- **FR-015**: BlockHound DEBE permanecer activo en toda la suite sin permisos JDBC ni comodines (añadiendo únicamente `sun.security.provider.NativePRNG$RandomIO#implNextBytes` de LAB-135 para SCRAM en Linux junto a los dos permisos existentes no JDBC), con prueba negativa JDBC en hilo no bloqueante; y `ArchitectureTests` DEBE incorporar `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(transitionalPackages, transitionalClassSimpleNames)` de LAB-135 protegiendo todos los adaptadores R2DBC de `..infrastructure.out.persistence` y acotando explícitamente las exclusiones transitorias a `..persistence.jdbc..`, `..blocking..`, `DatabaseConfig` y `SpringAiEmbeddingAdapter` (con nota explícita de retirada en LAB-139).
- **FR-016**: `./mvnw -B -ntp verify` DEBE pasar en `shoplab-retrieval-service` (pruebas, BlockHound, ArchUnit, JaCoCo `>= 80 %`, Checkstyle y PMD sin violaciones).
- **FR-017**: Antes de publicar la release de `shoplab-retrieval-service`, `shoplab-infra` DEBE fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/retrieval-service/base/kustomization.yaml` (ADR-0041), y `shoplab-helpdesk/infra/docker-compose.yml` DEBE declarar `R2DBC_URL: r2dbc:postgresql://postgres:5432/retrieval` en `retrieval-service` para que `make up` con Ollama y `bge-m3` funcione en local en modo `r2dbc`.

### Key Entities

No se crean ni modifican tablas ni migraciones de esquema. Se operan las tablas existentes del esquema `retrieval`:

- **`retrieval.document`**: registro de documentos de conocimiento (`source_type = 'KNOWLEDGE'`) y documento sintético del catálogo (`catalog:olist`, `source_type = 'CATALOG'`), con `updated_at` como versión optimista, `index_status` (`PENDING`, `INDEXED`, `ERROR`), `index_error` e `indexed_at`.
- **`retrieval.chunk`**: fragmentos de texto y sus vectores `public.vector(1024)` con `embedding_model`, metadatos `jsonb`, `source_type` (`KNOWLEDGE` | `PRODUCT`), `external_id`, `content_hash` y `sync_run_id`. Los triggers `chunk_lexical_sync_*` (`V8`) siguen sincronizando `retrieval.chunk_lexical` de forma transparente.
- **`retrieval.indexing_lock`**: tabla de arriendo distribuido (`name`, `owner`, `locked_until` calculado con `now()` de PostgreSQL) para `embeddings` y `catalog_sync`.
- **`retrieval.catalog_sync_run`**: historial y progreso de corridas de sincronización del catálogo (`run_id`, `status`, contadores, `error_code`, `error_detail`, `started_at`, `finished_at`).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de las operaciones de escritura/listado de documentos, escritura de texto y vectores de chunks, arriendo `indexing_lock` y seguimiento `catalog_sync_run` se ejecutan en R2DBC sin usar `BlockingCalls` ni `Schedulers.boundedElastic()` para persistencia cuando `shoplab.persistence.mode=r2dbc`.
- **SC-002**: Un lote de 500 chunks con vectores de 1024 dimensiones escrito mediante R2DBC (`Statement.add()`/`bind` + `Vector`) registra una mediana de tiempo igual o menor que el adaptador JDBC conservado en la misma instancia PostgreSQL + pgvector, sin superar el tamaño de lote actual (`500` conocimiento, `200` catálogo).
- **SC-003**: En la prueba con dos suscriptores concurrentes sobre la misma base PostgreSQL, el número de ejecuciones simultáneas que indexan es siempre `<= 1` (0 solapamientos) y la reingesta concurrente produce `0` vectores escritos sobre versiones obsoletas.
- **SC-004**: En la sincronización de catálogo multipágina, el flujo `Flux` mantiene en vuelo como máximo `1` página a la vez (contrapresión verificada) sin cargar el catálogo completo en memoria.
- **SC-005**: Todos los contratos HTTP y la pantalla de documentos (LAB-25) pasan sin cambios, la vuelta atrás a `shoplab.persistence.mode=jdbc` pasa sus pruebas de integración, `./mvnw -B -ntp verify` pasa con cobertura JaCoCo `>= 80 %`, cero violaciones Checkstyle/PMD, cero bloqueos BlockHound en rutas R2DBC y ArchUnit protegiendo todos los adaptadores R2DBC.
- **SC-006**: `make up` en local con `docker compose`, Ollama y `bge-m3` levanta `retrieval-service` en modo `r2dbc` y completa un ciclo de subida, indexado y listado de documento sin errores.

## Assumptions

- **Decisión autónoma 1 (separación de puertos entre LAB-138 y LAB-139)**: dado que `EmbeddingStorePort` mezcla indexado (`DocumentEmbedder`) con búsqueda (`SearchChunksUseCase`) y `CatalogChunkStorePort` mezcla sincronización (`SyncCatalogUseCase`, `GetCatalogSyncStatusUseCase`) con búsqueda de productos (`SearchProductsUseCase`) sin solapamiento de métodos, LAB-138 extrae los puertos de búsqueda vectorial (`KnowledgeVectorSearchPort`, `ProductVectorSearchPort`) para mantener la búsqueda en JDBC hasta LAB-139 y dejar todos los adaptadores R2DBC de LAB-138 libres de dependencias JDBC y protegidos por ArchUnit desde ya.
- **Decisión autónoma 2 (alcance de repositorios y orden de merge)**: conforme a ADR-0041, se incluyen los tres repositorios afectados en orden `1) shoplab-infra` (fijar `SHOPLAB_PERSISTENCE_MODE=jdbc` en `dev` antes de publicar la release para no activar R2DBC en `dev` antes de LAB-139 ni alterar el orden `eval → catalog → chat → retrieval`) → `2) shoplab-retrieval-service` → `3) shoplab-helpdesk` (`R2DBC_URL` en `infra/docker-compose.yml` para funcionamiento local y `validation.md`).
- **Decisión autónoma 3 (observabilidad R2DBC alineada con LAB-134)**: se incorporan `r2dbc-proxy` y `spring-boot-starter-opentelemetry` con `management.otlp.metrics.export.enabled: false` y sin declarar endpoint OTLP (igual que `shoplab-service-template` tras LAB-134), además de `spring-boot-starter-data-r2dbc`, `r2dbc-postgresql`, `r2dbc-pool` y `scram` 3.3.
- **Límite con LAB-139**: `SpringAiEmbeddingAdapter` (que hoy usa `BlockingCalls` porque `EmbeddingModel` de Spring AI es síncrono), `ChunkFilterSql` (que usa `MapSqlParameterSource` de `spring-jdbc`) y los adaptadores de búsqueda (`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`, `JdbcLexicalSearchAdapter`) quedan fuera de alcance de LAB-138; la regla ArchUnit sin excepciones transitorias (`noJdbcOutsideFlyway()`) solo podrá activarse tras LAB-139 y la retirada de JDBC.
- **Dependencias previas satisfechas**: LAB-134 (configuración R2DBC en plantilla y `R2DBC_URL` en `shoplab-infra`), LAB-135 (base de pruebas `@ServiceConnection`, BlockHound `/dev/urandom` y `ReactivePersistenceArchitectureRules`) y LAB-129 (`shoplab-retrieval-service` extraído) están fusionadas en `main`.
- **Sin cambios de contrato ni esquema**: `shoplab-contracts`, `frontend/`, `ingest/` y las migraciones `V1`–`V8` de `retrieval` no cambian.
