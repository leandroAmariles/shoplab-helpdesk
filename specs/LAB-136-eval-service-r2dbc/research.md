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
  `PersistenceProperties` va en `config/`, con las demás propiedades del servicio, y se registra en `EvalConfig`
  (`@EnableConfigurationProperties`), porque `EvalServiceApplication` no usa `@ConfigurationPropertiesScan`. El valor se
  acepta sin distinguir mayúsculas (como `@ConditionalOnProperty`) y el modo activo se escribe en el log de arranque.
- **Motivo**: ADR-0041 fija la propiedad, su valor por defecto y que volver atrás es cambiarla.

## D-4. `DataSource` y Flyway

- **Hallazgo**: con un `ConnectionFactory` presente, Spring Boot no autoconfigura el `DataSource` (LAB-133, LAB-134 D-2).
  `ModuleSchemaMigrator` recibe hoy ese bean.
- **Decisión**: `ModuleSchemaMigrator` **no cambia** (ni su constructor ni su lógica): vive fuera de los paquetes que esta
  historia toca y hoy no cierra el `DataSource` que recibe. `DatabaseConfig` crea un `DataSource` privado **sin pool**
  (`DriverManagerDataSource`, de `spring-jdbc`, a partir de `spring.datasource.*`): abre una conexión por uso, Flyway las
  cierra y no hay nada que cerrar al terminar. El `@Bean` `moduleSchemaMigrator` pasa a construir el migrador con ese
  `DataSource` y a llamar a `migrate()` dentro del propio método (en lugar de `initMethod = "migrate"`), de modo que el
  `DataSource` no sale del método, no es un bean y `@DependsOn("moduleSchemaMigrator")` sigue valiendo. Como el
  `DriverManagerDataSource` resuelve el driver por `DriverManager`, `org.postgresql:postgresql` puede seguir con alcance
  `runtime`. En modo `jdbc` una configuración condicionada a `mode=jdbc` declara además el `DataSource` con pool de los
  adaptadores JDBC de forma explícita.
- **Orden de aplicación**: la declaración explícita del `DataSource` entra **en el mismo paso** que las dependencias
  R2DBC (T005): en cuanto hay un `ConnectionFactory`, Spring Boot deja de autoconfigurar el `DataSource` y el contexto
  actual (`JdbcTemplate`, `TransactionTemplate`, migrador) no arrancaría. Mientras no exista el modo, esa declaración es
  incondicional; en la Fase 4 pasa a estar condicionada a `jdbc`.
- **Se conservan** los nombres `spring.datasource.*`, que `dev` y el compose alimentan con `POSTGRES_URL`,
  `POSTGRES_USER` y `POSTGRES_PASSWORD`: ninguna variable cambia (FR-016).
- **Descartado**: pasar a `spring.flyway.url` y a la migración automática de Spring Boot como en la plantilla. `eval` migra
  por código esquema a esquema desde el monolito (LAB-105); cambiarlo es otra historia.
- **A comprobar**: (a) que en modo `r2dbc` no existe ningún bean `DataSource` (prueba de contexto) y no quedan conexiones ni
  hilos de Flyway tras arrancar; (b) que en modo `jdbc` el `DataSource` explícito activa la autoconfiguración de
  `JdbcTemplate` y de `TransactionTemplate` aun con un `R2dbcTransactionManager` presente; si no, se declaran de forma
  explícita en la configuración condicionada a `mode=jdbc` (son las dependencias de los adaptadores JDBC); (c) que
  ninguna prueba construye `DatabaseConfig` a mano esperando el `initMethod` anterior.

## D-5. Orden: Flyway antes del pool

- **Hallazgo (LAB-134 D-3)**: Spring Boot solo construye el `ConnectionPool`; las conexiones de `initial-size` se abren en la
  primera adquisición. Ninguna comprobación ni métrica adquiere una conexión al arrancar.
- **Decisión**: no añadir otro mecanismo. Los adaptadores R2DBC llevan `@DependsOn("moduleSchemaMigrator")` (como los JDBC)
  y se aplica la regla del patrón: ningún bean adquiere una conexión reactiva mientras se crea el contexto. `eval` no usa
  extensiones, así que el orden no cambia su resultado, pero es parte del patrón y una prueba de contexto lo cubre.

## D-6. Tipos: lo que cambia entre JDBC y R2DBC

| Columna / valor | JDBC hoy | R2DBC (`r2dbc-postgresql` 1.1.3) | Cómo se mantiene igual |
| --- | --- | --- | --- |
| `jsonb` al escribir | `?::jsonb` con `String` | `CAST(:p AS jsonb)` con `String` (con parámetros nombrados de `DatabaseClient` no se usa `:p::jsonb`, que `NamedParameterUtils` puede confundir) | **A comprobar**: enlazar como `String` con el cast; si el servidor lo rechaza, `Json.of(String)` |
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
- **Listas de identificadores**: las métricas de N ejecuciones se leen con `WHERE r.run_ref IN (:ids)` y una
  `Collection<Long>` (Spring expande los marcadores); `= ANY(:ids)` con `Long[]` es la alternativa si la expansión falla.
- **A comprobar** con una prueba de tipos contra una base real, en los dos sentidos (ver D-9): incluye `text[]` vacío
  (`new String[0]`, posible en `expected_documents` y `retrieved_documents`) y el tipo de `count(*)` (`Long`, no `Integer`).

## D-7. Transacción del guardado

- **Decisión**: un único `TransactionalOperator.transactional(...)` envuelve la cadena completa: `INSERT eval_run …
  RETURNING id`, después, para cada resultado y en orden (`concatMap`), el `INSERT eval_case … ON CONFLICT … RETURNING id,
  inserted` y el `INSERT eval_result`. El conteo de `casesCreated` sale de `inserted`, como hoy. La traducción de errores
  (`onErrorMap`) va fuera de la transacción para que el rollback ocurra antes de traducir (patrón de LAB-135).
- **Motivo del orden secuencial**: el conteo y el comportamiento observable de JDBC (un caso repetido dentro de la misma
  ejecución) dependen del orden. La escritura por lotes no está probada (ADR-0041, LAB-138): no se intenta.
- **Hallazgo**: la inserción de resultados de hoy es un `batchUpdate` JDBC. Con R2DBC pasa a una sentencia por resultado
  dentro de la misma transacción; el coste de latencia no se mide aquí (LAB-141).
- **A comprobar**: que cancelar la suscripción con la transacción abierta la deshace y devuelve la conexión (la prueba de
  cancelación de LAB-135 con `r2dbc.pool.acquired == 0`).
- **Cómo se cancela con la transacción abierta, sin azar**: `save` devuelve un `Mono`; cancelarlo a ciegas puede ocurrir antes
  de adquirir la conexión o después del commit. La prueba abre en otra conexión una transacción que inserta el mismo
  `run_id` sin confirmar: el `INSERT` del guardado queda esperando el índice único, con la transacción ya abierta.
  Entonces se cancela, se deshace la otra transacción y se comprueba con Awaitility que `r2dbc.pool.acquired` vuelve a `0`
  y que no hay filas. (ADR-0041: cancelar no detiene la sentencia en PostgreSQL; la conexión se libera cuando termina.)

## D-8. Traducción de errores

- **Hallazgo**: con `DatabaseClient`, Spring traduce los fallos a `DataAccessException`: `DuplicateKeyException`
  (`23505`) y `DataIntegrityViolationException` para el resto de `23xxx`; los de conexión y de pool llegan como
  `DataAccessResourceFailureException` o `TransientDataAccessResourceException` (LAB-135, spec).
- **Decisión**: `translate` conserva la estructura del JDBC: `DuplicateKeyException` + nombre de la restricción
  `eval_run_run_id_key` en la cadena de causas → `EvalRunAlreadyExistsException`; otra `DataIntegrityViolationException`
  → `EvalRunInvalidException`; `DataAccessException` o `TransactionException` → `EvalStoreUnavailableException`. Se añade
  `R2dbcException` sin traducir (por ejemplo el timeout de adquisición del pool) a la misma rama de indisponibilidad.
- **Mejora**: el nombre de la restricción se lee de `PostgresqlException#getErrorDetails().getConstraintName()` en la cadena de
  causas (`io.r2dbc.spi.R2dbcException` solo expone el `SQLState`), no del texto del mensaje; el mensaje solo se usa de
  respaldo, como hoy. Por eso `r2dbc-postgresql` va con alcance `compile` (a diferencia de `org.postgresql:postgresql`,
  `runtime`).
- **A comprobar**: que `DuplicateKeyException` llega también cuando el segundo guardado concurrente pierde la carrera por
  `eval_run_run_id_key`, y que una clave duplicada de **otra** restricción (un caso repetido dentro de la misma ejecución,
  `eval_result_case_once_per_run_key`) da `EvalRunInvalidException` y no `EvalRunAlreadyExistsException`.

## D-9. Pruebas: una batería, dos adaptadores

- **Decisión**: una clase abstracta con los casos de los puertos (éxito, vacío, errores, atomicidad, nulos, tipos, orden y
  límite del listado) y dos subclases que fijan `shoplab.persistence.mode`. Una prueba aparte escribe con un modo y lee con el
  otro. Así "las mismas garantías" no depende de que dos copias de las pruebas se mantengan a la vez.
- **Decisión**: adoptar la clase base de LAB-135 (`ReactivePersistenceIntegrationTestBase`, `@ServiceConnection` en campo
  estático, `TestDatabaseConfiguration` para conservar `search_path`) y sustituir `@PostgresTest` / `SharedPostgres`. Se
  conserva `max_connections` alto del contenedor, que el servicio ya necesitaba por sus contextos en caché.
- **Cableado de `spring.datasource.*` (exacto)**: en la plantilla Flyway lo configura Spring Boot, por eso basta
  `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})`. En `eval-service`
  `spring.flyway.enabled` es `false` y migra `DatabaseConfig` desde `spring.datasource.*`, así que **nadie consume
  `FlywayConnectionDetails`** y `@ServiceConnection` no cablea esas propiedades. Mientras exista `ModuleSchemaMigrator` y el modo
  `jdbc`, la clase base añade un `@DynamicPropertySource` que fija `spring.datasource.url`, `.username` y `.password` desde
  `TestDatabase.instance()` (`getJdbcUrl()`, `getUsername()`, `getPassword()`), y mantiene el `@ServiceConnection` acotado
  como en la plantilla (sin `JdbcConnectionDetails`: en modo `r2dbc` ningún bean `DataSource`). Sin eso las pruebas que
  migran o corren en `jdbc` conectarían a `localhost:5432/eval`. Al retirar JDBC el `@DynamicPropertySource` se sustituye por
  la URL de Flyway.
- **Hallazgo**: las pruebas actuales siembran y limpian con `JdbcTemplate` (`EvalApiIntegrationTests`,
  `EvalHistoryEquivalenceTests`, `EvalHistoryNoTextTests`, `EvalHistoryQueriesTests`, `EvalNoTextStoredTests`,
  `HistoryQueryFixtures` y `EvalSchemaIntegrationTests`, además de las del adaptador JDBC). En modo `r2dbc` no hay
  `DataSource` ni `JdbcTemplate`: pasan a `DatabaseClient` (un ayudante de pruebas). Dos detalles:
  `EvalSchemaIntegrationTests` inserta con `?` y valores nulos (`commit_sha`, `judge`, `evaluator`): hay que reescribir los
  marcadores y usar `bindNull`; y `HistoryQueryFixtures.run(...)` ejecuta `02-run-parameters.sql`, que selecciona `prompts`,
  `judge`, `evaluator` y `retrieval_config` como `jsonb` sin `::text`: con `DatabaseClient` llegan como
  `io.r2dbc.postgresql.codec.Json`, y el ayudante los convierte con `Json#asString()` para no tocar los `.sql`.
  `JdbcEvalRunStoreAdapterFailureTests` y las del adaptador JDBC no cambian de lógica.
- **Hallazgo**: `SharedPostgres` fija `shoplab.retrieval.client.base-url=http://localhost:1`, que `eval-service` no lee (no
  llama a `retrieval-service`: llama a `chat-service`, `shoplab.chat.settings.client.base-url`). No se traslada.
- **Descartado**: ejecutar toda la suite en modo `jdbc` para no tocar las pruebas: dejaría sin cubrir el camino por defecto.

## D-10. BlockHound y ArchUnit

- **Hallazgo**: la plantilla permite una sola llamada que bloquea y no es JDBC: `sun.security.provider.NativePRNG$RandomIO`
  `implNextBytes` (la lectura de `/dev/urandom` del cliente SCRAM, `ScramFunctions.nonce`, al autenticar una conexión
  nueva). `specs/LAB-135-reactive-persistence-testing/validation.md` lo dejó probado: **en Windows esa llamada no dispara
  BlockHound nunca; en Linux, el de la CI, falla siempre**. Esperar a que falle en local fallaría en el primer push.
- **Decisión**: añadirlo desde el principio a `HelpdeskBlockHoundIntegration`, con ese motivo escrito junto a él, y no
  esperar a una prueba local. Los permisos actuales (`MimeTypeUtils` y el de Kotlin, heredado de `openai-java` en LAB-84 y que
  `eval-service` ya no usa) no cambian: no son JDBC ni comodines y retirar el de Kotlin es una limpieza ajena a esta
  historia. Se copia la prueba que afirma que no hay permisos JDBC ni comodines.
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
- **Hallazgo (guarda de `Schedulers`)**: en `ReactiveArchitectureRules` (LAB-111) la regla A1 (`Schedulers` fuera de la
  infraestructura) solo cubre `..domain..`, `..application..` y `..in.rest..`, y la A3 solo lo que está fuera de
  `..infrastructure..`; por tanto `..infrastructure.out.persistence.r2dbc..` **no estaba protegido**. Decisión: añadir
  `..persistence.r2dbc..` a la lista de la regla A1, con su fixture bajo `architecture/violations/persistence/r2dbc/`, de modo
  que `ReactiveArchitectureTests` lo cubra. Es un cambio de prueba, no de producción.
- **Decisión (fixtures de LAB-135)**: `ReactiveArchitectureTests` importa todo
  `com.shoplab.eval.architecture.violations` y exige que **cada** regla de LAB-111 detecte su fixture. Los fixtures de
  `noJdbcOutsideFlyway` (`UsesJavaSql`, `transitional/`, `flyway/`…) viven en `com.shoplab.eval.architecture.persistence.violations`,
  un paquete hermano que ese test no importa, para no interferir con él.

## D-11. Dependencias y `scram`

- **Decisión**: añadir el stack R2DBC estándar de la plantilla, sin versión (BOM): `spring-boot-starter-data-r2dbc`,
  `org.postgresql:r2dbc-postgresql` (alcance `compile`, porque el adaptador lee `PostgresqlException`; el JDBC
  `org.postgresql:postgresql` sigue en `runtime`), `io.r2dbc:r2dbc-pool`, `io.r2dbc:r2dbc-proxy` y
  `spring-boot-starter-opentelemetry`; en pruebas `spring-boot-testcontainers`, `testcontainers-r2dbc` y
  `opentelemetry-sdk-testing`. Conservar `spring-boot-starter-jdbc`, `org.postgresql:postgresql` y Flyway.
- **Decisión del coordinador (unificar al alza; sustituye a la decisión inicial de dejar fuera el trazado)**: `eval-service`
  lleva `r2dbc-proxy` y el starter de OpenTelemetry con la exportación OTLP apagada, igual que la plantilla
  (LAB-134, D-9 y SC-003) y que LAB-138. Motivos: (1) la plantilla fija el stack R2DBC estándar para que migrar un servicio
  no exija decidir ninguna dependencia ni propiedad de persistencia, y `docs/fases/F5-creacion-de-servicios-desde-plantilla.md`
  ya lo describe como comportamiento de serie; (2) `contracts/migration-pattern.md` es lo que copian `catalog`, `chat` y
  `retrieval`: un patrón sin proxy dividiría la flota entre servicios con spans `r2dbc.query` y servicios ciegos cuando se
  active OTLP; (3) `eval` es el servicio más simple, el lugar más barato para validar pronto que el proxy
  (`ProxyConnectionFactory` envuelve el `ConnectionFactory`) convive con `r2dbc.pool.*`, `TransactionalOperator`,
  `RequestIdFilter`, BlockHound y `scram` 3.3; (4) coste mínimo: dos dependencias del BOM, sin código de producción y unas
  líneas de `application.yml`. `ArchitectureTests` solo prohíbe `io.opentelemetry..` en `com.shoplab.eval.domain..`, sin
  conflicto.
- **Configuración que acompaña (como la plantilla)**: `management.otlp.metrics.export.enabled: false` (el starter trae
  `micrometer-registry-otlp`, que exporta por defecto a `localhost`) y **no declarar**
  `management.opentelemetry.tracing.export.otlp.endpoint`, ni vacía: una variable vacía ya cuenta como presente. Los
  parámetros de las consultas no se incluyen en los spans (`include-parameter-values=false`, el defecto). Muestreo por
  defecto (0,1); el `traceId` está en los logs aunque la traza no se muestree y la prueba lo sube a 1.
- **A comprobar**: que el proxy, el pool, `TransactionalOperator`, BlockHound y `scram` 3.3 conviven: una prueba con
  `opentelemetry-sdk-testing` ve el span `r2dbc.query` hijo de la traza de la petición y sin valores de parámetros.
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
  el plan. Cara inversa, también documentada: en modo `jdbc` la disponibilidad **no** vigila el pool JDBC que sirve el
  tráfico (el indicador `db` existe en `/actuator/health`, pero no está en el grupo `readiness`).
- **Prueba de base apagada**: no hereda de `ReactivePersistenceIntegrationTestBase`; como `DatabaseUnavailableReadinessTest` de la
  plantilla, usa `TestDatabase.register` con `spring.datasource.*` apuntando al contenedor (la migración necesita la base) y
  rompe solo `spring.r2dbc.url`. Descartado: excluir la autoconfiguración R2DBC en modo `jdbc` (más piezas por condición y la vuelta atrás dejaría
  de ejercitar la configuración que se activará).

## D-13. Entornos

- **Decisión (ADR-0041, punto 2)**: `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` en `apps/eval-service/base/kustomization.yaml`
  (el `configMapGenerator`) antes de la release. El `configMapGenerator` cambia el nombre del `ConfigMap` y reinicia el
  `Deployment` de `eval-service` (`maxSurge: 0`); la imagen actual ignora la variable.
- **Hallazgo**: el job de despliegue de `shoplab-eval-service` actualiza `images:` del overlay `dev` en cada release (comentario
  del overlay). Si la release salieran antes de la fijación, `dev` arrancaría con `r2dbc` por defecto. Por eso el orden de merge es
  infra → servicio.
- **Decisión**: el `docker compose` local de `shoplab-helpdesk` (el que levanta `make up-all`) fija la imagen de la release y
  añade `R2DBC_URL`; ese entorno ejercita `r2dbc` y `dev` queda en `jdbc` hasta LAB-142.
- **Hallazgo**: `make up` no usa el compose: levanta las dependencias y el clúster de `dev` (k3s); el sistema completo con
  Docker Compose (LAB-110) es `make up-all`. La comprobación de entorno al cierre es `make up`.

## D-14. Qué no se hace

- Sin `offset`/cursor, `shoplab-contracts`, gateway ni frontend (D-2). El coordinador lo dejó fuera por ser un cambio
  aditivo del contrato HTTP.
- Sin cambios de esquema ni de migraciones.
- Sin destino de trazas (Tempo, Jaeger, Langfuse): los spans quedan en memoria (pruebas) y en el `traceId` de los logs;
  la exportación OTLP queda apagada (D-11).
- Sin `statement_timeout` ni `cancelRequest()`: la lectura del historial es corta y no promete cancelar la sentencia
  (ADR-0041 los exige solo a LAB-137 y LAB-139).
- Sin escritura por lotes (LAB-138) ni medición de rendimiento (LAB-141).
- Sin retirar el adaptador JDBC ni activar `r2dbc` en `dev` (LAB-142).
