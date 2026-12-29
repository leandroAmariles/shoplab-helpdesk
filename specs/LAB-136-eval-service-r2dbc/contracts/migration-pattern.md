# Contrato: patrón de migración de un servicio a R2DBC

Lo fija `shoplab-eval-service` (la primera migración real) y lo reutilizan LAB-137 (`chat-service`), LAB-138 y LAB-139
(`retrieval-service`) y LAB-140 (`catalog-service`). Parte de ADR-0041, de la plantilla (LAB-134) y de la base de pruebas
(LAB-135). Cada punto dice **qué se fija** y **dónde está** en `eval-service` (rutas desde `shoplab-eval-service/`, las que dejó la
implementación de LAB-136, PR eval-service #26).

## 1. Modo de persistencia

- Propiedad `shoplab.persistence.mode=jdbc|r2dbc`, **`r2dbc` por defecto**. Un valor distinto impide arrancar y el mensaje
  nombra la propiedad.
- Cada adaptador lleva `@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "<modo>")`; el de
  R2DBC añade `matchIfMissing = true`.
- Adaptadores JDBC en el subpaquete `infrastructure/out/persistence/jdbc/`; los R2DBC, en
  `infrastructure/out/persistence/r2dbc/`. El subpaquete JDBC se borra entero al retirar JDBC.
- La propiedad va en `config/` (`PersistenceProperties`, registrada en `EvalConfig`), se acepta sin distinguir mayúsculas y el modo
  activo se escribe en el log de arranque.
- Un valor inválido se rechaza **antes de crear ningún bean** con un `BeanFactoryPostProcessor` estático que enlaza la propiedad
  (`EvalConfig#persistenceModeValidator`); si se deja a la propiedad sola, el arranque falla antes en un caso de uso sin adaptador y
  el mensaje no nombra la propiedad (se vio ejecutando el jar).
- Dónde: `src/main/java/com/shoplab/eval/config/{PersistenceProperties,EvalConfig}.java` y
  `…/infrastructure/out/persistence/{jdbc,r2dbc}/`; prueba con la aplicación real: `persistence/PersistenceModeStartupTests`.

## 2. `DataSource` y Flyway

- En modo `r2dbc` **no existe bean `DataSource`**. Flyway migra con un `DataSource` privado **sin pool**
  (`DriverManagerDataSource` de `spring.datasource.*`) que `DatabaseConfig` crea y pasa a `ModuleSchemaMigrator` sin ser bean;
  no hay nada que cerrar y `ModuleSchemaMigrator` no cambia. El `@Bean` llama a `migrate()` dentro del método.
- En modo `jdbc` el servicio declara su `DataSource` con pool de forma explícita, condicionado al modo, y con él `JdbcTemplate` y
  `TransactionTemplate` (si la autoconfiguración no los crea junto a un `R2dbcTransactionManager`).
- **Orden de aplicación**: la declaración explícita del `DataSource` va en el mismo paso que añadir las dependencias R2DBC; en
  cuanto hay un `ConnectionFactory`, Spring Boot deja de autoconfigurarlo.
- Los adaptadores R2DBC llevan `@DependsOn("moduleSchemaMigrator")`; ningún bean adquiere una conexión reactiva mientras se
  crea el contexto.
- Dónde: `shared/config/DatabaseConfig.java` (transitoria: se simplifica al retirar JDBC) y
  `infrastructure/out/persistence/jdbc/JdbcPersistenceConfig.java` (el `DataSource` con pool del modo `jdbc`). Pruebas:
  `persistence/PersistenceModeR2dbcTests` (sin `DataSource` ni adaptadores JDBC) y `persistence/FlywayBeforePoolTests`
  (`r2dbc.pool.allocated` es 0 al terminar el arranque).

## 3. Configuración

- `spring.r2dbc.*` como la plantilla: `R2DBC_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `search_path` con el esquema del
  servicio **y `public`**, pool (`initial-size` 2, `max-size` 10, `max-idle-time` 10m, `max-acquire-time` 5s,
  `validation-query`).
- `spring.datasource.*` se conserva (JDBC y Flyway) y no cambia de nombre: `dev` y el compose alimentan las mismas variables.
- Readiness incluye `r2dbc` en los dos modos; `r2dbc.pool.*` se publica en `/actuator/prometheus`.
- Dependencias sin versión (BOM de Spring Boot), el **stack R2DBC estándar de la plantilla**: `spring-boot-starter-data-r2dbc`,
  `r2dbc-postgresql` (`compile`), `r2dbc-pool`, `r2dbc-proxy` y `spring-boot-starter-opentelemetry`; en pruebas
  `opentelemetry-sdk-testing`. Un servicio migrado no decide ninguna dependencia de persistencia (LAB-134, SC-003).
- OTLP apagado: `management.otlp.metrics.export.enabled: false` y la propiedad del endpoint de trazas **sin declarar**, ni vacía.
  Cada consulta es un span de cliente llamado `query` (el SQL va en el atributo `r2dbc.query[0]`) sin valores de parámetros, hijo del
  span de la petición; el `traceId` y el `requestId` van en los logs.
- Fijación `scram` 3.3 mientras el driver traiga 3.2 (CVE-2026-53712).
- Dónde: `pom.xml`, `src/main/resources/application.yml`. Pruebas: `observability/R2dbcQueryTracingTests`,
  `persistence/PersistenceHealthAndMetricsTests` (y su variante `JdbcMode`), `persistence/DatabaseUnavailableReadinessTests`.

## 4. Tipos con el driver

| Tipo | Escribir | Leer |
| --- | --- | --- |
| `jsonb` | `String` con `CAST($n AS jsonb)` (o `Json.of`) | `col::text` y la conversión de hoy |
| `timestamptz` | `OffsetDateTime` en UTC | `OffsetDateTime` → `Instant` |
| `numeric` | — | `BigDecimal` |
| `text[]` | `String[]` | `String[]`; nulo → lista vacía |
| nulo | `bindNull(n, Tipo.class)` (un ayudante), nunca `bind(n, null)` | `Boolean`/`String` nulos sin `wasNull` |

La conversión de filas y de `jsonb` que no usa tipos JDBC va en un componente fuera del paquete JDBC.
Dónde: `infrastructure/out/persistence/EvalRowConverter.java` (componente común, estático) y `persistence/R2dbcTypesTests` más
`infrastructure/out/persistence/EvalRowConverterTests` (los dos sentidos). Con `IN (:ids)` una `List<Long>` se expande; `count(*)` llega
como `Long`.

## 5. Transacciones

- `TransactionalOperator.transactional(...)` envuelve la cadena completa de una operación de escritura; los pasos con orden
  observable van con `concatMap`.
- La traducción de errores va **fuera** de la transacción, para que el rollback ocurra antes de traducir.
- Escribir por lotes no está probado (LAB-138): se inserta fila a fila.
- Cancelar la suscripción deshace la transacción y devuelve la conexión al pool (prueba con `r2dbc.pool.acquired == 0`).
- Dónde: `infrastructure/out/persistence/r2dbc/R2dbcEvalRunStoreAdapter.java`; prueba
  `…/r2dbc/R2dbcEvalRunStoreAdapterFailureTests`.

## 6. Errores

- Se decide por tipo de excepción, `SQLState` y nombre de restricción, no por texto de mensaje (solo de respaldo para el nombre).
- `DuplicateKeyException` por la restricción que corresponde → conflicto tipado; otra `DataIntegrityViolationException`
  → entrada inválida; el resto de `DataAccessException`, `TransactionException` y `R2dbcException` sin traducir (por ejemplo
  el timeout del pool) → indisponible.
- La restricción se lee de `PostgresqlException#getErrorDetails().getConstraintName()` (`r2dbc-postgresql` va en `compile` por eso).
- Ningún error repite datos de negocio. Los errores salen por el `GlobalExceptionHandler`, nunca como `ResponseEntity`.

## 7. Pruebas

- Base de LAB-135: `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})` en un campo
  estático, `TestDatabaseConfiguration` que conserva el `search_path`, ningún bean `Startable` que cierre el contenedor.
- Un servicio que migra por código (`spring.flyway.enabled: false`, como `eval`) añade a la base un `@DynamicPropertySource` que
  fija `spring.datasource.{url,username,password}` desde `TestDatabase.instance()` mientras exista `ModuleSchemaMigrator` o el modo
  `jdbc`: `FlywayConnectionDetails` no lo consume nadie.
- La prueba de base apagada no hereda de la base: usa `TestDatabase.register` y rompe solo `spring.r2dbc.url`.
- La cancelación con la transacción abierta se prueba sin azar: otra transacción inserta la misma clave sin confirmar para que la
  sentencia espere, se cancela, se deshace la otra y se comprueba `r2dbc.pool.acquired == 0`.
- Una batería abstracta de los puertos con una subclase por modo y una prueba cruzada (escribe uno, lee el otro).
- `StepVerifier` con plazo (`verify(Duration)`), sin `.block()` en las cadenas probadas; sembrar y limpiar con `DatabaseClient`.
- BlockHound sin permisos JDBC; cada permiso no JDBC nombra clase y método y su motivo. Se añade desde el principio
  `sun.security.provider.NativePRNG$RandomIO#implNextBytes` (lectura de `/dev/urandom` del cliente SCRAM): en Linux falla siempre,
  en Windows nunca.
- Pruebas de contrato HTTP y de equivalencia con las consultas documentadas: sin tocar.
- Dónde: `support/{TestDatabase,TestDatabaseConfiguration,ReactivePersistenceIntegrationTestBase,SqlFixtures}`; batería
  `infrastructure/out/persistence/EvalPersistencePortContractTests` con `JdbcModePortContractTests`, `R2dbcModePortContractTests` y
  `CrossModeTests`. `SqlFixtures` es un `DatabaseClient` bloqueante solo para sembrar y comprobar en las pruebas.

## 8. Arquitectura

- Copiar `ReactivePersistenceArchitectureRules` y sus fixtures. En la release de convivencia:
  `noJdbcOutsideFlyway(List.of("..persistence.jdbc..", "..blocking.."), List.of("DatabaseConfig"))`. Al retirar JDBC:
  `noJdbcOutsideFlyway()` sin parámetros.
- `BlockingCalls` solo se usa desde el paquete JDBC.
- Dónde: `architecture/persistence/{ReactivePersistenceArchitectureRules,ReactivePersistenceArchitectureTests}` y
  `architecture/ReactiveArchitectureRules` (regla A1 ampliada a `..persistence.r2dbc..`); BlockHound en
  `blockhound/{HelpdeskBlockHoundIntegration,BlockHoundPersistenceTests}`.
- Los fixtures de la regla van en un paquete que no importen las pruebas de arquitectura anteriores del servicio (en `eval`,
  `architecture/persistence/violations`), y `Schedulers` se prohíbe también en `..persistence.r2dbc..`.

## 9. Entornos y release

1. `shoplab-infra` fija `SHOPLAB_PERSISTENCE_MODE=jdbc` para el servicio en `dev` **antes** de publicar la release: el job de
   despliegue del servicio actualiza la imagen de `dev` en cada release.
2. El `docker compose` de `shoplab-helpdesk` sube la imagen y añade `R2DBC_URL`: local ejercita `r2dbc`.
3. Activar `r2dbc` en `dev` es un solo commit en `shoplab-infra` (LAB-142); volver atrás es poner `jdbc`.
4. JDBC se retira cuando el servicio ha pasado al menos una release en `dev` con `r2dbc` sin errores ni alertas nuevas.

## 10. Lo que cada historia siguiente añade por su cuenta

- **LAB-137 / LAB-139**: cancelación real con `cancelRequest()`; en LAB-139, además, `statement_timeout` por rama y pgvector con el códec del driver.
- **LAB-138**: escritura por lotes.
- **LAB-141**: medición de rendimiento.
- **LAB-112**: la fila del `outbox` en la misma transacción reactiva.
