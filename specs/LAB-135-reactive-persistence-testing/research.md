# Research: LAB-135

Comprobado el 2026-12-19 contra `origin/main` de `shoplab-service-template` (`e089c4b`, Spring Boot 4.1.2 tras LAB-134),
`origin/main` de `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service` y `shoplab-retrieval-service`,
y los JAR de Spring Boot 4.1.2 (`spring-boot-r2dbc`, `spring-boot-flyway`, `spring-boot-jdbc`,
`spring-boot-transaction`) y Testcontainers 2.0.5 (`testcontainers-postgresql`, `testcontainers-bom`).

## D-1. `@ServiceConnection` para R2DBC y Flyway en Spring Boot 4.1.2

- **Hallazgo (bytecode de `spring-boot-r2dbc` 4.1.2, `spring-boot-flyway` 4.1.2 y `spring-boot-jdbc` 4.1.2)**:
  - `spring-boot-r2dbc` registra `PostgresR2dbcContainerConnectionDetailsFactory` (`R2dbcConnectionDetails`), que invoca
    `org.testcontainers.postgresql.PostgreSQLR2DBCDatabaseContainer.getOptions(PostgreSQLContainer)`.
  - `PostgreSQLR2DBCDatabaseContainer` implementa `org.testcontainers.r2dbc.R2DBCDatabaseContainer`, por lo que hace
    falta `org.testcontainers:testcontainers-r2dbc` en el classpath de pruebas además de `testcontainers-postgresql`.
  - `spring-boot-flyway` registra `FlywayContainerConnectionDetailsFactory` (`FlywayConnectionDetails`).
  - `spring-boot-jdbc` registra `JdbcContainerConnectionDetailsFactory` (`JdbcConnectionDetails`). Aunque
    `DataSourceAutoConfiguration` se retira por `@ConditionalOnMissingBean(type = "io.r2dbc.spi.ConnectionFactory")`,
    acotar `@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})` deja explícito
    que solo R2DBC y Flyway reciben conexión.
- **Dependencias nuevas (ámbito `test`, versiones del BOM de Spring Boot 4.1.2)**:
  - `org.springframework.boot:spring-boot-testcontainers` (4.1.2 en el BOM)
  - `org.testcontainers:testcontainers-r2dbc` (2.0.5 en el `testcontainers-bom` gestionado por Boot 4.1.2)
- **Desviación `scram` 3.3 (LAB-134)**: ya está fijada en `shoplab-service-template/pom.xml` (`CVE-2026-53712`). Sigue
  aplicando a cualquier servicio (`eval`, `catalog`, `chat`, `retrieval`) que añada `r2dbc-postgresql` en LAB-136 a
  LAB-140.

## D-2. Preservación de `spring.r2dbc.properties.schema` (`search_path`) con `@ServiceConnection`

- **Hallazgo crítico (bytecode de `R2dbcAutoConfiguration$PropertiesR2dbcConnectionDetails` y `ConnectionFactoryConfigurations`)**:
  - Sin `@ServiceConnection`, `PropertiesR2dbcConnectionDetails` (`@ConditionalOnMissingBean(R2dbcConnectionDetails.class)`)
    copia `R2dbcProperties.getProperties()` (donde vive `spring.r2dbc.properties.schema: ${SERVICE_SCHEMA:template},public`)
    al `ConnectionFactoryOptions.Builder`.
  - Con `@ServiceConnection`, `PostgresR2dbcContainerConnectionDetailsFactory` registra un `R2dbcConnectionDetails` que
    **solo** aporta `driver=postgresql`, `host`, `port`, `database`, `user` y `password`, y desactiva
    `PropertiesR2dbcConnectionDetails`. `ConnectionFactoryConfigurations` aplica los beans
    `ConnectionFactoryOptionsBuilderCustomizer`, pero no vuelve a leer `R2dbcProperties.getProperties()`.
  - Sin un customizer, se pierde `search_path` (`template,public`) y las consultas a tablas sin cualificar el esquema
    fallan.
- **Decisión**: declarar en `TestDatabaseConfiguration` un bean `ConnectionFactoryOptionsBuilderCustomizer` que copie
  todas las entradas de `R2dbcProperties.getProperties()` al `ConnectionFactoryOptions.Builder`. Así cualquier servicio
  que adopte la clase base conserva su `spring.r2dbc.properties.schema` sin hardcodear ningún nombre de esquema.
- **Verificado también**: `PooledConnectionFactoryConfiguration` lee `R2dbcProperties.getPool()` directamente (no de
  `R2dbcConnectionDetails`), por lo que las cotas del pool de `application.yml` siguen intactas bajo `@ServiceConnection`.

## D-3. Contenedor único sin duplicar `TestDatabase` ni cerrarlo entre contextos

- **Decisión**: `TestDatabase` ya gestiona el contenedor singleton `pgvector/pgvector:0.8.7-pg16` (misma versión exacta
  que `shoplab-service-template/compose.yaml` y `shoplab-helpdesk/infra/docker-compose.yml`).
- **Ciclo de vida**: `TestDatabaseConfiguration` (`@TestConfiguration(proxyBeanMethods = false)`) expone:
  ```java
  @Bean(destroyMethod = "")
  @ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})
  PostgreSQLContainer postgresContainer() {
      return TestDatabase.instance();
  }
  ```
  `destroyMethod = ""` impide que Spring cierre el contenedor compartido al terminar un contexto de prueba con
  propiedades distintas (por ejemplo `DatabaseHealthAndMetricsTest` o `DatabaseCorrelationTracingTest`); Ryuk lo limpia
  al acabar la JVM.
- **Herencia**: `ReactivePersistenceIntegrationTestBase` es una clase abstracta anotada con `@SpringBootTest` e
  `@Import(TestDatabaseConfiguration.class)`. Las pruebas estándar (`ServiceSmokeTest`,
  `R2dbcPersistenceIntegrationTest`, `DatabaseHealthAndMetricsTest` y `DatabaseCorrelationTracingTest`) heredan de ella
  y eliminan su `@DynamicPropertySource`. `FlywayBeforePoolIntegrationTest` (base vacía ad hoc) y
  `DatabaseUnavailableReadinessTest` (puerto R2DBC cerrado) conservan `TestDatabase.register` con sus sobrescrituras.
- **Nota sobre `@TestConfiguration` anidada**: `DatabaseCorrelationTracingTest` declara una `@TestConfiguration` estática
  interna (`Probe`); al migrarla a `extends ReactivePersistenceIntegrationTestBase`, comprobar que el `RouterFunction` y
  el `InMemorySpanExporter` siguen registrándose correctamente.

## D-4. Adaptador de referencia y rollback transaccional solo en `src/test`

- **Decisión confirmada por el coordinador**: mantener `shoplab-service-template/src/main` libre de entidades o
  adaptadores ficticios (precedente de LAB-134), para que un servicio generado no herede código de ejemplo que deba
  borrar.
- **Diseño**: un adaptador de referencia en `src/test` (`ReferenceServiceEntityAdapter`) que opera sobre la tabla real
  `service_entity` (`V1__initial_schema.sql`) usando `DatabaseClient` y `TransactionalOperator` (autoconfigurado por
  `R2dbcTransactionManagerAutoConfiguration` y `TransactionAutoConfiguration`, verificado en los JAR de Boot 4.1.2).
- **Traducción de errores**: captura `DuplicateKeyException` / `DataIntegrityViolationException` ->
  `BusinessException(ResponseCodeEnum.DUPLICATE_ENTITY, cause)` y otros `DataAccessException` / `R2dbcException` ->
  `TechnicalException(ResponseCodeEnum.DATABASE_ERROR, cause)`. No importa ni construye `ResponseEntity`.
- **Cancelación de `Flux`**: `StepVerifier.create(adapter.findAllByStatus(...)).expectNextCount(2).thenCancel().verify()`
  seguido de una consulta nueva que confirma que el pool sigue sano y devuelve conexiones. No implementa
  `PostgresqlConnection.cancelRequest()` (ADR-0041 lo reserva a LAB-137 y LAB-139).
- **Rollback reactivo**: `TransactionalOperator.transactional(...)` (por defecto según ADR-0041) ejecutando dos
  inserciones en `service_entity` y fallando tras la primera (tanto por excepción de negocio simulada como por error de
  clave duplicada en la segunda escritura); consulta posterior con `StepVerifier` confirmando 0 filas nuevas.

## D-5. BlockHound en la plantilla sin excepciones JDBC

- **Hallazgo**: `shoplab-service-template` todavía no tiene BlockHound; `shoplab-eval-service`, `shoplab-chat-service`
  y `shoplab-retrieval-service` usan `io.projectreactor.tools:blockhound` versión `1.0.18.RELEASE` con
  `LauncherSessionListener` (`META-INF/services/org.junit.platform.launcher.LauncherSessionListener`) y
  `maven-surefire-plugin` con `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>`.
- **Decisión**: adoptar exactamente ese mecanismo y la versión `1.0.18.RELEASE` (coherente con los otros servicios, sin
  subir versiones innecesarias).
- **Cero excepciones JDBC**: `TemplateBlockHoundIntegration` empieza vacío (cero `allowBlockingCallsInside`). No lleva
  el permiso de `kotlin-reflect` (la plantilla no tiene `openai-java`) ni ningún permiso JDBC. Si durante la
  implementación `./mvnw verify` destapa algún bloqueo puntual ajeno a JDBC del propio Spring/OpenTelemetry/Logstash,
  solo se permite nombrando clase y método exactos con justificación documentada — nunca JDBC ni comodines.
- **Prueba negativa**: `BlockHoundJdbcDetectionTest` ejecuta una llamada JDBC real (`DriverManager.getConnection(...)`
  contra `TestDatabase.instance()`) dentro de `Mono.fromCallable(...).subscribeOn(Schedulers.parallel())` y verifica con
  `StepVerifier` que falla con `BlockingOperationError` (buscando en la cadena de causas). Acompaña un caso positivo que
  ejecuta una consulta R2DBC por `DatabaseClient` y completa sin errores de bloqueo.

## D-6. Regla ArchUnit contra JDBC y `BlockingCalls` fuera de Flyway

- **Hallazgo**: en `shoplab-service-template` Flyway corre por autoconfiguración sin clase Java propia; en `eval`,
  `chat` y `retrieval`, `ModuleSchemaMigrator` vive en `..shared.infrastructure.out.database` y usa `javax.sql.DataSource`
  y `java.sql.SQLException`.
- **Decisión confirmada por el coordinador**:
  - `ReactivePersistenceArchitectureRules` ofrece:
    - `noJdbcOutsideFlyway()` (sin parámetros): prohíbe en código de producción cualquier dependencia a `java.sql..`,
      `javax.sql..`, `org.springframework.jdbc..` (cubre `JdbcTemplate`, `JdbcClient` y el resto de Spring JDBC) y
      cualquier clase cuyo nombre simple sea `BlockingCalls` (independiente del paquete del servicio). Excluye
      únicamente las clases en `..flyway..` y las clases con nombre simple `ModuleSchemaMigrator`.
    - `noJdbcOutsideFlyway(String... transitionalJdbcPackages)`: misma regla añadiendo exclusión temporal explícita
      para los paquetes de adaptadores JDBC durante la release de convivencia con `shoplab.persistence.mode=jdbc|r2dbc`
      (ADR-0041). Al retirar JDBC, el servicio cambia a la sobrecarga sin parámetros.
  - No se amplía ArchUnit para `ResponseEntity` en `..infrastructure.out..` (confirmado por el coordinador: queda
    verificado en las pruebas del adaptador).
- **Autoverificación con fixtures**: siguiendo el patrón de `shoplab-eval-service/ReactiveArchitectureTests`,
  `ReactivePersistenceArchitectureTest` comprueba la regla contra producción (`DO_NOT_INCLUDE_TESTS`) y mediante pruebas
  parametrizadas contra fixtures bajo `com.shoplab.template.architecture.violations` demuestra:
  - Falla con `AssertionError` para cinco fixtures distintos: `UsesJavaSql`, `UsesJavaxSql`, `UsesJdbcTemplate`,
    `UsesJdbcClient` y `UsesBlockingCalls`.
  - Pasa para `flyway/AllowedFlywayConfig`, `ModuleSchemaMigrator` y `transitional/LegacyJdbcAdapter` (cuando se pasa
    `..transitional..` a la sobrecarga parametrizada, y falla cuando se evalúa sin exclusiones transitorias).

## D-7. Cobertura JaCoCo, Checkstyle y PMD

- `shoplab-service-template/pom.xml` ejecuta JaCoCo (`>= 80 %` en líneas sobre `src/main`), Checkstyle (incluye
  `src/test`: máximo 121 caracteres, `NeedBraces`, `UnusedImports`) y PMD (incluye `src/test`: `UnnecessaryImport`,
  `UnusedFormalParameter`) en `./mvnw verify`.
- Como LAB-135 no añade código ficticio en `src/main`, la cobertura de producción de la plantilla (95,7 % tras LAB-134)
  debe mantenerse intacta (`>= 80 %`) y todas las clases nuevas en `src/test` deben pasar Checkstyle y PMD sin
  advertencias.

## D-8. Qué no se hace

- No se tocan `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service` ni `shoplab-retrieval-service`
  (adoptarán esta base en LAB-136 a LAB-140).
- No se crea un módulo/artefacto Maven compartido para la base de pruebas (principio 4 de `F5`).
- No se toca `shoplab-infra`, `shoplab-ci` ni `shoplab-contracts`.
- No se implementa `PostgresqlConnection.cancelRequest()` (LAB-137 y LAB-139) ni se amplía ArchUnit con reglas ajenas.
