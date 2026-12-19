# Contrato: base de pruebas reactivas, BlockHound y regla ArchUnit

Lo entrega `shoplab-service-template` y lo adoptan los servicios que migran a R2DBC en LAB-136 a LAB-140 (`eval`,
`catalog`, `chat` y `retrieval`). Se distribuye como código fuente en la plantilla (sin librería Maven compartida).

## 1. Base de pruebas de integración (`support`)

| Pieza | Responsabilidad |
| --- | --- |
| `TestDatabase` | Contenedor singleton `pgvector/pgvector:0.8.7-pg16` (misma versión que `compose.yaml` e `infra/docker-compose.yml`). Conserva `register(DynamicPropertyRegistry)` solo para pruebas que sobrescriben URLs (base vacía o base caída). |
| `TestDatabaseConfiguration` | `@TestConfiguration(proxyBeanMethods = false)`. Declara **solo** el bean `ConnectionFactoryOptionsBuilderCustomizer` que copia `R2dbcProperties.getProperties()` (preservando `schema: ${SERVICE_SCHEMA:<svc>},public`). No expone ningún bean `Startable`. |
| `ReactivePersistenceIntegrationTestBase` | Clase base abstracta anotada con `@SpringBootTest` e `@Import(TestDatabaseConfiguration.class)`. Declara `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class}) static final PostgreSQLContainer POSTGRES = TestDatabase.instance();`. Las pruebas estándar heredan de ella sin repetir `@DynamicPropertySource`. |

**Invariantes**:
1. Solo se arranca un contenedor PostgreSQL por JVM de pruebas y ningún cierre de contexto (`@DirtiesContext` o evicción de caché) lo detiene (`SharedContainerSurvivalIntegrationTest` lo verifica junto con la imagen `pgvector/pgvector:0.8.7-pg16`).
2. El contexto de pruebas no contiene ningún bean `javax.sql.DataSource`.
3. El `search_path` conserva `<esquema>,public` y las cotas del pool de `application.yml` siguen activas.

## 2. Contrato de pruebas de adaptadores (`StepVerifier`) y transacciones

Todo adaptador R2DBC de un servicio debe demostrar con `StepVerifier` (con plazo acotado `verify(Duration)` y sin `.block()` en flujos reactivos):

| Escenario | Qué verifica |
| --- | --- |
| Éxito | Escritura y lectura (`Mono` / `Flux`) emiten los elementos esperados y completan (`verifyComplete`). |
| Vacío | Búsqueda sin coincidencia devuelve `Mono.empty()` o `Flux.empty()` y completa sin emitir ni fallar. |
| Error traducido | Solo `DuplicateKeyException` o un `R2dbcException` con `SQLState 23505` en la cadena de causas se traduce a `BusinessException` (`ResponseCodeEnum.DUPLICATE_ENTITY` o el código de negocio del servicio). Otras `DataIntegrityViolationException` (p. ej. violación `NOT NULL`, `SQLState 23502`), `DataAccessException` o errores SQL técnicos se traducen a `TechnicalException` (`ResponseCodeEnum.DATABASE_ERROR`). El adaptador nunca devuelve ni importa `ResponseEntity`. |
| Cancelación de `Flux` | `StepVerifier` cancela tras consumir un subconjunto de filas (`thenCancel().verify(Duration)`), verificando `doOnCancel` marcado y `doOnComplete` sin marcar; repetir la cancelación más veces que `max-size` del pool deja `r2dbc.pool.acquired == 0` (Awaitility) y permite consultas posteriores. |
| Transacción reactiva (rollback) | Operación multi-escritura envuelta en `TransactionalOperator`: se confirma que la primera escritura ocurre efectivamente dentro de la transacción antes del fallo (tanto con fallo inyectado tras el primer `INSERT` como con clave duplicada en el segundo), el error se propaga y una consulta posterior verifica que ninguna escritura quedó persistida. Se verifica también el caso de commit cuando todas las escrituras tienen éxito. Cada escenario aísla sus datos por estado/prefijo único. |

## 3. BlockHound

| Pieza | Contrato |
| --- | --- |
| Dependencias | `io.projectreactor.tools:blockhound:1.0.18.RELEASE` y `org.junit.platform:junit-platform-launcher` (versión del BOM) en ámbito `test`. |
| Surefire | `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>` (preserva el agente de JaCoCo). |
| Instalación | `BlockHoundSessionListener` (`LauncherSessionListener`) registrado en `META-INF/services/org.junit.platform.launcher.LauncherSessionListener`. |
| Excepciones | `TemplateBlockHoundIntegration`: **cero excepciones JDBC** y **cero comodines**, verificado con prueba unitaria sobre `BlockHound.Builder`. Cualquier permiso no JDBC solo si se demuestra necesario, por clase y método exactos y con justificación. |
| Prueba negativa | `BlockHoundJdbcDetectionTest` ejecuta una llamada JDBC real en un hilo no bloqueante (`Schedulers.parallel()`) y exige `BlockingOperationError`; además verifica que una consulta R2DBC pasa sin error bajo BlockHound. |

## 4. Regla ArchUnit (`ReactivePersistenceArchitectureRules`)

| Aspecto | Regla |
| --- | --- |
| Alcance | Código de producción (`ImportOption.Predefined.DO_NOT_INCLUDE_TESTS`), con `.allowEmptyShould(true)` en todas las reglas compuestas. |
| Prohibido | Dependencias a `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (`JdbcTemplate`, `JdbcClient`, etc.), dependencias a cualquier clase con nombre simple `BlockingCalls`, y la propia existencia de una clase `BlockingCalls` fuera de las exclusiones transitorias. |
| Exclusión fija | Configuración de Flyway: clases en paquete `..flyway..` o con nombre simple `ModuleSchemaMigrator`. |
| Exclusión transitoria (servicios en migración) | Sobrecarga `noJdbcOutsideFlyway(List<String> transitionalPackages, List<String> transitionalClassSimpleNames)`: durante la convivencia (`shoplab.persistence.mode=jdbc\|r2dbc`, ADR-0041), cada servicio (`eval`, `chat`, `retrieval`) aísla sus adaptadores JDBC heredados en un subpaquete dedicado (p. ej. `..persistence.jdbc..`) para no desproteger los adaptadores R2DBC de `..persistence..`, incluye `..blocking..` y añade `DatabaseConfig` como clase transitoria. |
| Activación definitiva | Sobrecarga `noJdbcOutsideFlyway()` sin argumentos: cero exclusiones transitorias (tampoco `DatabaseConfig` ni una clase `BlockingCalls` sobrante). Activa por defecto en `shoplab-service-template`; cada servicio cambia a esta sobrecarga al retirar JDBC. |
| Autoverificación | Pruebas con fixtures que demuestran fallo para `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient`, dependencia a `BlockingCalls` y existencia aislada de `BlockingCalls`; paso para Flyway (`..flyway..`, `ModuleSchemaMigrator`) y exclusiones transitorias (`..transitional..`, `DatabaseConfig`), con control negativo equivalente para cada caso permitido. |
