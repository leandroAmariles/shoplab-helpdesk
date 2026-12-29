# Tasks: `chat-service` con R2DBC (LAB-137)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/persistence-contract.md](contracts/persistence-contract.md), [quickstart.md](quickstart.md) y el
[patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md).

Las pruebas van con o antes de la implementación (constitución IV). La referencia a copiar es `origin/main` de
`shoplab-eval-service`.

## Orden de merge

1. `shoplab-infra` (Fase 1).
2. `shoplab-chat-service` (Fases 2 a 7), release `0.7.0`; su merge espera a la release R2DBC de `catalog-service`.
3. `shoplab-helpdesk` (Fase 8).

## Fase 1: `shoplab-infra` (PR propio, primero) — US6

- [ ] T001 [US6] Añadir `SHOPLAB_PERSISTENCE_MODE=jdbc` a los literales en `shoplab-infra/apps/chat-service/base/kustomization.yaml`; comprobar con `kubectl kustomize` sobre `shoplab-infra/apps/chat-service/overlays/dev/kustomization.yaml` que es el único cambio. PR `chore(chat): [LAB-137] keep chat-service on jdbc until r2dbc is activated`.

## Fase 2: `shoplab-chat-service`, base (bloquea el resto)

- [ ] T002 En `shoplab-chat-service/pom.xml`, añadir las dependencias y la fijación `scram` 3.3 del punto 3 del patrón (más `spring-boot-testcontainers`, `testcontainers-r2dbc` y lo que use la base de pruebas de `shoplab-eval-service/pom.xml`); en el mismo paso, T003.
- [ ] T003 Crear `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/jdbc/JdbcPersistenceConfig.java` (`DataSource` solo en `jdbc`) y cambiar `shoplab-chat-service/src/main/java/com/shoplab/chat/shared/config/DatabaseConfig.java` para migrar con un `DriverManagerDataSource` que no es bean.
- [ ] T004 Añadir `spring.r2dbc.*` (`search_path` `chat,public`, pool del patrón), readiness `readinessState,r2dbc` y OTLP apagado en `shoplab-chat-service/src/main/resources/application.yml`, sin declarar el endpoint de trazas.
- [ ] T005 Crear `shoplab-chat-service/src/main/java/com/shoplab/chat/config/PersistenceProperties.java` (`jdbc|r2dbc`, por defecto `r2dbc`, falla nombrando la propiedad, escribe el modo al arrancar) y registrarla en `shoplab-chat-service/src/main/java/com/shoplab/chat/config/ChatConfig.java`.
- [ ] T006 Mover `JdbcConversationMemoryAdapter` y `JdbcFeedbackAdapter` (y sus pruebas) a `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/jdbc/`, condicionados a `jdbc`, sin cambiar su comportamiento.
- [ ] T007 Crear en `shoplab-chat-service/src/test/java/com/shoplab/chat/support/` `ReactivePersistenceIntegrationTestBase`, `TestDatabase`, `TestDatabaseConfiguration` y `SqlFixtures` (research D-9), conservando `shoplab.retrieval.client.base-url=http://localhost:1`; sustituir `@PostgresTest` en todas las clases de `shoplab-chat-service/src/test/java/com/shoplab/chat/` y borrar `support/support/`; hasta T017 la base fija `shoplab.persistence.mode=jdbc`.
- [ ] T008 Cambiar `JdbcTemplate` por `SqlFixtures` en `ChatCitationsIntegrationTests`, `ChatFeedbackIntegrationTests`, `ChatMemoryDisabledIntegrationTests`, `ChatMemoryIntegrationTests`, `RagAnsweringIntegrationTests`, `RagConfigurationIntegrationTests` y `TurnTraceIntegrationTests` de `shoplab-chat-service/src/test/java/com/shoplab/chat/`; las pruebas del adaptador JDBC se quedan con `JdbcTemplate` en modo `jdbc`.

**Checkpoint**: `./mvnw verify` en verde; el servicio aún funciona solo en `jdbc` (la base de pruebas fija ese modo hasta T017).

## Fase 3: `shoplab-chat-service`, US1 memoria reactiva (P1, MVP)

**Prueba independiente**: pregunta y seguimiento en `r2dbc`, fila guardada y `done` con `turnId`.

- [ ] T009 [US1] Crear la batería abstracta de `ConversationMemoryPort` y sus subclases por modo en `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/persistence/`: orden, límite, `limit <= 0`, `delivered_documents` vacío, `trace_id` nulo, mismo instante, errores `READ`/`WRITE` con la base caída y prueba cruzada entre adaptadores (research D-6, A comprobar).
- [ ] T010 [US1] Crear `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/r2dbc/R2dbcConversationMemoryAdapter.java`: `recent` con una consulta, `saveTurn` con un solo `INSERT … RETURNING turn_id`, `bindNull` para nulos, errores a `ConversationMemoryException`.

## Fase 4: `shoplab-chat-service`, US2 cancelación (P1)

**Prueba independiente**: con la tabla bloqueada, cortar la petición y ver desaparecer la consulta en `pg_stat_activity`.

- [ ] T011 [US2] Escribir en `shoplab-chat-service/src/test/java/com/shoplab/chat/persistence/MemoryReadCancellationTests.java` la prueba determinista y los 200 ciclos con pool de tamaño 1 de research D-3 (A comprobar).
- [ ] T012 [US2] Implementar en `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/r2dbc/R2dbcConversationMemoryAdapter.java` la cancelación de research D-3: `usingWhen`, desenvolver hasta `PostgresqlConnection`, `cancelRequest()`, cerrar la conexión física aunque falle y devolver al pool.
- [ ] T013 [US2] Escribir `shoplab-chat-service/src/test/java/com/shoplab/chat/ChatCancellationIntegrationTests.java`: corte HTTP antes del primer evento (llega a `recent`), corte a media respuesta (no se guarda turno), respuesta registrada una vez como `cancelled` y sin fallo de memoria (A comprobar).

## Fase 5: `shoplab-chat-service`, US3 feedback (P1)

**Prueba independiente**: dobles envíos y promociones simultáneas en los dos modos.

- [ ] T014 [US3] Crear la batería de `FeedbackStorePort` en `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/persistence/`: los casos de `JdbcFeedbackAdapterTests`, rollback y cancelación con `r2dbc.pool.acquired == 0`, concurrencia determinista (research D-5) de los escenarios 1 a 3 de US3, `caseId` duplicado (A comprobar) y prueba cruzada.
- [ ] T015 [US3] Sacar el cálculo de totales y del siguiente `G<NNN>` del adaptador JDBC a `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/FeedbackListingSupport.java` y usarlo en `persistence/jdbc/JdbcFeedbackAdapter.java`.
- [ ] T016 [US3] Crear `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/r2dbc/R2dbcFeedbackAdapter.java`: mismo SQL y bloqueos, `TransactionalOperator` en `upsert` y `promote`, `list` sin transacción, traducción fuera de la transacción según el [contrato](contracts/persistence-contract.md).

## Fase 6: `shoplab-chat-service`, US4 modos y US5 guardas (P1)

- [ ] T017 [P] [US4] Crear en `shoplab-chat-service/src/test/java/com/shoplab/chat/persistence/` las pruebas de modo, arranque con valor inválido, ausencia de `DataSource` en `r2dbc`, Flyway antes del pool, readiness con base apagada en los dos modos y métricas `r2dbc.pool.*` (copiar de `shoplab-eval-service`); quitar la fijación de `jdbc` puesta en T007.
- [ ] T018 [P] [US5] Copiar las reglas y fixtures de persistencia a `shoplab-chat-service/src/test/java/com/shoplab/chat/architecture/persistence/`, con las exclusiones del punto 8 del patrón y la prohibición de `Schedulers` en `..persistence.r2dbc..`.
- [ ] T019 [US5] Añadir `NativePRNG$RandomIO#implNextBytes` en `shoplab-chat-service/src/test/java/com/shoplab/chat/blockhound/HelpdeskBlockHoundIntegration.java`, crear `blockhound/PersistenceNonBlockingTests.java` y ejecutar las pruebas con conversación en `r2dbc` (research D-7); ante un bloqueo nuevo no de una sola vez por JVM, parar y preguntar.
- [ ] T020 [US5] Comprobar research D-8 en `shoplab-chat-service/src/test/java/com/shoplab/chat/persistence/QueryTracingTests.java`: span `r2dbc.query` sin parámetros, trazas de Langfuse iguales con el endpoint OTLP sin declarar y declarado, y sin cabeceras `traceparent` nuevas en las llamadas salientes; solo si falla lo segundo, cualificar el `SpanExporter` en `src/main/java/com/shoplab/chat/config/TracingConfig.java` y `support/RecordedSpansConfig.java`.
- [ ] T021 [US1] Añadir en `shoplab-chat-service/src/test/java/com/shoplab/chat/ChatStreamModeEquivalenceTests.java` la comparación byte a byte entre `jdbc` y `r2dbc` con `conversationId`, sustituyendo solo `turnId`; `ChatStreamContractTests` y `golden-stream.txt` sin cambios.

## Fase 7: `shoplab-chat-service`, cierre

- [ ] T022 [P] Documentar modos, variables, cancelación y vuelta atrás en `shoplab-chat-service/README.md`.
- [ ] T023 Ejecutar `./mvnw -B -ntp verify` y los `diff` vacíos de [quickstart.md](quickstart.md); Trivy sin HIGH/CRITICAL. PR `feat(persistence): [LAB-137] keep conversation memory and feedback with R2DBC` en `shoplab-chat-service`; no fusionar antes de la release R2DBC de `catalog-service` ni sin T001 fusionada.

## Fase 8: `shoplab-helpdesk` (tras la release del chat) — US6

- [ ] T024 [US6] En `shoplab-helpdesk/infra/docker-compose.yml`, subir la imagen de `chat-service` a la release y añadir `R2DBC_URL: r2dbc:postgresql://postgres:5432/chat`.
- [ ] T025 [US6] Ejecutar `make up` desde `shoplab-helpdesk/Makefile` y los pasos locales de [quickstart.md](quickstart.md); anotar el resultado en `shoplab-helpdesk/specs/LAB-137-chat-service-r2dbc/validation.md`.
- [ ] T026 [US6] Generar `shoplab-helpdesk/specs/LAB-137-chat-service-r2dbc/requests.http` solo si algún endpoint cambió; no está previsto, así que basta decirlo en `validation.md`. PR `chore(compose): [LAB-137] run chat-service with r2dbc locally`.

## Dependencias

- T001 antes de publicar la release; no bloquea el desarrollo.
- T002 y T003 juntas; Fase 2 antes que las demás del servicio.
- T009 → T010 → T011 → T012 → T013. T014 → T015 → T016 (independiente de la Fase 4).
- T017 a T021 tras las Fases 3 a 5. Fase 8 tras la release.

## En paralelo

- T001 con la Fase 2.
- Fase 5 con las Fases 3 y 4 (adaptadores distintos).
- T017, T018 y T022.

## Estrategia

MVP: Fases 1 a 3 (memoria en `r2dbc`). Después cancelación, feedback y guardas; nada se publica hasta completar la
Fase 7, porque `r2dbc` es el modo por defecto.
