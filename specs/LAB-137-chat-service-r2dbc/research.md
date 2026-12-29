# Research: LAB-137

Leído el 2026-12-29 en `origin/main` de `shoplab-chat-service` (`069fade`, v0.6.0, Spring Boot 4.1.2),
`shoplab-eval-service` (`ca5657f`, LAB-136), `shoplab-infra` (`65b52ed`) y `shoplab-helpdesk` (`ddc0d22`), solo lectura.
Lo marcado **A comprobar** es una hipótesis: la implementación la fija con una prueba antes de apoyarse en ella.

El [patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md) se reutiliza tal cual (modo,
`DataSource`, configuración, dependencias, `bindNull`, transacciones, base de pruebas, ArchUnit, orden de entornos). Aquí
solo está lo propio del chat.

## D-1. Estado de partida

- **Hallazgo**: `JdbcConversationMemoryAdapter` (`recent`, `saveTurn`) y `JdbcFeedbackAdapter` (`upsert`, `list`,
  `promote`) en `infrastructure/out/persistence`, con `BlockingCalls`. El feedback usa `TransactionTemplate`.
- **Hallazgo**: `DatabaseConfig` crea `ModuleSchemaMigrator` con el `DataSource` autoconfigurado. Ya existe
  `ReactorContextConfig`. No hay grupo de readiness.
- **Hallazgo**: **no hay outbox** (sin tabla, migración ni referencia a `outbox`): fuera de la historia.
- **Hallazgo**: el esquema `chat` (V1 a V3) no tiene `jsonb` ni `numeric`.
- **Hallazgo**: `archunit-junit5` está en el `pom.xml`, pero **no hay ninguna prueba de arquitectura** en `src/test`. Las
  reglas de LAB-111 no llegaron con la extracción; aquí solo entra la de persistencia de LAB-135.
- **Hallazgo**: unas 30 clases de prueba usan `@PostgresTest` (`SharedPostgres.Initializer`) y nueve usan `JdbcTemplate`.

## D-2. Adaptadores y paquetes

- **Decisión**: JDBC a `..persistence.jdbc..` (con `JdbcPersistenceConfig`), R2DBC en `..persistence.r2dbc..`, ambos con
  `@ConditionalOnProperty` y `@DependsOn("moduleSchemaMigrator")`. El cálculo de totales y del siguiente `G<NNN>` sale a
  un componente común fuera de `jdbc` (hoy son métodos privados del adaptador): no se duplica.
- **Decisión**: mismo SQL, con parámetros `$n`. `recent` es una consulta (`ORDER BY id DESC LIMIT`) invertida al
  recogerla; con `limit <= 0` no se consulta. `saveTurn` es un solo `INSERT … RETURNING turn_id`, sin transacción
  explícita.

## D-3. Cancelación de la lectura de memoria

- **Hallazgo**: ADR-0041: cancelar la suscripción no detiene la sentencia; hay que llamar a
  `PostgresqlConnection.cancelRequest()`, y el riesgo de que alcance a la sentencia siguiente de una conexión reutilizada
  **no se ha probado**. El método existe en `r2dbc-postgresql` 1.1.3 (`javap`).
- **Hallazgo** (bytecode de Spring Boot 4.1.2): los decoradores se aplican a la factoría del driver **antes** de crear el
  pool. El orden de envoltorios es `PooledConnection` → proxy de `r2dbc-proxy` → `PostgresqlConnection`.
- **Hallazgo** (bytecode de `r2dbc-pool` 1.0.1): `PooledConnection.close()` valida la conexión en local antes de
  devolverla; si la validación o la limpieza fallan, **invalida** la referencia (la destruye) y completa sin error. Una
  conexión física ya cerrada no vuelve a las ociosas. Al adquirir solo hay un reintento (`acquire-retry` 1), así que no
  se puede confiar en que la validación al adquirir limpie varias conexiones muertas.
- **Decisión**: solo `recent` cancela en el servidor. No es transaccional: usa `connectionFactory.create()` con
  `Mono.usingWhen` (sin `ConnectionFactoryUtils`), y los errores `R2dbcException` se traducen a
  `ConversationMemoryException`. Secuencia:
  1. El `SELECT` se ejecuta sobre la conexión **envuelta**, tal como la da el pool, para que pase por `r2dbc-proxy`.
  2. Si termina o falla: `close()` del envoltorio, como siempre.
  3. Si se cancela con la consulta sin terminar: se desenvuelve en bucle (`Wrapped.unwrap()`) hasta
     `PostgresqlConnection`; `cancelRequest()`; `close()` de la conexión **física**; `close()` del envoltorio, que el pool
     invalida. Cada paso encadenado con `onErrorComplete()` para que un fallo no impida el siguiente.
- **Motivo**: `cancelRequest()` solo envía una petición que PostgreSQL aplica de forma asíncrona. Ninguna prueba puede
  demostrar que una petición tardía no alcanzará a la sentencia siguiente; descartar la conexión quita la carrera. El coste
  es abrir una conexión cuando un cliente corta justo durante una lectura.
- **Alternativas descartadas**: devolver la conexión al pool tras `cancelRequest()` (deja la carrera);
  `statement_timeout` (no responde a la cancelación y queda fuera del alcance); solo cancelar la suscripción (incumple el
  criterio).
- **A comprobar**: que el proxy implementa `Wrapped` y el bucle llega al driver; que cerrar la conexión física con una
  sentencia en curso completa; que destruir después el envoltorio no falla por cerrarla dos veces; que tras varias
  cancelaciones seguidas, con pool de tamaño 1, la adquisición siguiente funciona y `r2dbc.pool.acquired == 0`.
- **A comprobar** (prueba determinista): otra transacción toma `LOCK TABLE chat.conversation_turn`; se lanza `recent`, se
  espera a verla en `pg_stat_activity` esperando el bloqueo, se cancela y se comprueba que desaparece **con el bloqueo aún
  puesto**. Pocos ciclos bajo el bloqueo; los 200 de cancelar y reutilizar van con una consulta rápida y sin bloqueo, y se
  vigila que el tiempo en CI quede acotado.
- **A comprobar** (extremo a extremo): que cortar la conexión HTTP antes del primer evento SSE llega como cancelación
  hasta `recent` a través de `traceTurn`, `concatWith` y `contextWrite`. Se prueba con el mismo bloqueo y un cliente real.

## D-4. Turno incompleto y cancelación durante el guardado

- **Hallazgo**: `StreamChatUseCase.finish` solo guarda cuando el flujo de la respuesta completa; una cancelación o un
  error no llegan ahí. No cambia.
- **Decisión**: el guardado no llama a `cancelRequest()`: el turno ya está completo. Una cancelación en ese instante deja
  el turno entero o nada, como hoy.

## D-5. Transacciones y doble envío

- **Decisión**: `TransactionalOperator` sobre toda la operación; los errores de dominio se lanzan dentro (provocan
  rollback) y los de acceso a datos se traducen fuera. `upsert` conserva `SELECT … FOR UPDATE OF t` más
  `ON CONFLICT (turn_ref) DO UPDATE … WHERE promoted_case_id IS NULL`; `promote`, `FOR UPDATE OF f` más `UNIQUE` de
  `promoted_case_id`. Sin filas devueltas por el `ON CONFLICT` sigue significando «ya promovido».
- **A comprobar**: que el `23505` de `promoted_case_id` llega como `DuplicateKeyException` con el traductor R2DBC de
  Spring; si no, se decide por `SQLState` y restricción, como en el patrón (punto 6).
- **A comprobar** (concurrencia determinista): una transacción auxiliar bloquea la fila, se lanzan las dos operaciones,
  se espera a que ambas estén en espera y se libera. Para el mismo `caseId` sobre dos turnos distintos se bloquean las
  **dos** filas; con una sola, la otra terminaría sin competir.
- La restricción de `promoted_case_id` es `feedback_promoted_case_id_key`; es el respaldo si el tipo de excepción no
  basta. `UUID.fromString(turnId)` va dentro de `Mono.defer`, para no lanzar antes de la suscripción.

## D-6. Tipos

| Columna o valor | Escribir | Leer |
| --- | --- | --- |
| `uuid` (`conversation_id`, `turn_id`) | `UUID` | `UUID` → texto |
| `bigint` (`id`, `turn_ref`) | `Long` | `Long` |
| `text[]` (`delivered_documents`) | `String[]`, también vacío | `String[]`; nulo → lista vacía |
| `timestamptz` | las pone la base (`now()`) | `OffsetDateTime` → `Instant` |
| `count(*)` | — | `Long` → `int` |
| `MAX(CAST(… AS integer))` | — | `Integer` |
| `trace_id`, `comment` nulos | `bindNull` | `String` nulo |

**A comprobar** en los dos sentidos (un adaptador escribe, el otro lee), incluido el `String[]` vacío.

## D-7. SSE byte a byte y cambio de hilo

- **Hallazgo**: controlador, caso de uso y `ChatEventMapper` no cambian. `ChatStreamContractTests` fija los bytes sin
  `conversationId`.
- **Decisión**: se añade la comparación entre modos con `conversationId`, sustituyendo solo el valor de `turnId`.
- **A comprobar**: hoy, tras leer la memoria, el resto de la respuesta sigue en `boundedElastic`, donde bloquear está
  permitido; con R2DBC seguirá en un hilo del driver. Cualquier bloqueo oculto en clasificación, búsqueda, prompts, modelo
  o trazas aparecerá ahora. Se cubre ejecutando las pruebas de integración **con conversación** bajo BlockHound. Si sale
  uno que no sea de una sola vez por JVM, no se añade un permiso en silencio: se para y se decide.

## D-8. Observabilidad de consultas sin el starter de OpenTelemetry

- **Hallazgo**: el chat tiene su propia canalización OpenTelemetry hacia Langfuse (`TracingConfig`). Añadir
  `spring-boot-starter-opentelemetry` choca con ella: `TracingConfig` toma **cualquier** bean `SpanExporter` (con el
  endpoint OTLP de Boot declarado sustituiría al de Langfuse); Boot recogería el exportador en memoria de
  `RecordedSpansConfig`, sea cual sea su calificador, y metería spans ajenos en las pruebas de trazas; y la
  autoinstrumentación de `WebClient` añadiría `traceparent` donde `RetrievalClientConfig.propagateRequest()` ya la pone.
- **Hallazgo** (bytecode): `R2dbcObservationAutoConfiguration` solo exige `r2dbc-proxy` y un `ObservationRegistry`, que
  actuator ya aporta. No necesita trazador.
- **Decisión** (el coordinador delegó la elección en la spec): se añade `r2dbc-proxy` y **no** el starter. Las consultas
  se miden como métrica; la traza manual, `TracingConfig`, `RecordedSpansConfig` y las cabeceras salientes no se tocan.
- **Coste**: el chat no tiene spans de consulta ni `traceId` de Boot en los logs (sí `requestId`). Es una desviación
  declarada del punto 3 del patrón; ningún criterio de LAB-137 los pide.
- **Alternativas descartadas**: añadir el starter y aislar el exportador con un tipo propio, ajustar `traceparent` y
  desactivar el muestreo (toca tres configuraciones ajenas a la persistencia); migrar Langfuse al starter (reescribe el
  trazado de LAB-64, fuera de la historia).
- **A comprobar**: que aparece la métrica de `r2dbc.query` en `/actuator/prometheus` sin valores de parámetros; que
  `dependency:tree` no trae el starter ni `spring-boot-opentelemetry` de forma transitiva; que las pruebas de trazas pasan
  sin cambios.

## D-9. Pruebas

- **Decisión**: `ReactivePersistenceIntegrationTestBase`, `TestDatabase`, `TestDatabaseConfiguration` y `SqlFixtures`
  copiados de `eval-service` sustituyen a `@PostgresTest` y `SharedPostgres`; la base conserva
  `shoplab.retrieval.client.base-url=http://localhost:1`. BlockHound mantiene sus dos permisos y añade el de
  `NativePRNG$RandomIO#implNextBytes`. `TestDatabase` conserva `max_connections=600` (muchos contextos);
  si hiciera falta, el pool de pruebas se reduce. `ModuleSchemaMigratorFailureTests` usa `SharedPostgres` sin la
  anotación y también pasa a `TestDatabase`. En `ChatStreamContractTests` solo cambia la forma de arrancar la base.

## D-10. Entornos y release

- **Hallazgo**: `shoplab-infra` ya declara `R2DBC_URL` para `chat-service`; `eval` y `retrieval` ya tienen
  `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/<servicio>/base/kustomization.yaml`. El compose de `helpdesk` no declara
  `R2DBC_URL` para el chat y usa la imagen `v0.6.0`. `catalog-service` sigue en JDBC (v0.2.0).
- **Decisión** (decidido por el coordinador): infra → `chat-service` (release `0.7.0`) → `helpdesk`, sin esperar a
  `catalog-service`: con `jdbc` fijado en `dev`, publicar no activa nada. El orden de ADR-0041 es el de activación.
- **Hallazgo**: `make up` levanta el clúster de `dev` (chat en `jdbc`); el compose multi-repo se levanta con
  `make up-all` (chat en `r2dbc`).
