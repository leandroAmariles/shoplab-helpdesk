# Contrato: base de pruebas reactivas, BlockHound y regla ArchUnit

Lo entrega `shoplab-service-template` y lo adoptan los servicios que migran a R2DBC en LAB-136 a LAB-140 (`eval`,
`catalog`, `chat` y `retrieval`). Se distribuye como código fuente en la plantilla (sin librería Maven compartida).

## 1. Base de pruebas de integración (`support`)

| Pieza | Responsabilidad |
| --- | --- |
| `TestDatabase` | Contenedor singleton `pgvector/pgvector:0.8.7-pg16` (misma versión que `compose.yaml` e `infra/docker-compose.yml`). Conserva `register(DynamicPropertyRegistry)` solo para pruebas que sobrescriben URLs (base vacía o base caída). |
| `TestDatabaseConfiguration` | `@TestConfiguration(proxyBeanMethods = false)`. Declara `@Bean(destroyMethod = "") @ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})` devolviendo `TestDatabase.instance()`, y un bean `ConnectionFactoryOptionsBuilderCustomizer` que copia `R2dbcProperties.getProperties()` (preservando `schema: ${SERVICE_SCHEMA:<svc>},public`). |
| `ReactivePersistenceIntegrationTestBase` | Clase base abstracta anotada con `@SpringBootTest` e `@Import(TestDatabaseConfiguration.class)`. Las pruebas estándar heredan de ella sin repetir `@DynamicPropertySource`. |

**Invariantes**:
1. Solo se arranca un contenedor PostgreSQL por JVM de pruebas y ningún cierre de contexto lo detiene.
2. El contexto de pruebas no contiene ningún bean `javax.sql.DataSource`.
3. El `search_path` conserva `<esquema>,public` y las cotas del pool de `application.yml` siguen activas.

## 2. Contrato de pruebas de adaptadores (`StepVerifier`) y transacciones

Todo adaptador R2DBC de un servicio debe demostrar con `StepVerifier` (sin `.block()` en flujos reactivos):

| Escenario | Qué verifica |
| --- | --- |
| Éxito | Escritura y lectura (`Mono` / `Flux`) emiten los elementos esperados y completan (`verifyComplete`). |
| Vacío | Búsqueda sin coincidencia devuelve `Mono.empty()` o `Flux.empty()` y completa sin emitir ni fallar. |
| Error traducido | Fallos de integridad (`DuplicateKeyException` / `DataIntegrityViolationException`) se traducen a `BusinessException` (`ResponseCodeEnum.DUPLICATE_ENTITY` o el código de negocio del servicio) y fallos técnicos (`DataAccessException` / `R2dbcException`) a `TechnicalException` (`ResponseCodeEnum.DATABASE_ERROR`). El adaptador nunca devuelve ni importa `ResponseEntity`. |
| Cancelación de `Flux` | `StepVerifier` cancela tras consumir un subconjunto de filas (`thenCancel().verify()`); la suscripción termina limpiamente y el pool sigue atendiendo consultas posteriores sin agotar conexiones. |
| Transacción reactiva (rollback) | Operación multi-escritura envuelta en `TransactionalOperator`: si falla tras la primera escritura, el error se propaga y una consulta posterior verifica que ninguna escritura quedó persistida. Se verifica también el caso de commit cuando todas las escrituras tienen éxito. |

## 3. BlockHound

| Pieza | Contrato |
| --- | --- |
| Dependencia | `io.projectreactor.tools:blockhound:1.0.18.RELEASE` (`test`). |
| Surefire | `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>` (preserva el agente de JaCoCo). |
| Instalación | `BlockHoundSessionListener` (`LauncherSessionListener`) registrado en `META-INF/services/org.junit.platform.launcher.LauncherSessionListener`. |
| Excepciones | `TemplateBlockHoundIntegration`: **cero excepciones JDBC** y **cero comodines**. Cualquier permiso no JDBC solo si se demuestra necesario, por clase y método exactos y con justificación. |
| Prueba negativa | `BlockHoundJdbcDetectionTest` ejecuta una llamada JDBC real en un hilo no bloqueante (`Schedulers.parallel()`) y exige `BlockingOperationError`; además verifica que una consulta R2DBC pasa sin error bajo BlockHound. |

## 4. Regla ArchUnit (`ReactivePersistenceArchitectureRules`)

| Aspecto | Regla |
| --- | --- |
| Alcance | Código de producción (`ImportOption.Predefined.DO_NOT_INCLUDE_TESTS`). |
| Prohibido | `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (`JdbcTemplate`, `JdbcClient`, etc.) y cualquier clase con nombre simple `BlockingCalls`. |
| Exclusión fija | Configuración de Flyway: clases en paquete `..flyway..` o con nombre simple `ModuleSchemaMigrator`. |
| Exclusión transitoria (servicios en migración) | Sobrecarga `noJdbcOutsideFlyway(String... transitionalJdbcPackages)`: admite excluir el paquete de adaptadores JDBC durante la release de convivencia con `shoplab.persistence.mode=jdbc\|r2dbc` (ADR-0041). |
| Activación definitiva | Sobrecarga `noJdbcOutsideFlyway()` sin argumentos: cero exclusiones transitorias. Activa por defecto en `shoplab-service-template`; cada servicio cambia a esta sobrecarga al retirar JDBC. |
| Autoverificación | Pruebas con fixtures que demuestran fallo para cada uno de los cinco tipos prohibidos (`java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient`, `BlockingCalls`) y paso para Flyway (`..flyway..`, `ModuleSchemaMigrator`) y exclusión transitoria. |
