# Research: LAB-136

Leído el 2026-12-21 en `origin/main` de `shoplab-eval-service` (`13e9bdd`, v0.1.1, Spring Boot 4.1.2),
`shoplab-service-template` (`5094189`), `shoplab-infra` (`c0bb8e1`) y `shoplab-helpdesk` (`760ea61`), solo lectura.
Lo marcado **A comprobar** es una hipótesis: la implementación la fija con una prueba antes de apoyarse en ella.

## D-1. Estado de partida de `eval-service`

- **Hallazgo**: dos adaptadores JDBC (`JdbcEvalRunStoreAdapter`, `JdbcEvalHistoryAdapter`) detrás de `EvalRunStorePort`
  y `EvalHistoryPort`; ambos devuelven `Mono` y aíslan el bloqueo con `BlockingCalls` (`boundedElastic`).
- **Hallazgo**: `DatabaseConfig` declara `ModuleSchemaMigrator` con el `DataSource` autoconfigurado de
  `spring.datasource.*`; Flyway se ejecuta por código, un `Flyway` por esquema (`spring.flyway.enabled: false`). Los
  adaptadores llevan `@DependsOn("moduleSchemaMigrator")`.
- **Hallazgo**: el servicio ya tiene `ReactorContextConfig` (accesor de `requestId` para el MDC), reglas ArchUnit de LAB-111
  (`ReactiveArchitectureRules`), BlockHound por sesión JUnit y la base de pruebas propia `SharedPostgres` /
  `@PostgresTest` (mismo contenedor `pgvector/pgvector:0.8.7-pg16`, `max_connections` 600).
- **Consecuencia**: no hay que crear nada de cero; se añade el adaptador R2DBC, se aísla el JDBC y se sustituye la base de
  pruebas por la de LAB-135.

## D-2. Paginación: `LIMIT` en SQL, sin `offset` ni cursor (decisión)

- **Hallazgo**: `LIST_RUNS` ya termina en `ORDER BY started_at DESC, run_id DESC LIMIT ?`. `limit` va de 1 a 500 (defecto 100,
  `EvalConstants`) y la pantalla sube 100 → 250 → 500 (`docs/admin-eval.md`). Solo se invierte en memoria
  (`Collections.reverse`) para devolver en orden cronológico. No existe `offset` ni cursor y el contrato
  `shouldListEvalHistoryRuns.yml` no los menciona.
- **Decisión del coordinador (opción A)**: el adaptador R2DBC conserva el `LIMIT` y resuelve el orden en la consulta
  (subconsulta `ORDER BY started_at DESC, run_id DESC LIMIT n` y orden ascendente por fuera, mismo desempate). Sin
  parámetros nuevos.
- **Descartado**: `offset` o cursor en `GET /api/eval/history/runs`. Es un cambio aditivo del contrato HTTP: toca
  `shoplab-contracts` (OpenAPI y release), el stub de contrato, el gateway y probablemente el frontend. Ampliaría el
  alcance más allá de migrar el adaptador. Si se pide, es otra historia.
- **Lo demás "en memoria"**: el detalle de una ejecución carga todos sus resultados; está acotado por el dataset (unos 120
  casos) y no es un listado paginable. No cambia.

## D-3. Elegir el adaptador por propiedad

- **Decisión**: `@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "r2dbc",
  matchIfMissing = true)` en los adaptadores R2DBC y `havingValue = "jdbc"` en los JDBC. Un valor inválido se rechaza al
  arrancar con un validador de la propiedad (`@ConfigurationProperties` con enum y mensaje que nombra los valores), no por
  el silencio de las dos condiciones falsas, que dejaría el contexto sin adaptadores y fallaría más tarde y peor.
- **Motivo**: ADR-0041 fija la propiedad, su valor por defecto y que volver atrás es cambiarla.

## D-4. `DataSource` y Flyway

- **Hallazgo**: con un `ConnectionFactory` presente, Spring Boot no autoconfigura el `DataSource` (LAB-133, LAB-134 D-2).
  `ModuleSchemaMigrator` recibe hoy ese bean.
- **Decisión**: `ModuleSchemaMigrator` se construye con un `DataSource` privado creado en `DatabaseConfig` a partir de
  `spring.datasource.*` y cerrado al terminar `migrate()`; no es un bean. En modo `jdbc` otra configuración condicionada
  declara el `DataSource` del adaptador JDBC de forma explícita. `ModuleSchemaMigrator` no cambia su lógica ni su
  excepción `ModuleMigrationException`.
- **Se conservan** los nombres `spring.datasource.*`, que `dev` y el compose alimentan con `POSTGRES_URL`,
  `POSTGRES_USER` y `POSTGRES_PASSWORD`: ninguna variable cambia (FR-016).
- **Descartado**: pasar a `spring.flyway.url` y a la migración automática de Spring Boot como en la plantilla. `eval` migra
  por código esquema a esquema desde el monolito (LAB-105); cambiarlo es otra historia.
- **A comprobar**: que en modo `r2dbc` no existe ningún bean `DataSource` (prueba de contexto) y que el pool de Flyway se
  cierra (sin hilos ni conexiones tras arrancar).

## D-5. Orden: Flyway antes del pool

- **Hallazgo (LAB-134 D-3)**: Spring Boot solo construye el `ConnectionPool`; las conexiones de `initial-size` se abren en la
  primera adquisición. Ninguna comprobación ni métrica adquiere una conexión al arrancar.
- **Decisión**: no añadir otro mecanismo. Los adaptadores R2DBC llevan `@DependsOn("moduleSchemaMigrator")` (como los JDBC)
  y se aplica la regla del patrón: ningún bean adquiere una conexión reactiva mientras se crea el contexto. `eval` no usa
  extensiones, así que el orden no cambia su resultado, pero es parte del patrón y una prueba de contexto lo cubre.

## D-6. Tipos: lo que cambia entre JDBC y R2DBC

| Columna / valor | JDBC hoy | R2DBC (`r2dbc-postgresql` 1.1.3) | Cómo se mantiene igual |
| --- | --- | --- | --- |
| `jsonb` al escribir | `?::jsonb` con `String` | `$n::jsonb` con `String` | **A comprobar**: enlazar como `String` con el cast; si el servidor lo rechaza, `Json.of(String)` |
| `jsonb` al leer | `col::text` | `col::text` | Se conserva el `::text`: llega `String` y las conversiones actuales sirven |
| `timestamptz` | `OffsetDateTime` en UTC | `OffsetDateTime` | Se escribe `OffsetDateTime.ofInstant(i, UTC)`; se compara el `Instant` |
| `numeric` (`avg`) | `BigDecimal` | `BigDecimal` | `MetricStat` toma `doubleValue()` como hoy; media sin valores = `null` |
| `text[]` | `java.sql.Array` | `String[]` | Se enlaza y se lee `String[]`; arreglo nulo = lista vacía como hoy |
| `bigint` identidad | `Long` | `Long` | `RETURNING id` |
| `boolean` nulo (`abstained`) | `wasNull()` | `Boolean` nulo | Lectura con `row.get(col, Boolean.class)` |
| `(xmax = 0) AS inserted` | `boolean` | `Boolean` | Igual |
| Parámetro nulo | `null` en `?` | **`bind(n, null)` lanza**; `bindNull(n, Tipo.class)` | Un solo ayudante que enlaza opcionales con su tipo |

- **Hallazgo (LAB-135)**: `bind` con `null` lanza `IllegalArgumentException` síncrona antes de llegar a la base; el patrón
  usa `bindNull`.
- **A comprobar** con una prueba de tipos contra una base real, en los dos sentidos (ver D-9).

## D-7. Transacción del guardado

- **Decisión**: un único `TransactionalOperator.transactional(...)` envuelve la cadena completa: `INSERT eval_run …
  RETURNING id`, después, para cada resultado y en orden (`concatMap`), el `INSERT eval_case … ON CONFLICT … RETURNING id,
  inserted` y el `INSERT eval_result`. El conteo de `casesCreated` sale de `inserted`, como hoy. La traducción de errores
  (`onErrorMap`) va fuera de la transacción para que el rollback ocurra antes de traducir (patrón de LAB-135).
- **Motivo del orden secuencial**: el conteo y el comportamiento observable de JDBC (un caso repetido dentro de la misma
  ejecución) dependen del orden. La escritura por lotes no está probada (ADR-0041, LAB-138): no se intenta.
- **Hallazgo**: la inserción de resultados de hoy es un `batchUpdate` JDBC. Con R2DBC pasa a una sentencia por resultado
  dentro de la misma transacción; el coste de latencia no se mide aquí (LAB-141).
- **A comprobar**: que cancelar la suscripción a mitad deshace la transacción y devuelve la conexión (la prueba de
  cancelación de LAB-135 con `r2dbc.pool.acquired == 0`).

## D-8. Traducción de errores

- **Hallazgo**: con `DatabaseClient`, Spring traduce los fallos a `DataAccessException`: `DuplicateKeyException`
  (`23505`) y `DataIntegrityViolationException` para el resto de `23xxx`; los de conexión y de pool llegan como
  `DataAccessResourceFailureException` o `TransientDataAccessResourceException` (LAB-135, spec).
- **Decisión**: `translate` conserva la estructura del JDBC: `DuplicateKeyException` + nombre de la restricción
  `eval_run_run_id_key` en la cadena de causas → `EvalRunAlreadyExistsException`; otra `DataIntegrityViolationException`
  → `EvalRunInvalidException`; `DataAccessException` o `TransactionException` → `EvalStoreUnavailableException`. Se añade
  `R2dbcException` sin traducir (por ejemplo el timeout de adquisición del pool) a la misma rama de indisponibilidad.
- **Mejora**: el nombre de la restricción se lee del `SQLState` y `constraint_name` del `R2dbcException` de la cadena, no del
  texto del mensaje; el mensaje solo se usa de respaldo, como hoy.
- **A comprobar**: que `DuplicateKeyException` llega también cuando el segundo guardado concurrente pierde la carrera por
  `eval_run_run_id_key`.

## D-9. Pruebas: una batería, dos adaptadores

- **Decisión**: una clase abstracta con los casos de los puertos (éxito, vacío, errores, atomicidad, nulos, tipos, orden y
  límite del listado) y dos subclases que fijan `shoplab.persistence.mode`. Una prueba aparte escribe con un modo y lee con el
  otro. Así "las mismas garantías" no depende de que dos copias de las pruebas se mantengan a la vez.
- **Decisión**: adoptar la clase base de LAB-135 (`ReactivePersistenceIntegrationTestBase`, `@ServiceConnection` en campo
  estático, `TestDatabaseConfiguration` para conservar `search_path`) y sustituir `@PostgresTest` / `SharedPostgres`. Se
  conserva `max_connections` alto del contenedor, que el servicio ya necesitaba por sus contextos en caché.
- **Hallazgo**: las pruebas actuales siembran y limpian con `JdbcTemplate` (`EvalHistoryEquivalenceTests`,
  `HistoryQueryFixtures`, entre otras). En modo `r2dbc` no hay `DataSource` ni `JdbcTemplate`: pasan a `DatabaseClient`
  (un ayudante de pruebas). `JdbcEvalRunStoreAdapterFailureTests` y las del adaptador JDBC no cambian de lógica.
- **Descartado**: ejecutar toda la suite en modo `jdbc` para no tocar las pruebas: dejaría sin cubrir el camino por defecto.

## D-10. BlockHound y ArchUnit

- **Hallazgo**: la plantilla permite una sola llamada que bloquea y no es JDBC: `sun.security.provider.NativePRNG$RandomIO`
  `implNextBytes` (la lectura de `/dev/urandom` del cliente SCRAM del driver al autenticar una conexión nueva). `eval-service`
  no tiene hoy una conexión reactiva y puede necesitar el mismo permiso.
- **Decisión**: añadirlo a `HelpdeskBlockHoundIntegration` solo si una prueba real lo exige, con el mismo motivo escrito junto
  a él. Los permisos actuales (`MimeTypeUtils`, Kotlin) no cambian. Se copia la prueba que afirma que no hay permisos JDBC
  ni comodines.
- **Decisión**: copiar `ReactivePersistenceArchitectureRules` y sus fixtures de la plantilla y activar
  `noJdbcOutsideFlyway(List.of("..persistence.jdbc..", "..blocking.."), List.of("DatabaseConfig"))` en esta release.
  `ModuleSchemaMigrator` ya está permitido por nombre. Al retirar JDBC se pasa a `noJdbcOutsideFlyway()` y se borra la
  excepción.
- **Hallazgo**: la historia dice "sin `BlockingCalls` en el código de producción" y a la vez conserva el adaptador JDBC. ADR-0041
  (punto 5) lo resuelve: `BlockingCalls` solo en el adaptador JDBC y la regla excluye ese paquete; LAB-133 lo anotó
  (`validation.md`, fila LAB-136).
- **A comprobar**: que `BlockingCalls` (hoy en `shared/infrastructure/out/blocking`) puede quedarse en su paquete y ese
  paquete entra en las exclusiones, o moverse a `..persistence.jdbc..`; se prefiere mantenerlo para no tocar los
  adaptadores JDBC más que su paquete.

## D-11. Dependencias y `scram`

- **Decisión**: añadir `spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql` y `io.r2dbc:r2dbc-pool` sin
  versión; en pruebas `spring-boot-testcontainers` y `testcontainers-r2dbc`. Conservar `spring-boot-starter-jdbc`,
  `org.postgresql:postgresql` y Flyway. No añadir `r2dbc-proxy` ni el starter de OpenTelemetry (fuera de alcance).
- **Hallazgo (LAB-134, `validation.md`)**: `r2dbc-postgresql` 1.1.3 trae `scram` 3.2 (CVE-2026-53712, HIGH) y Trivy lo marca;
  la plantilla fija 3.3 en `dependencyManagement`. Lo mismo hace falta aquí.
- **A comprobar**: que `postgresql` (JDBC) funciona con `scram` 3.3 (autenticación SCRAM por JDBC en las pruebas del
  adaptador JDBC y de Flyway) y que `dependency:tree` solo muestra 3.3.

## D-12. Disponibilidad (readiness) en los dos modos

- **Hallazgo**: en modo `r2dbc` solo existe el componente `r2dbc`; en modo `jdbc` existen `db` y `r2dbc` mientras el
  `ConnectionFactory` siga configurado. Spring Boot rechaza el arranque si un grupo nombra un componente que no existe, y
  no hay forma simple de cambiar el grupo según una propiedad propia.
- **Decisión**: `readiness` incluye `readinessState,r2dbc` en los dos modos (como la plantilla). En modo `jdbc` el pool reactivo
  no abre conexiones salvo que la comprobación de salud lo haga, y la `R2DBC_URL` ya existe en `dev` (LAB-134).
- **Riesgo asumido**: en modo `jdbc` la disponibilidad depende de una URL reactiva válida. Se documenta en el `README.md` y en
  el plan. Descartado: excluir la autoconfiguración R2DBC en modo `jdbc` (más piezas por condición y la vuelta atrás dejaría
  de ejercitar la configuración que se activará).

## D-13. Entornos

- **Decisión (ADR-0041, punto 2)**: `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/eval-service/base/kustomization.yaml`
  (el `configMapGenerator`) antes de la release. El `configMapGenerator` cambia el nombre del `ConfigMap` y reinicia el
  `Deployment` de `eval-service` (`maxSurge: 0`); la imagen actual ignora la variable.
- **Hallazgo**: el job de despliegue de `shoplab-eval-service` actualiza `images:` del overlay `dev` en cada release (comentario
  del overlay). Si la release salieran antes de la fijación, `dev` arrancaría con `r2dbc` por defecto. Por eso el orden de merge es
  infra → servicio.
- **Decisión**: el `docker compose` local de `shoplab-helpdesk` fija la imagen de la release y añade `R2DBC_URL`; local
  ejercita `r2dbc` y `dev` queda en `jdbc` hasta LAB-142.

## D-14. Qué no se hace

- Sin `offset`/cursor, `shoplab-contracts`, gateway ni frontend (D-2).
- Sin cambios de esquema ni de migraciones.
- Sin trazado por consulta, `r2dbc-proxy` ni OpenTelemetry (los trae la plantilla; `eval` no los necesita para el criterio).
- Sin `statement_timeout` ni `cancelRequest()`: la lectura del historial es corta y no promete cancelar la sentencia
  (ADR-0041 los exige solo a LAB-137 y LAB-139).
- Sin escritura por lotes (LAB-138) ni medición de rendimiento (LAB-141).
- Sin retirar el adaptador JDBC ni activar `r2dbc` en `dev` (LAB-142).
