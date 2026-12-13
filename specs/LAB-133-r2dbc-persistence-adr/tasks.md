# Tasks: ADR de persistencia reactiva con R2DBC y prueba de concepto con pgvector

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[quickstart.md](quickstart.md)

**Tests**: la prueba de concepto **son** pruebas (FR-014 a FR-016). No hay código de producción.

**Rutas**: relativas a la raíz de `shoplab-helpdesk`. Para no repetirlas:

- `<retrieval>` = `../shoplab-retrieval-service`
- `<poc>` = `<retrieval>/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence`
- `<spec>` = `specs/LAB-133-r2dbc-persistence-adr`

## Phase 1: Setup

- [X] T001 En `<retrieval>`, confirmar que no hay cambios sin guardar, `git fetch` y crear `chore/LAB-133-r2dbc-poc`
  desde `origin/main` (el clon está en la rama vieja de LAB-35). Ejecutar `mvn test` y anotar el resultado de partida en
  `<spec>/validation.md`
- [X] T002 Añadir en `<retrieval>/pom.xml`, en alcance `test` y sin versión (las gestiona el BOM),
  `org.springframework:spring-r2dbc`, `org.postgresql:r2dbc-postgresql` e `io.r2dbc:r2dbc-pool`, sin el starter.
  Repetir `mvn test`: el resultado debe ser el de T001

## Phase 2: Foundational

- [X] T003 Crear `<poc>/PocConnections.java`: a partir de host, puerto, base, usuario, contraseña y un mapa de opciones
  de sesión, construye el `ConnectionPool`, el `DatabaseClient` y el `TransactionalOperator` de R2DBC (con
  `R2dbcTransactionManager`), y el `JdbcTemplate` y `TransactionTemplate` de JDBC. No fija la opción `schema`
  (research D-4)

**Checkpoint**: las dos vías se pueden conectar. US1 y US2 pueden empezar.

## Phase 3: User Story 1 - Mismos resultados de búsqueda (P1) 🎯 MVP

**Goal**: las búsquedas vectorial e híbrida dan lo mismo con JDBC y con R2DBC.

**Independent Test**: `mvn test -Dtest=R2dbcSearchParityTests -Dshoplab.poc.db=localhost:5432/retrieval` deja 40
comparaciones sin ningún `DISTINTO`.

- [X] T004 [US1] Levantar el entorno según `<spec>/quickstart.md` §1 (`make up-all`) y, si
  `GET localhost:8082/api/documents` está vacío, subir los documentos de `data/kb`. Comprobar 24 documentos `INDEXED`
- [X] T005 [P] [US1] Crear `<retrieval>/src/test/resources/poc/queries.json` con las 20 consultas `G001`-`G004`,
  `G015`-`G018`, `G029`-`G032`, `G043`-`G046`, `G057`-`G060`. `question`: "Copiado sin cambios de `golden.jsonl`"
  (`../shoplab-eval/golden.jsonl`, commit `d49a162`). `embeddingModel`: "`bge-m3`, igual al de los fragmentos
  guardados". `vector`: "1024 valores; se calcula una sola vez", con `POST localhost:4000/v1/embeddings`, modelo
  `embeddings` y la clave virtual local de retrieval
- [X] T006 [P] [US1] Crear `<poc>/R2dbcSearchAdapters.java`, que implementa `EmbeddingStorePort.search(query, model,
  limit)` y `LexicalSearchPort.searchKnowledge(...)` con `DatabaseClient`; el resto de métodos lanza
  `UnsupportedOperationException`:
  - Vectorial: la constante `JdbcEmbeddingStoreAdapter.SEARCH` leída por reflexión, con `?` cambiado por `$1`..`$4`;
    antes, `SET LOCAL hnsw.iterative_scan = relaxed_order` en la misma transacción
  - Léxica: SQL y parámetros de `JdbcLexicalSearchAdapter.knowledgeQuery(...)`, sin copiarlos; antes,
    `SET LOCAL statement_timeout` con el tiempo de rama
  - Vector enlazado según `-Dshoplab.poc.vector-binding`: `codec` (`float[]`, por defecto) o `text` (`VectorLiteral`)
  - Cada fila se convierte en el mismo `SearchResult` que produce `JdbcEmbeddingStoreAdapter`
- [X] T007 [US1] Crear `<poc>/R2dbcSearchParityTests.java`, habilitada solo con `-Dshoplab.poc.db`, con usuario
  `retrieval`, contraseña en `SHOPLAB_POC_DB_PASSWORD` y `default_transaction_read_only=on`. Las dos vías pasan por
  `SearchChunksUseCase` (constructor de siete argumentos) con un `EmbeddingPort` que devuelve el vector guardado,
  `RetrievalHybridProperties.defaults()`, límite 5, y los modos `VECTOR` y `HYBRID`
- [X] T008 [US1] Implementar en `<poc>/R2dbcSearchParityTests.java` las reglas de `<spec>/data-model.md`: "Mismos
  `chunkId`, en el mismo orden, con `score` y `fusedScore` que difieren como máximo en 0,000001"; en `HYBRID`, "mismos
  rangos por rama y mismos totales de candidatos"; `IGUAL_CON_EMPATE` si "solo cambia el orden entre fragmentos con la
  misma puntuación"; un empate en el límite es `DISTINTO` "hasta que se explique"; "Un resultado degradado o vacío en
  las dos vías es `DISTINTO`". La prueba falla si hay algún `DISTINTO`
- [X] T009 [US1] En `<poc>/R2dbcSearchParityTests.java`, escribir `<retrieval>/target/r2dbc-parity.md` con la tabla por
  consulta y modo y el `EXPLAIN` de la consulta vectorial; con `-Dshoplab.poc.force-index=true`, añadir
  `enable_seqscan=off` como opción de conexión en **las dos** vías
- [X] T010 [US1] Ejecutar las cuatro combinaciones (`codec` y `text`, con y sin índice forzado), comprobar en el
  `EXPLAIN` si se usa `chunk_knowledge_embedding_hnsw_idx` y explicar cada `DISTINTO` antes de seguir. Guardar las
  tablas en `<spec>/validation.md`

**Checkpoint**: hay evidencia de paridad, o diferencias explicadas.

## Phase 4: User Story 2 - Tipo vectorial y parámetros del índice (P1)

**Goal**: saber cómo viaja `vector` y que los ajustes de una consulta no se quedan en la conexión.

**Independent Test**: `mvn test -Dtest=R2dbcPgvectorChecksTests` pasa solo con Docker, sin el compose.

- [X] T011 [US2] Crear `<poc>/R2dbcPgvectorChecksTests.java` sobre `SharedPostgres.instance()`: escribir y leer un
  vector de 1024 valores (incluye negativos y muy pequeños) con el códec y con texto, y compararlos exactos; enlazar un
  nulo con el tipo `Vector`; comprobar que 1023 valores se rechazan
- [X] T012 [US2] En `<poc>/R2dbcPgvectorChecksTests.java`, con una base nueva, abrir la conexión antes de
  `CREATE EXTENSION vector` y comprobar qué pasa con el códec al crearla después (research D-3)
- [X] T013 [US2] En `<poc>/R2dbcPgvectorChecksTests.java`, con un pool de una sola conexión: `SET LOCAL
  hnsw.ef_search` y `hnsw.iterative_scan` están activos dentro de la transacción y vuelven al valor por defecto después
  de éxito, de error y de cancelación
- [X] T014 [US2] En `<poc>/R2dbcPgvectorChecksTests.java`, lanzar `pg_sleep` y mirar `pg_stat_activity` desde otra
  conexión en tres casos: cancelar solo la suscripción; cancelar llamando además a
  `PostgresqlConnection.cancelRequest()`; y `SET LOCAL statement_timeout`. Cada prueba afirma lo observado

**Checkpoint**: research D-3, D-5 y D-6 dejan de ser provisionales.

## Phase 5: User Story 3 - ADR con las reglas de migración (P1)

**Goal**: ADR-0041 escrito con lo demostrado. Depende de US1 y US2.

**Independent Test**: cada regla de FR-001 a FR-009 está en el ADR y ADR-0011 figura como parcialmente sustituido.

- [X] T015 [US3] En `<poc>/R2dbcPgvectorChecksTests.java`, con `ApplicationContextRunner` y
  `DataSourceAutoConfiguration`: hay `DataSource` sin `ConnectionFactory` y no lo hay con él (research D-2)
- [X] T016 [US3] En `<retrieval>`, ejecutar `mvn test` y `mvn checkstyle:check`, comprobar que
  `git diff origin/main --stat -- src/main` sale vacío y hacer el commit en `chore/LAB-133-r2dbc-poc`
  (`chore(poc): [LAB-133] ...`), a nombre del usuario y sin co-autores
- [X] T017 [US3] Completar `<spec>/validation.md` con el commit de T016, las consultas, las cuatro tablas, el resultado
  de cada comprobación y los pasos para repetirlo; en `<spec>/research.md`, sustituir cada "provisional" por la decisión
  confirmada o descartada
- [X] T018 [US3] Crear `docs/adr/0041-persistencia-reactiva-con-r2dbc.md` (confirmar que 0041 sigue libre) con
  `- Sustituye a: ADR-0011 (solo la persistencia)` y la sección Contexto: la capa web reactiva se mantiene, respuesta a
  cada motivo con el que ADR-0011 descartó R2DBC y mejora de rendimiento "aún no medida" (LAB-141)
- [X] T019 [US3] En `docs/adr/0041-persistencia-reactiva-con-r2dbc.md`, escribir Decisión y Consecuencias: FR-003 a
  FR-009, `DataSource` y `search_path` (research D-2 y D-4), alternativas descartadas y enlace a
  `../../specs/LAB-133-r2dbc-persistence-adr/validation.md`
- [X] T020 [US3] Añadir la fila de 0041 en `docs/adr/README.md`. Solo si no queda ningún `DISTINTO` sin explicar: estado
  `aceptado`, 0011 como "aceptado (parcialmente sustituido por 0041)" en el índice y, en
  `docs/adr/0011-web-reactiva-persistencia-jdbc.md`, cambiar **solo** la línea de estado. Si queda alguno, 0041 va como
  `propuesto` y 0011 no se toca

**Checkpoint**: entregable principal completo.

## Phase 6: User Story 4 - Orden y vuelta atrás (P2)

**Goal**: migrar por orden y poder volver a JDBC. Depende de US3 (mismo archivo).

**Independent Test**: el ADR coincide con lo que piden LAB-136 a LAB-142.

- [X] T021 [US4] En `docs/adr/0041-persistencia-reactiva-con-r2dbc.md`, orden `eval-service`, `catalog-service`,
  `chat-service`, `retrieval-service`, cada uno en su release; vuelta atrás con
  `shoplab.persistence.mode=jdbc|r2dbc` sin migraciones de esquema, y retirada de JDBC tras una release sin errores
  nuevos en `dev`
- [X] T022 [US4] En `docs/adr/0041-persistencia-reactiva-con-r2dbc.md`, fijar que la fila del outbox de LAB-112 se
  escribe en la misma transacción reactiva que el cambio de negocio y la publica Debezium, sin publicador propio
- [X] T023 [US4] Contrastar el ADR con LAB-134 a LAB-142 en Jira y anotar en `<spec>/validation.md` cada contradicción
  o decisión pendiente (en especial el `search_path` de LAB-134 y la cancelación de LAB-139). No editar Jira sin permiso

## Phase 7: Polish

- [X] T024 Repetir `<spec>/quickstart.md` tal cual está escrito y corregir lo que no coincida con lo implementado
  (SC-004)
- [X] T025 Añadir a `<spec>/validation.md` una tabla que señale dónde se cumple cada criterio de aceptación de LAB-133
  (SC-002) y confirmar que no cambió ningún contrato, esquema ni código de producción (SC-005)
- [ ] T026 Pedir permiso al usuario para publicar la rama `chore/LAB-133-r2dbc-poc` (sin PR) y, en `shoplab-helpdesk`,
  hacer commit de `<spec>/` y `docs/adr/` y abrir el PR `docs(adr): [LAB-133] ...`

No se genera `requests.http`: no se añade ni cambia ningún endpoint.

## Dependencies & Execution Order

```text
Setup (T001-T002) -> Foundational (T003) -> US1 (T004-T010) --+-> US3 (T015-T020) -> US4 (T021-T023) -> Polish
                                         -> US2 (T011-T014) --+
```

- US1 y US2 no dependen entre sí: US1 prueba las dos formas de enlazar el vector sin esperar a US2.
- T005 necesita el gateway que levanta T004; T016 necesita T010, T014 y T015.

## Parallel Opportunities

- T005 y T006: archivos distintos.
- US1 y US2 completas, si las hace más de una persona o agente.
- El resto es secuencial porque comparte archivo (pruebas de US2, ADR).

## Implementation Strategy

**MVP**: Setup, Foundational y US1. Responde a la pregunta de mayor riesgo (¿cambian los resultados?) antes de escribir
nada del ADR. Después US2, US3 y US4.
