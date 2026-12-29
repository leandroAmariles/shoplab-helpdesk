# Feature Specification: Búsqueda vectorial e híbrida con pgvector sobre R2DBC en `retrieval-service`

**Feature Branch**: `feature/LAB-139-retrieval-search-r2dbc`

**Created**: 2026-12-29

**Status**: Draft

**Input**: User description: "LAB-139 (F9-07). Como cliente del chat, quiero que la búsqueda de contexto sea reactiva hasta la base sin perder calidad, para que las respuestas sean igual de buenas y una pregunta cancelada no deje consultas corriendo." Depende de LAB-138, LAB-35, LAB-36; aplica ADR-0041 sobre ADR-0017, ADR-0024 y ADR-0038.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Búsqueda vectorial e híbrida (RRF) en R2DBC con filtros, índices HNSW y `SET LOCAL` aislado (Priority: P1)

Como cliente del chat (y como usuario de `GET /api/knowledge/search` y `GET /api/knowledge/products/search`), quiero que la búsqueda vectorial y la búsqueda híbrida (RRF de ADR-0038) se ejecuten con `DatabaseClient` y SQL propio sobre R2DBC manteniendo todos los filtros, el uso de los índices HNSW parciales y el ajuste por transacción de `hnsw.ef_search` y `hnsw.iterative_scan`, para que la recuperación sea reactiva hasta la base sin perder precisión ni contaminar otras conexiones del pool.

**Why this priority**: Es el núcleo funcional de la historia: cierra la migración a R2DBC de los tres puertos de lectura pendientes tras LAB-138 (`KnowledgeVectorSearchPort`, `ProductVectorSearchPort` y `LexicalSearchPort`) y elimina la dependencia de `ChunkFilterSql` sobre `spring-jdbc`.

**Independent Test**: Ejecutar con `shoplab.persistence.mode=r2dbc` contra PostgreSQL 16 + pgvector (`pgvector/pgvector:0.8.7-pg16`) las pruebas de integración de `R2dbcKnowledgeVectorSearchAdapter`, `R2dbcProductVectorSearchAdapter` y `R2dbcLexicalSearchAdapter` con `StepVerifier`, verificando modos `VECTOR` y `HYBRID`, filtros de conocimiento y catálogo, plan `EXPLAIN` usando `chunk_knowledge_embedding_hnsw_idx`, `chunk_product_embedding_hnsw_idx` y `chunk_lexical_tsv_gin_idx`, y no filtración de `hnsw.ef_search`, `hnsw.iterative_scan` ni `statement_timeout` en conexiones reutilizadas del pool.

**Acceptance Scenarios**:

1. **Given** `retrieval-service` en modo `r2dbc` con fragmentos de conocimiento y de catálogo indexados con `bge-m3` (y fragmentos sin vector o de otro modelo), **When** se invoca `GET /api/knowledge/search` (o `GET /api/knowledge/products/search`) en modo `VECTOR` o `HYBRID`, **Then** las ramas vectorial y léxica ejecutan SQL propio sobre R2DBC enviando el vector de consulta con el códec binario nativo del driver (`Vector.of(float[])`, sin literales `::public.vector`), respetan `embedding IS NOT NULL` y `embedding_model` activo (ADR-0017), fusionan con RRF (ADR-0038) y devuelven la misma respuesta HTTP (incluyendo compatibilidad byte a byte sin `searchMode` o con `VECTOR`, y degradación de rama en `HYBRID`).
2. **Given** consultas con filtros de metadatos de conocimiento (`sourceType`, `topics`, `documentType`) y de producto (`category`/`category_en`, `minPrice`, `maxPrice`, `inStock`, LAB-36), **When** se ejecutan sobre R2DBC en modo `VECTOR` e `HYBRID`, **Then** ambas ramas aplican exactamente los mismos predicados mediante un constructor de filtros compartido libre de `spring-jdbc` (reemplazando `ChunkFilterSql` en la vía R2DBC), excluyendo fragmentos sin precio numérico en rangos de precio y rechazando filtros inválidos con `422` igual que hoy.
3. **Given** una consulta vectorial de conocimiento y una de catálogo en modo `r2dbc`, **When** la prueba de integración inspecciona el plan con `EXPLAIN` (forzando plan de índice o con volumen suficiente, según la evidencia de LAB-133), **Then** PostgreSQL utiliza `chunk_knowledge_embedding_hnsw_idx` para `KNOWLEDGE` y `chunk_product_embedding_hnsw_idx` para `PRODUCT` (y `chunk_lexical_tsv_gin_idx` en la rama léxica).
4. **Given** una consulta vectorial en modo `r2dbc` (con `hnsw.ef_search` configurado por propiedad, valor por defecto `40` igual al defecto de pgvector, y `hnsw.iterative_scan = relaxed_order`), **When** se ejecuta la búsqueda y termina con éxito, con error o tras cancelación, **Then** ambos parámetros (y `statement_timeout` de la rama) se fijan con `SET LOCAL` dentro de la misma transacción de la consulta y una consulta posterior en el pool observa los valores por defecto de sesión de PostgreSQL (cero fugas entre peticiones).
5. **Given** un fallo de base de datos o un agotamiento del tiempo máximo de rama (`SET LOCAL statement_timeout`), **When** ocurre durante una búsqueda vectorial o léxica, **Then** el adaptador traduce el fallo a `TechnicalException(DATABASE_UNAVAILABLE)` fuera de la transacción (sin construir `ResponseEntity`) y `HybridSearchExecutor` aplica las reglas vigentes de degradación o propagación de ADR-0038.

---

### User Story 2 - Cancelación real de la consulta en PostgreSQL al cancelar la petición (Priority: P1)

Como cliente del chat, quiero que al cancelar una búsqueda la sentencia en curso se detenga en PostgreSQL y no quede consumiendo conexión ni CPU, sin que la cancelación pueda afectar a la siguiente petición que use el pool.

**Why this priority**: Es un criterio de aceptación explícito de LAB-139 y la razón técnica principal de ADR-0041; cancelar la suscripción Reactor no detiene la sentencia en PostgreSQL sin `PostgresqlConnection.cancelRequest()`.

**Independent Test**: Retener la consulta de búsqueda desde otra transacción (p. ej. bloqueo determinista sobre la tabla o consulta controlada), comprobar su presencia activa en `pg_stat_activity`, cancelar la suscripción (y también cortar una petición HTTP real `GET /api/knowledge/search` en modo `vector` y `hybrid`) y verificar que la sentencia desaparece de `pg_stat_activity` mientras el bloqueo sigue puesto, con `r2dbc.pool.acquired == 0` y sin cancelar ninguna sentencia posterior tras ciclos repetidos con pool pequeño.

**Acceptance Scenarios**:

1. **Given** una búsqueda vectorial o léxica en curso en PostgreSQL sobre R2DBC (con `ConnectionPool` y `r2dbc-proxy` activos), **When** el suscriptor cancela el `Mono`, **Then** el adaptador desenvuelve `Wrapped` en bucle (`PooledConnection → proxy r2dbc-proxy → PostgresqlConnection`), invoca `PostgresqlConnection.cancelRequest()`, cierra la conexión física y cierra el envoltorio para que el pool la invalide en lugar de reutilizarla.
2. **Given** una prueba determinista con la sentencia retenida y visible en `pg_stat_activity`, **When** se cancela la búsqueda, **Then** la consulta desaparece de `pg_stat_activity` en menos de 2 segundos mientras el bloqueo sigue activo y el contador `r2dbc.pool.acquired` vuelve a `0`.
3. **Given** un pool de tamaño acotado (p. ej. `max-size = 1` o `2`) sometido a cancelaciones repetidas de búsqueda seguidas de consultas normales, **When** se ejecutan las consultas posteriores, **Then** ninguna sentencia posterior resulta cancelada y todas completan con los resultados esperados (eliminando el riesgo no probado de ADR-0041).
4. **Given** una petición HTTP `GET /api/knowledge/search` (modo `VECTOR` y modo `HYBRID`), **When** el cliente corta la conexión antes de recibir respuesta, **Then** la cancelación se propaga hasta el adaptador R2DBC (y a ambas ramas en paralelo en `HYBRID`, así como a la llamada HTTP de embeddings si seguía en curso) y detiene la consulta en PostgreSQL.

---

### User Story 3 - Embeddings reactivos con `WebClient` sin `BlockingCalls` ni `boundedElastic` (Priority: P1)

Como operador del servicio de recuperación, quiero que el cálculo de embeddings contra el gateway de modelos use un cliente HTTP reactivo (`WebClient`) en lugar del cliente síncrono de Spring AI envuelto en `BlockingCalls`, para que todo el camino de búsqueda (embedding + base de datos) sea no bloqueante de extremo a extremo, cancelable y libre de saltos a `boundedElastic`.

**Why this priority**: Requisito explícito del coordinador para LAB-139 (heredado de LAB-138): eliminar `SpringAiEmbeddingAdapter` de las exclusiones transitorias de ArchUnit y dejar `BlockingCalls` confinado exclusivamente a los adaptadores JDBC de convivencia.

**Independent Test**: Ejecutar pruebas unitarias y de integración con WireMock (incluida `ServiceHttpBehaviourTests`) sobre el nuevo adaptador reactivo de embeddings bajo BlockHound, verificando cuerpo JSON, cabeceras (`Authorization`, `x-shoplab-request-id`, `traceparent` única), timeout, validación de 1 024 dimensiones, traducción de errores (`429`/`budget_exceeded`, `401`/`403`/`404`/`5xx`, fallos de red) y cancelación de la llamada HTTP en vuelo.

**Acceptance Scenarios**:

1. **Given** un texto o lote de textos con un `EmbeddingPurpose` y un `requestId` en el contexto de Reactor, **When** el adaptador `EmbeddingPort` llama a `POST {spring.ai.openai.base-url}/embeddings` con `WebClient`, **Then** envía el mismo contrato OpenAI-compatible (`model`, `input`, `user = purpose:...`, `Authorization: Bearer {api-key}`, `x-shoplab-request-id`, sin duplicar `traceparent` con OTel), usa las mismas propiedades `spring.ai.openai.*` (sin cambios en `dev` ni en compose) y devuelve los vectores de 1 024 dimensiones en el mismo orden.
2. **Given** respuestas de error del gateway (`type = budget_exceeded`, HTTP `401`/`403`/`404`/`429`/`5xx`, timeout o fallo de red, número incorrecto de vectores o dimensión distinta a 1 024), **When** falla la llamada, **Then** traduce exactamente a los mismos códigos tipados (`EMBEDDING_BUDGET_EXCEEDED`, `EMBEDDING_SERVICE_UNAVAILABLE`, `EMBEDDING_SERVICE_FAILED`, `EMBEDDING_DIMENSION_MISMATCH`) sin registrar en los logs el texto de la consulta ni el cuerpo devuelto por el gateway.
3. **Given** una llamada de embeddings en curso contra un gateway lento, **When** el suscriptor cancela la operación (por cancelación HTTP o timeout de rama híbrida), **Then** la petición HTTP reactiva se cancela sin ocupar hilos de `boundedElastic` y bajo BlockHound sin excepciones nuevas.
4. **Given** la sustitución de `SpringAiEmbeddingAdapter`, **When** se comprueba que nada más en `src/main` ni `src/test` usa Spring AI ni `openai-java`, **Then** se retira `spring-ai-starter-model-openai` (y `spring-ai-bom`) de `shoplab-retrieval-service/pom.xml` y se registra una nota breve y datada en `docs/adr/0017-embeddings-solo-en-retrieval.md` (sin reescribir el ADR).

---

### User Story 4 - Paridad con JDBC y métricas de recuperación de LAB-28 sin regresión (Priority: P1)

Como responsable de calidad RAG (Principio V de la Constitución), quiero demostrar tanto en pruebas automatizadas como mediante las métricas de LAB-28 (`recall@k`, `hit@k`, `MRR`) sobre el golden dataset que los resultados de búsqueda con R2DBC son equivalentes a los de JDBC y no degradan ninguna métrica.

**Why this priority**: Criterio de aceptación explícito de LAB-139 y mandato del Principio V de la Constitución ("Prompt, chunking, embedding or retrieval changes without an evaluation result are rejected").

**Independent Test**: (1) Ejecutar la batería comparativa automatizada de búsqueda (`VECTOR`, filtrada e `HYBRID`, conocimiento y productos) comparando R2DBC frente a JDBC sobre el mismo conjunto de datos; y (2) ejecutar `python -m shoplab_eval retrieval` contra el compose local (Ollama + `bge-m3`) primero con `SHOPLAB_PERSISTENCE_MODE=jdbc` y luego con `SHOPLAB_PERSISTENCE_MODE=r2dbc` sobre la misma base indexada, comparando `recall@k` y `MRR` en `validation.md` dentro del mismo PR de `shoplab-helpdesk`.

**Acceptance Scenarios**:

1. **Given** el mismo corpus de conocimiento y catálogo en PostgreSQL + pgvector, **When** se ejecutan las mismas consultas (`VECTOR`, filtradas por `topic`/`documentType`/`category`/`minPrice`/`maxPrice`/`inStock` e `HYBRID`) en modo `jdbc` y en modo `r2dbc`, **Then** los resultados (documentos, fragmentos, orden, puntuaciones coseno y `fusedScore`, `branches` y degradación) coinciden con la tolerancia numérica esperada de doble precisión.
2. **Given** el corpus completo de `data/kb` indexado con `bge-m3` en local (`docker compose` con Ollama), **When** se ejecuta `shoplab-eval retrieval` (LAB-28) en modo `vector` y en modo `hybrid` sobre `golden.jsonl` (y `golden-lexical.jsonl`) comparando `jdbc` frente a `r2dbc` sobre la misma base, **Then** `recall@k`, `hit@k` y `MRR` en `r2dbc` no son inferiores a los de `jdbc`, y la tabla comparativa junto con los comandos exactos quedan registrados en `specs/LAB-139-retrieval-search-r2dbc/validation.md` en el mismo PR.

---

### User Story 5 - Convivencia `jdbc|r2dbc`, `DatabaseConfig` sin `DataSource` en `r2dbc`, ArchUnit, BlockHound y entorno local (Priority: P1)

Como equipo de ingeniería y plataforma, quiero que los adaptadores de búsqueda JDBC se conserven una release detrás de `shoplab.persistence.mode=jdbc`, que en modo `r2dbc` no exista ningún bean `DataSource`, que ArchUnit y BlockHound cierren las exclusiones transitorias pendientes (salvo el paquete JDBC) y que el entorno local con Ollama y `bge-m3` funcione sin alterar el pin `jdbc` de `dev`.

**Why this priority**: Completa el patrón de migración de LAB-136/ADR-0041 en `retrieval-service` para que LAB-142 pueda activar `r2dbc` en `dev` con un solo commit y luego retirar limpiamente todo el paquete JDBC y `BlockingCalls`.

**Acceptance Scenarios**:

1. **Given** `shoplab.persistence.mode=r2dbc` (valor por defecto), **When** arranca `retrieval-service`, **Then** se activan los 8 adaptadores R2DBC (los 5 de LAB-138 más los 3 de búsqueda de LAB-139), **no existe ningún bean `javax.sql.DataSource`** (Flyway migra con un `DriverManagerDataSource` privado sin pool dentro de `DatabaseConfig`), `/actuator/health/readiness` incluye `readinessState,r2dbc` (sin `db`) y responde `UP`, y el modo activo queda registrado en el log de arranque.
2. **Given** `shoplab.persistence.mode=jdbc`, **When** arranca `retrieval-service`, **Then** `JdbcPersistenceConfig` (en `..persistence.jdbc..`) crea el `HikariDataSource` y se activan los 8 adaptadores JDBC (incluidos los 3 de búsqueda ahora anotados con `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`) sin cambios de esquema; un valor inválido de `shoplab.persistence.mode` impide arrancar nombrando la propiedad.
3. **Given** `ArchitectureTests` y `BlockHound` en `./mvnw -B -ntp verify`, **When** corre la suite completa, **Then** `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig"))` pasa **sin `SpringAiEmbeddingAdapter`** en las exclusiones (y `BlockingCalls` no tiene ningún llamador fuera de `..persistence.jdbc..`), la regla anti-dependencia hacia `..persistence.jdbc..` y la prohibición de `Schedulers` en adaptadores R2DBC pasan, BlockHound corre sin permisos JDBC ni comodines, todos los contratos HTTP de `shoplab-contracts` pasan sin cambios, y JaCoCo `>= 80 %`, Checkstyle y PMD pasan sin violaciones.
4. **Given** el pin `SHOPLAB_PERSISTENCE_MODE=jdbc` ya presente en `shoplab-infra` (`65b52ed`, LAB-138) y la nueva release de `shoplab-retrieval-service` actualizada en `shoplab-helpdesk/infra/docker-compose.yml`, **When** se comprueba el entorno local, **Then** `make up-all` levanta `retrieval-service` en modo `r2dbc` con Ollama y `bge-m3` sirviendo búsquedas vectoriales e híbridas, y `make up` (clúster de `dev`) levanta sano sin pasadas extra con `retrieval-service` en `jdbc` hasta LAB-142.

---

### Edge Cases

- **Cancelación antes de obtener conexión del pool**: si la petición se cancela mientras espera en el pool (`max-acquire-time: 5s`), no existe conexión ni sentencia abierta; no se intenta `cancelRequest()` y la petición deja de esperar.
- **Cancelación justo al terminar la consulta (carrera de cierre)**: si la consulta ya terminó y liberó la conexión cuando llega la cancelación, no se envía `cancelRequest()` sobre una conexión ya devuelta al pool ni se cierra dos veces.
- **Desenvoltura de `Connection` con `r2dbc-pool` y `r2dbc-proxy`**: el orden de envoltorios en Spring Boot 4.1.2 es `PooledConnection → proxy r2dbc-proxy → PostgresqlConnection` (verificado en bytecode en LAB-137 y `JdkProxyFactory`). El bucle de desenvoltura usa `io.r2dbc.spi.Wrapped.unwrap()` hasta alcanzar `PostgresqlConnection` (con límite de seguridad o `!= next` para evitar bucles).
- **Conexiones y transacciones en búsqueda híbrida**: una búsqueda híbrida ejecuta la rama vectorial y la rama léxica en paralelo, usando **2 conexiones del pool** (ADR-0038, ADR-0041). Al cancelar la petición HTTP (o al vencer `branchTimeout`), ambas ramas deben cancelar su sentencia en PostgreSQL y descartar su conexión sin dejar fugas (`r2dbc.pool.acquired == 0`).
- **Degradación híbrida sin vector (`queryVector == null`)**: si el adaptador de embeddings falla o supera su timeout, `HybridSearchExecutor` llama a `LexicalSearchPort` con `queryVector == null`; `R2dbcLexicalSearchAdapter` debe emitir `CAST(0.0 AS double precision) AS score` sin enlazar ni tocar la columna `embedding`, igual que JDBC.
- **Dimensión inválida o vector nulo en búsqueda**: un vector nulo o con longitud distinta a `1024` debe rechazarse antes de abrir conexión/transacción (`TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`).
- **Consulta léxica vacía, solo signos de puntuación, solo palabras vacías o con operadores hostiles (`&`, `|`, `!`, `'`, `\`, `:*`)**: devuelve lista vacía sin error y sin interpretar texto del usuario como sintaxis `tsquery`; consultas más largas que `maxQueryChars` se truncan antes de enviarlas a PostgreSQL.
- **Filtros nulos, lista de temas vacía, `category` con guiones bajos y `reference_price` nulo/no numérico**: el constructor de filtros R2DBC debe enlazar parámetros posicionales (`$1`, `$2`, ...) usando `= ANY($n)` con `String[]` para `topics` (en lugar de `IN (:topics)` de Spring JDBC), `lower(replace(...))` para `category`/`category_en`, y `jsonb_typeof(...) = 'number'`/`'boolean'` para precio y stock, devolviendo lista vacía cuando no haya coincidencias.
- **`SET LOCAL hnsw.ef_search` seguro**: `ef_search` se valida al arrancar como entero positivo acotado (`1..1000`, defecto `40`) y nunca proviene de parámetros HTTP del usuario; `SET LOCAL` en PostgreSQL no admite placeholder `$1` en el comando `SET`, por lo que se formatea exclusivamente desde el `int` validado de configuración (o `set_config('hnsw.ef_search', $1, true)`).
- **Índice HNSW en tablas pequeñas (`EXPLAIN` en pruebas)**: como demostró LAB-133 (`specs/LAB-133-r2dbc-persistence-adr/validation.md`), con pocos fragmentos PostgreSQL prefiere `Seq Scan` o `Bitmap Index Scan` + `Sort`. La prueba `EXPLAIN` debe forzar `SET LOCAL enable_seqscan = off; SET LOCAL enable_bitmapscan = off; SET LOCAL enable_sort = off` (o poblar suficientes filas tras `VACUUM` + `ANALYZE`) para verificar que la consulta es elegible para `chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx`.
- **Pruebas con contextos de aplicación contra `localhost:5432` (lección de LAB-138)**: toda prueba que arranque un contexto de Spring sin `@ServiceConnection` (incluidas pruebas de `DatabaseConfig` o cierre de contexto) debe pasar `spring.datasource.*` y `spring.r2dbc.*` desde `SharedPostgres.instance()` (por `Initializer` o argumentos de línea de comandos); ninguna prueba debe tocar `localhost:5432`.
- **Sin bean `DataSource` en modo `r2dbc`**: las pruebas de integración existentes en `shoplab-retrieval-service` que hoy inyectan `JdbcTemplate` o `DataSource` en modo `r2dbc` deben pasarse a `DatabaseClient` (o usar un `DataSource` local no-bean cuando prueben migraciones o comparativas JDBC/R2DBC), mientras las pruebas específicas de los adaptadores JDBC fijan `shoplab.persistence.mode=jdbc`.
- **Ausencia de servidor MCP en `retrieval-service`**: el criterio de Jira «La herramienta MCP de búsqueda del servicio usa el mismo adaptador» es **N/A** en el estado actual (sin servidor MCP todavía, LAB-129 FR-025).

## Clarifications

### Session 2026-12-29 (decidido por el coordinador)

Decisiones explícitas confirmadas por el coordinador para cerrar el alcance y el diseño de LAB-139:

- **Q1 (`SpringAiEmbeddingAdapter` y dependencia Spring AI)**: **Opción A** — sustituir `SpringAiEmbeddingAdapter` por un adaptador reactivo sobre `WebClient` contra `POST {spring.ai.openai.base-url}/embeddings`, conservando exactamente las propiedades `spring.ai.openai.*`, cabeceras (`Authorization`, `x-shoplab-request-id`), validación de 1 024 dimensiones, traducción de errores y propagación de cancelación. Retirar `spring-ai-starter-model-openai` (y `spring-ai-bom`) de `shoplab-retrieval-service/pom.xml` **solo** tras verificar que nada más lo usa en `main` ni en `test` (incluida autoconfiguración/BOM), y anotar el cambio en `docs/adr/0017-embeddings-solo-en-retrieval.md` con una nota breve y datada (sin reescribir el ADR).
- **Q2 (Herramienta MCP de búsqueda)**: **N/A** — `shoplab-retrieval-service` (`origin/main` `767a79c`) no tiene servidor ni herramienta MCP (excluido en LAB-129 FR-025 y pendiente en `docs/mapa-servicios.md`). No se crea servidor MCP en LAB-139; el coordinador lo anotará en Jira. Cuando se incorpore el servidor MCP, consumirá el mismo puerto de entrada `SearchChunksServicePort`.
- **Q3 (`BlockingCalls` y regla ArchUnit durante la convivencia)**: **Opción B** — mantener `..shared.infrastructure.out.blocking..`, `..infrastructure.out.persistence.jdbc..` y `DatabaseConfig` como exclusiones transitorias en `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(...)` (igual que `eval-service` en `migration-pattern.md` §8), retirando únicamente `SpringAiEmbeddingAdapter`. Al quedar `BlockingCalls` sin ningún llamador fuera de `..persistence.jdbc..`, podrá borrarse limpiamente junto al paquete JDBC en LAB-142.
- **Q4 (`DatabaseConfig`, `readiness` y `shoplab-infra`)**: alinear `DatabaseConfig` + `JdbcPersistenceConfig` + `readiness` (`readinessState,r2dbc`, sin `db`, actualizando `ServiceHttpBehaviourTests` de `components.db` a `components.r2dbc`) al patrón de LAB-136/`eval-service`, eliminando el bean `DataSource` en modo `r2dbc`. Confirmado que **no hay PR en `shoplab-infra`** porque `apps/retrieval-service/base/kustomization.yaml` (`65b52ed`) ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL` desde LAB-138. Orden de merge de implementación: `1) shoplab-retrieval-service (+ release) → 2) shoplab-helpdesk`.
- **Q5 (`SET LOCAL hnsw.ef_search`)**: ejecutar `SET LOCAL hnsw.ef_search` con valor configurable por propiedad (defecto `40`, igual al defecto de pgvector) junto a `SET LOCAL hnsw.iterative_scan = relaxed_order` dentro de la misma transacción de la consulta vectorial, comprobando en integración que no se filtra a otras conexiones del pool.

## Requirements *(mandatory)*

### Functional Requirements

**Adaptadores R2DBC de búsqueda vectorial y léxica (`shoplab-retrieval-service`)**

- **FR-001**: `shoplab-retrieval-service` DEBE implementar sobre R2DBC (`DatabaseClient` y SQL propio) los tres adaptadores de búsqueda en `com.shoplab.retrieval.infrastructure.out.persistence`, anotados con `@DependsOn("moduleSchemaMigrator")` y `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "r2dbc", matchIfMissing = true)`:
  - `R2dbcKnowledgeVectorSearchAdapter` (`KnowledgeVectorSearchPort`): `search(float[], String, int)`, `search(float[], String, int, MetadataFilterCriteria)` y `hasChunksFromOtherModels(String)`;
  - `R2dbcProductVectorSearchAdapter` (`ProductVectorSearchPort`): `searchProducts(float[], String, int)` y `searchProducts(float[], String, int, MetadataFilterCriteria)`;
  - `R2dbcLexicalSearchAdapter` (`LexicalSearchPort`): `searchKnowledge(...)` y `searchProducts(...)` sobre `retrieval.chunk_lexical` y `retrieval.chunk` (ADR-0038).
  Las firmas de los puertos de entrada y salida, el dominio, los casos de uso (`SearchChunksUseCase`, `SearchProductsUseCase`, `HybridSearchExecutor`), los controladores y los DTOs HTTP NO DEBEN cambiar.
- **FR-002**: Todas las consultas vectoriales y léxicas con vector en R2DBC DEBEN enviar el vector de consulta mediante el códec binario nativo del driver (`io.r2dbc.postgresql.codec.Vector.of(float[])`, ADR-0041 / LAB-133) sin construir literales de texto `::public.vector`, y validar la dimensión (`1024`) antes de abrir conexión (`TechnicalException(EMBEDDING_DIMENSION_MISMATCH)`). En modo híbrido degradado (`queryVector == null`), `R2dbcLexicalSearchAdapter` DEBE devolver `score = 0.0` sin tocar la columna `embedding`.
- **FR-003**: Un constructor de filtros SQL compartido fuera de `..persistence.jdbc..` (libre de `org.springframework.jdbc..`, reemplazando el uso de `ChunkFilterSql` en R2DBC) DEBE aplicar los mismos predicados de ADR-0017 y LAB-36 en las ramas vectorial y léxica: `embedding IS NOT NULL`, `embedding_model`, `source_type` (`KNOWLEDGE` | `PRODUCT`), `topics` (con `= ANY($n)` y `String[]`), `documentType`, `category` / `category_en` (insensible a mayúsculas y `_`), `minPrice`, `maxPrice` (protegidos con `jsonb_typeof(...) = 'number'`) e `inStock` (protegido con `jsonb_typeof(...) = 'boolean'`). La conversión común de filas/formato de título y sección de producto NO DEBE duplicarse de forma divergente ni importar clases de `..persistence.jdbc..`.
- **FR-004**: Las consultas vectoriales R2DBC DEBEN preservar el uso de los índices HNSW parciales por tipo (`chunk_knowledge_embedding_hnsw_idx` y `chunk_product_embedding_hnsw_idx`) y la rama léxica el índice GIN `chunk_lexical_tsv_gin_idx`, verificado mediante `EXPLAIN` en las pruebas de integración.
- **FR-005**: Cada consulta vectorial R2DBC DEBE ejecutarse en una transacción explícita que fije mediante `SET LOCAL` (o `set_config(..., true)`) dentro de esa misma transacción:
  - `hnsw.iterative_scan = relaxed_order`;
  - `hnsw.ef_search` a partir de una propiedad validada de configuración (`shoplab.retrieval.search.hnsw-ef-search`, entero positivo `1..1000`, valor por defecto `40` igual al defecto de pgvector);
  - `statement_timeout` con el tiempo máximo de rama (`shoplab.retrieval.hybrid.branch-timeout`, en milisegundos, ADR-0041).
  La rama léxica DEBE fijar igualmente `SET LOCAL statement_timeout` dentro de su transacción. Ningún parámetro `SET LOCAL` DEBE filtrarse a otra conexión del pool tras éxito, error o cancelación.

**Cancelación real en PostgreSQL**

- **FR-006**: Las consultas de búsqueda de `R2dbcKnowledgeVectorSearchAdapter`, `R2dbcProductVectorSearchAdapter` y `R2dbcLexicalSearchAdapter` DEBEN ejecutar sobre una conexión obtenida del `ConnectionFactory` envuelto (para preservar la observación de `r2dbc-proxy`) y, al cancelarse la suscripción mientras la sentencia sigue en curso, DEBEN:
  1. desenvolver en bucle `io.r2dbc.spi.Wrapped.unwrap()` (`PooledConnection → proxy r2dbc-proxy → PostgresqlConnection`);
  2. invocar `PostgresqlConnection.cancelRequest()`;
  3. cerrar la conexión física (`PostgresqlConnection.close()`) y después cerrar el envoltorio del pool para que `r2dbc-pool` la invalide en lugar de devolverla a las ociosas, encadenando cada paso con `onErrorComplete()` para que un fallo no impida la limpieza.
  Tras completar o fallar normalmente, la conexión hace rollback/commit y vuelve al pool mediante `close()` del envoltorio, sin cancelar nada.
- **FR-007**: La traducción de errores de base de datos en los tres adaptadores R2DBC DEBE realizarse fuera de la transacción usando `R2dbcPersistenceErrors` (`TechnicalException(ResponseCodeEnum.DATABASE_UNAVAILABLE, cause)`), sin construir ni importar `ResponseEntity`.

**Embeddings reactivos sin `BlockingCalls`**

- **FR-008**: `SpringAiEmbeddingAdapter` DEBE sustituirse por un adaptador reactivo sobre `WebClient` (`WebClientEmbeddingAdapter` implementando `EmbeddingPort`) contra `POST {spring.ai.openai.base-url}/embeddings`, sin `BlockingCalls` ni `Schedulers.boundedElastic()`:
  - reutiliza las propiedades existentes `spring.ai.openai.base-url`, `spring.ai.openai.api-key`, `spring.ai.openai.timeout` y `spring.ai.openai.embedding.model`, más `shoplab.retrieval.embedding.model-name`;
  - envía `Authorization: Bearer <api-key>`, `model`, `input`, `user` (`purpose:...`) y `x-shoplab-request-id` desde Reactor Context (con una única cabecera `traceparent` compatible con OpenTelemetry, siguiendo el mismo patrón de `CatalogConfiguration`);
  - valida conteo de vectores y dimensión `1024` (`EMBEDDING_DIMENSION_MISMATCH`) y traduce errores del gateway a `EMBEDDING_BUDGET_EXCEEDED`, `EMBEDDING_SERVICE_UNAVAILABLE` y `EMBEDDING_SERVICE_FAILED` sin loguear el texto de la consulta ni el cuerpo de error;
  - propaga la cancelación al cliente HTTP reactivo cuando se cancela la suscripción.
- **FR-009**: Tras comprobar que ninguna otra clase en `shoplab-retrieval-service` (`src/main` ni `src/test`, incluida autoconfiguración y BOM) usa Spring AI ni `openai-java`, DEBEN retirarse `spring-ai-starter-model-openai`, `spring-ai-bom` y `<spring-ai.version>` de `shoplab-retrieval-service/pom.xml` (y retirar el permiso `JvmBuiltInsPackageFragmentProvider#findPackage` de `HelpdeskBlockHoundIntegration` si ya no se invoca `kotlin-reflect`), añadiendo una nota breve y datada en `shoplab-helpdesk/docs/adr/0017-embeddings-solo-en-retrieval.md` (sin reescribir el ADR).

**Convivencia `jdbc|r2dbc`, `DatabaseConfig`, ArchUnit, BlockHound y MCP**

- **FR-010**: Los tres adaptadores JDBC de búsqueda (`JdbcKnowledgeVectorSearchAdapter`, `JdbcProductVectorSearchAdapter`, `JdbcLexicalSearchAdapter` en `..persistence.jdbc..`) DEBEN anotarse con `@ConditionalOnProperty(name = "shoplab.persistence.mode", havingValue = "jdbc")`, conservando la vuelta atrás de una release de ADR-0041 junto a los 5 adaptadores JDBC de LAB-138 y `ChunkFilterSql` / `VectorLiteral` (que permanecen aislados en `..persistence.jdbc..`).
- **FR-011**: `DatabaseConfig`, `PersistenceProperties` y `JdbcPersistenceConfig` DEBEN alinearse al patrón de LAB-136 (`migration-pattern.md` §1–§3):
  - `PersistenceProperties` valida `shoplab.persistence.mode=jdbc|r2dbc` (defecto `r2dbc`, sin distinguir mayúsculas; valor inválido impide arrancar nombrando la propiedad) y el servicio registra el modo activo en el log de arranque;
  - `DatabaseConfig` migra Flyway en `moduleSchemaMigrator(...)` con un `DriverManagerDataSource` privado **sin pool y sin exponer bean `DataSource`** (usando `ObjectProvider<JdbcConnectionDetails>` si existe vía `@ServiceConnection` y recurriendo a `DataSourceProperties` en producción), de modo que en `mode=r2dbc` no existe ningún bean `javax.sql.DataSource`;
  - `JdbcPersistenceConfig` en `..persistence.jdbc..` (`@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "jdbc")`) declara el `HikariDataSource`, `JdbcTemplate`, `DataSourceTransactionManager` y `TransactionTemplate` solo en modo `jdbc`;
  - `application.yml` cambia `management.endpoint.health.group.readiness.include` a `readinessState,r2dbc` (retirando `db`), y `ServiceHttpBehaviourTests` pasa a verificar `$.components.r2dbc.status`.
- **FR-012**: `ArchitectureTests` DEBE actualizar la regla de LAB-135 a `ReactivePersistenceArchitectureRules.noJdbcOutsideFlyway(List.of("..infrastructure.out.persistence.jdbc..", "..shared.infrastructure.out.blocking.."), List.of("DatabaseConfig"))` (retirando `SpringAiEmbeddingAdapter`), mantener la regla que prohíbe depender de `..infrastructure.out.persistence.jdbc..` desde fuera de ese paquete y prohibir `Schedulers` en los adaptadores R2DBC (`..infrastructure.out.persistence` fuera de `..jdbc..`). `BlockingCalls` NO DEBE tener ningún llamador fuera de `..infrastructure.out.persistence.jdbc..`. BlockHound DEBE mantenerse activo en toda la suite sin permisos JDBC ni comodines.
- **FR-013**: El criterio «La herramienta MCP de búsqueda del servicio usa el mismo adaptador» queda documentado como **N/A** (no existe servidor MCP en `shoplab-retrieval-service`, LAB-129 FR-025). NO DEBE crearse un servidor MCP en LAB-139.

**Pruebas, métricas LAB-28 y entornos**

- **FR-014**: `shoplab-retrieval-service` DEBE respaldar con pruebas automatizadas (`StepVerifier` con plazo, Testcontainers `pgvector/pgvector:0.8.7-pg16`, WireMock, BlockHound y ArchUnit):
  - los tres adaptadores R2DBC de búsqueda (vectorial, filtros LAB-36, híbrida RRF, degradación `queryVector == null`, entradas hostiles léxicas, errores traducidos a `DATABASE_UNAVAILABLE`, dimensión inválida, spans `r2dbc.query` sin valores de parámetros);
  - planes `EXPLAIN` confirmando uso de `chunk_knowledge_embedding_hnsw_idx`, `chunk_product_embedding_hnsw_idx` y `chunk_lexical_tsv_gin_idx`;
  - `SET LOCAL` de `hnsw.ef_search`, `hnsw.iterative_scan` y `statement_timeout` sin fugas a conexiones reutilizadas del pool tras éxito, error y cancelación;
  - cancelación real con `pg_stat_activity` (bloqueo determinista, desaparición de la sentencia con el bloqueo aún puesto, `r2dbc.pool.acquired == 0`, ciclos repetidos de cancelar + reutilizar sin cancelar la sentencia siguiente, y cancelación extremo a extremo vía HTTP `GET /api/knowledge/search` en `VECTOR` y `HYBRID`);
  - `WebClientEmbeddingAdapter` (contrato HTTP, cabeceras, errores, dimensión, cancelación en vuelo y `ServiceHttpBehaviourTests`);
  - paridad automatizada JDBC vs R2DBC en búsquedas vectoriales, filtradas e híbridas;
  - convivencia `mode=jdbc` (8 beans JDBC) vs `mode=r2dbc` (8 beans R2DBC, cero bean `DataSource`, arranque de producción sin `@ServiceConnection` pasando propiedades explícitas de `SharedPostgres`, sin tocar `localhost:5432`) y migración a `DatabaseClient` de las pruebas no-JDBC que antes inyectaban `JdbcTemplate`/`DataSource`.
  Todos los contratos HTTP de `src/test/resources/contracts/retrieval/` y `RetrievalContractBase` DEBEN pasar sin cambios; `./mvnw -B -ntp verify` DEBE pasar con JaCoCo `>= 80 %`, Checkstyle y PMD sin violaciones.
- **FR-015**: En `shoplab-helpdesk` (mismo PR de cierre tras la release de `shoplab-retrieval-service`):
  - actualizar `infra/docker-compose.yml` con la imagen de la nueva release de `retrieval-service` (y `R2DBC_URL` si no estuviera ya fusionada desde LAB-138) para que `make up-all` corra `retrieval-service` en `r2dbc` con Ollama y `bge-m3`;
  - ejecutar y documentar en `specs/LAB-139-retrieval-search-r2dbc/validation.md` la comparación de métricas de recuperación de LAB-28 (`recall@k`, `hit@k`, `MRR` con `shoplab-eval retrieval` en `vector` y `hybrid` sobre el golden dataset) entre `jdbc` y `r2dbc` sobre el mismo corpus indexado, demostrando cero degradación;
  - comprobar `make up-all` (compose en `r2dbc`) y `make up` (clúster de `dev` en `jdbc` por el pin ya presente en `shoplab-infra`, sin PR en `shoplab-infra`) funcionando sin pasadas extra.
- **FR-016 (Límites)**: Esta historia NO DEBE añadir migraciones Flyway ni cambiar esquemas, NO DEBE cambiar contratos HTTP ni `shoplab-contracts`, NO DEBE crear un servidor MCP, NO DEBE tocar `shoplab-infra` (ya fija `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL`), NO DEBE activar `r2dbc` en `dev` ni retirar los adaptadores JDBC (LAB-142), y NO DEBE añadir pruebas de carga o rendimiento global (LAB-141).

### Key Entities

No se crean ni modifican tablas, columnas, índices, triggers ni migraciones Flyway (`V1`–`V8` intactas). Se consultan en modo solo lectura las tablas existentes del esquema `retrieval` (`search_path = retrieval,public`):

- **`retrieval.chunk`**: fragmentos de conocimiento (`source_type = 'KNOWLEDGE'`) y catálogo (`source_type = 'PRODUCT'`), con `embedding public.vector(1024)`, `embedding_model`, `metadata jsonb`, `external_id`, e índices parciales HNSW (`chunk_knowledge_embedding_hnsw_idx`, `chunk_product_embedding_hnsw_idx`) y B-tree de metadatos (`V7`).
- **`retrieval.document`**: metadatos del documento padre (`source`, `title`, `source_type`) unido por `document_id` en búsquedas de conocimiento.
- **`retrieval.chunk_lexical`**: representación `tsvector` (`content_tsv`, índice GIN `chunk_lexical_tsv_gin_idx`, configuración `retrieval.shoplab_fts` y `retrieval.lexical_normalize`, `V8`) usada por la rama léxica de búsqueda híbrida.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de las operaciones de búsqueda (`KnowledgeVectorSearchPort`, `ProductVectorSearchPort`, `LexicalSearchPort`) y de cálculo de embeddings (`EmbeddingPort`) corren de forma reactiva sin `BlockingCalls` ni `Schedulers.boundedElastic()` cuando `shoplab.persistence.mode=r2dbc`, y no existe ningún bean `DataSource` en el contexto de Spring en ese modo.
- **SC-002**: `EXPLAIN` en las pruebas de integración confirma el uso de `chunk_knowledge_embedding_hnsw_idx` (conocimiento), `chunk_product_embedding_hnsw_idx` (catálogo) y `chunk_lexical_tsv_gin_idx` (rama léxica), y `SHOW hnsw.ef_search` / `SHOW hnsw.iterative_scan` / `SHOW statement_timeout` tras éxito, error o cancelación confirman `0` fugas hacia otras conexiones del pool.
- **SC-003**: En la prueba determinista de cancelación con `pg_stat_activity`, la consulta cancelada desaparece de PostgreSQL en `< 2 s` mientras el bloqueo sigue activo con `r2dbc.pool.acquired == 0`; en ciclos repetidos de cancelar y reutilizar conexiones con pool acotado (`>= 50` ciclos), `0` sentencias posteriores resultan canceladas.
- **SC-004**: En la medición de LAB-28 (`python -m shoplab_eval retrieval` en `vector` y `hybrid` sobre el golden dataset contra Ollama + `bge-m3`), `recall@k` (`k = 1, 3, 5`) y `MRR` en modo `r2dbc` son iguales o superiores a los de modo `jdbc` (`delta >= 0.0000`) sobre el mismo corpus indexado, documentado en `validation.md` en el mismo PR.
- **SC-005**: Todos los contratos HTTP de `shoplab-contracts` y `RetrievalContractBase` pasan sin cambios, la vuelta atrás a `shoplab.persistence.mode=jdbc` activa los 8 adaptadores JDBC sin cambios de esquema, `./mvnw -B -ntp verify` pasa con cobertura JaCoCo `>= 80 %`, cero violaciones Checkstyle/PMD, BlockHound sin permisos JDBC ni comodines, y ArchUnit con `SpringAiEmbeddingAdapter` fuera de las exclusiones y cero usos de `BlockingCalls` fuera de `..persistence.jdbc..`.
- **SC-006**: `make up-all` (compose local con Ollama y `bge-m3`, `retrieval-service` en `r2dbc`) y `make up` (clúster de `dev`, `retrieval-service` en `jdbc` por el pin de `shoplab-infra`) levantan sanos sin pasadas extra.

## Assumptions

- **Dependencias previas satisfechas**: LAB-138 (`shoplab-retrieval-service` `767a79c`, y `shoplab-infra` `65b52ed` con `SHOPLAB_PERSISTENCE_MODE=jdbc` y `R2DBC_URL`), LAB-35 (búsqueda híbrida RRF), LAB-36 (filtros de metadatos e índices `V7`), LAB-133/ADR-0041, LAB-134 y LAB-135 están fusionadas en `main`.
- **A comprobar** (cada hipótesis se verifica con prueba automatizada o medición real durante la implementación; detalle en [research.md](research.md)):
  - cómo se comparan `recall@k` y `MRR` de LAB-28 entre `jdbc` y `r2dbc` sobre el mismo volumen indexado de Ollama + `bge-m3` (`shoplab-eval retrieval` con `SHOPLAB_RETRIEVAL_PERSISTENCE_MODE=jdbc` vs `r2dbc`);
  - cómo se verifica de forma determinista la cancelación con `pg_stat_activity` (bloqueo `LOCK TABLE` / `pg_sleep` o bloqueo de fila + cancelación con `Wrapped.unwrap()` → `cancelRequest()` → cierre físico → invalidación del pool);
  - que `JdkProxyFactory` de `r2dbc-proxy` 1.1.7 implementa `Wrapped` y el bucle alcanza `PostgresqlConnection` bajo `ConnectionPool` de `r2dbc-pool` 1.0.2;
  - que `set_config` / `SET LOCAL` dentro de una transacción con `Connection` directa (`Mono.usingWhen`) funciona junto a `cancelRequest()` y revierte al cerrar/descartar la conexión;
  - que retirar `spring-ai-starter-model-openai` permite retirar también el permiso `JvmBuiltInsPackageFragmentProvider#findPackage` de BlockHound sin que ninguna prueba lo necesite.
- **Sin cambios en `shoplab-infra` ni `shoplab-contracts`**: `shoplab-infra` ya mantiene `dev` en `jdbc` hasta LAB-142; `shoplab-contracts` y `frontend/` no cambian.
- **Retirada de JDBC y `BlockingCalls`**: activar `r2dbc` en `dev` (en orden `eval → catalog → chat → retrieval`) y borrar `..persistence.jdbc..`, `BlockingCalls` y `DatabaseConfig` transitoria corresponden a LAB-142; la medición de rendimiento extremo a extremo, a LAB-141.
