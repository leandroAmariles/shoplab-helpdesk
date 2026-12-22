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

- **Hallazgo crítico (bytecode y prueba empírica de `TestcontainersLifecycleBeanPostProcessor` en Boot 4.1.2)**:
  - `TestcontainersLifecycleBeanPostProcessor.postProcessBeforeDestruction` cierra todo bean `Startable` salvo que
    `isDestroyedByFramework` sea verdadero, y ese método devuelve `!"".equals(destroyMethodName)`. Por tanto,
    `@Bean(destroyMethod = "")` **NO impide** que Spring Boot cierre el contenedor compartido cuando un contexto se
    destruye (por ejemplo con `@DirtiesContext` o al superar la caché de contextos de Spring Test).
- **Decisión (alternativa verificada empíricamente en Boot 4.1.2)**:
  - `TestDatabase` conserva el contenedor singleton `pgvector/pgvector:0.8.7-pg16` (misma versión exacta que
    `shoplab-service-template/compose.yaml` y `shoplab-helpdesk/infra/docker-compose.yml`).
  - `ReactivePersistenceIntegrationTestBase` (`abstract`, `@SpringBootTest`, `@Import(TestDatabaseConfiguration.class)`)
    declara el contenedor como campo estático sin registrarlo como bean `Startable`:
    ```java
    @ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})
    static final PostgreSQLContainer POSTGRES = TestDatabase.instance();
    ```
  - `TestDatabaseConfiguration` (`@TestConfiguration(proxyBeanMethods = false)`) declara únicamente el bean
    `ConnectionFactoryOptionsBuilderCustomizer` (D-2).
  - Ryuk limpia el contenedor al terminar la JVM; cerrar un contexto con `@DirtiesContext` no detiene `POSTGRES`.
- **Verificación explícita (US1-1 y US1-3)**:
  - Una prueba dedicada (`SharedContainerSurvivalIntegrationTest`) valida que `TestDatabase.instance().getDockerImageName()`
    coincide con `pgvector/pgvector:0.8.7-pg16`, cierra el contexto con `@DirtiesContext(methodMode = MethodMode.AFTER_METHOD)`
    en el primer método (`@Order(1)`) y verifica en el segundo (`@Order(2)`) que el mismo contenedor (`getContainerId()`)
    sigue corriendo y atiende consultas en el contexto nuevo.
- **Herencia**: las pruebas estándar (`ServiceSmokeTest`, `R2dbcPersistenceIntegrationTest`,
  `DatabaseHealthAndMetricsTest` y `DatabaseCorrelationTracingTest`) heredan de `ReactivePersistenceIntegrationTestBase`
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
- **Traducción de errores (discriminada por `SQLState`)**:
  - En Spring Data R2DBC, `DataIntegrityViolationException` incluye violaciones `NOT NULL` (`23502`), `CHECK` (`23514`)
    y claves foráneas (`23503`), no solo clave duplicada (`23505`). Mapear toda `DataIntegrityViolationException` a
    `DUPLICATE_ENTITY` clasificaría mal una violación `NOT NULL`.
  - Regla del adaptador: traducir a `BusinessException(ResponseCodeEnum.DUPLICATE_ENTITY, cause)` **solo** si el error es
    `DuplicateKeyException` o si algún `R2dbcException` de la cadena de causas tiene `SQLState` `"23505"`. Cualquier otra
    `DataIntegrityViolationException` (p. ej. `NOT NULL` -> `23502`), `DataAccessException` o `R2dbcException` se traduce
    a `TechnicalException(ResponseCodeEnum.DATABASE_ERROR, cause)`. El adaptador no importa ni construye `ResponseEntity`.
  - Para probar el error SQL técnico además de `NOT NULL` (`insert` con `name = null`), el adaptador de referencia expone
    un método específico que ejecuta una consulta sobre una relación inexistente (`SELECT 1 FROM missing_relation`)
    pasando por el mismo traductor central de errores (`translateError`), asegurando que ambos fallos acaban en
    `TechnicalException(ResponseCodeEnum.DATABASE_ERROR)`.
- **Cancelación de `Flux`**: usar siempre plazos en `StepVerifier` (`verify(Duration.ofSeconds(10))`), marcar
  `doOnCancel` (`true`) y `doOnComplete` (`false`) con `AtomicBoolean` para demostrar cancelación real a mitad del flujo,
  repetir la cancelación más veces que `max-size` del pool (p. ej. 15 iteraciones con `max-size = 10`) y verificar con
  Awaitility que el indicador Micrometer `r2dbc.pool.acquired` vuelve a `0` antes de una consulta final. No implementa
  `PostgresqlConnection.cancelRequest()` (ADR-0041 lo reserva a LAB-137 y LAB-139).
- **Rollback reactivo**: `insertAllAtomically(List<ServiceEntityRow> rows, Supplier<Mono<Void>> afterFirstWrite)` dentro
  de `TransactionalOperator.transactional(...)`. Tras completar el primer `INSERT` —verificado con un contador atómico o
  lectura visible dentro de la misma transacción—, invoca `afterFirstWrite` (fallo simulado) o ejecuta el segundo
  `INSERT` (variante de clave duplicada), garantizando que la primera escritura ocurrió efectivamente dentro de la
  transacción antes del fallo. Cada prueba aísla sus filas por un valor único de `status` / prefijo de `id` (porque
  `R2dbcPersistenceIntegrationTest` deja `r2dbc-check`/`ACTIVE` en el contenedor compartido).

## D-5. BlockHound en la plantilla sin excepciones JDBC

- **Hallazgo**: `shoplab-service-template` todavía no tiene BlockHound; `shoplab-eval-service`, `shoplab-chat-service`
  y `shoplab-retrieval-service` usan `io.projectreactor.tools:blockhound` versión `1.0.18.RELEASE` y
  `org.junit.platform:junit-platform-launcher` (ámbito `test`, versión gestionada por el BOM; indispensable para compilar
  `LauncherSessionListener` y `LauncherSession`) con
  `META-INF/services/org.junit.platform.launcher.LauncherSessionListener` y `maven-surefire-plugin` con
  `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>`.
- **Decisión**: adoptar exactamente ese mecanismo y la versión `1.0.18.RELEASE` (coherente con los otros servicios, sin
  subir versiones innecesarias), incluyendo `junit-platform-launcher` en `test`.
- **Cero excepciones JDBC (verificado con prueba propia)**: `TemplateBlockHoundIntegration` queda vacío (cero
  `allowBlockingCallsInside`). No lleva el permiso de `kotlin-reflect` (la plantilla no tiene `openai-java`) ni ningún
  permiso JDBC. Una prueba unitaria comprueba sobre un `BlockHound.Builder` simulado que `applyTo` no registra ningún
  permiso (cero JDBC y cero comodines). Si en el futuro apareciera un bloqueo puntual ajeno a JDBC de infraestructura,
  solo se permite nombrando clase y método exactos con justificación documentada.
- **Hallazgo de la implementación (CI en Linux)**: la premisa «`TemplateBlockHoundIntegration` queda vacío» no se
  sostiene en Linux. En Windows la suite pasaba entera, pero la CI falló con `BlockingOperationError: Blocking call!
  java.io.FileInputStream#readBytes`: el JDK lee `/dev/urandom` (`NativePRNG`) cuando alguien pide bytes seguros en un hilo
  del bucle de eventos, y lo hacen (1) el cliente SCRAM de `r2dbc-postgresql` al autenticar una conexión nueva
  (`ScramFunctions.nonce`) y (2) `CorrelationFilter.filter` de la propia plantilla con `UUID.randomUUID()` en cada petición.
  Se resolvió como prevé esta misma decisión (permiso no JDBC, por clase y método exactos, documentado): un único permiso,
  `sun.security.provider.NativePRNG$RandomIO#implNextBytes`, que es la lectura del JDK y no cubre a ningún llamante
  concreto. Sigue sin haber permisos JDBC ni comodines, y `BlockHoundJdbcDetectionTest` lo comprueba. Se descartó cambiar
  `CorrelationFilter` (`src/main`) en esta historia; queda como observación para quien decida si el identificador de
  correlación necesita un generador sin lectura del sistema operativo.
- **Prueba negativa**: `BlockHoundJdbcDetectionTest` ejecuta una llamada JDBC real (`DriverManager.getConnection(...)`
  contra `TestDatabase.instance()`) dentro de `Mono.fromCallable(...).subscribeOn(Schedulers.parallel())` y verifica con
  `StepVerifier` (`verify(Duration.ofSeconds(10))`) que falla con `BlockingOperationError` en la cadena de causas.
  Acompaña un caso positivo que ejecuta una consulta R2DBC por `DatabaseClient` y completa sin errores de bloqueo.

## D-6. Regla ArchUnit contra JDBC y `BlockingCalls` fuera de Flyway

- **Hallazgo en los servicios reales (`eval`, `chat`, `retrieval`)**:
  - `ModuleSchemaMigrator` vive en `..shared.infrastructure.out.database` y usa `javax.sql.DataSource` y
    `java.sql.SQLException`.
  - `DatabaseConfig` vive en `..shared.config` y declara el `DataSource` mientras convivan los modos `jdbc` y `r2dbc`.
  - Los adaptadores JDBC actuales viven en `..infrastructure.out.persistence` (el mismo paquete donde entrarán los
    adaptadores R2DBC): excluir `..infrastructure.out.persistence..` entero escondería regresiones JDBC dentro de los
    adaptadores R2DBC nuevos.
  - `shoplab-retrieval-service` añade dos casos que no cubre solo el patrón `..jdbc..`: `BlockingCalls` se usa desde `SpringAiEmbeddingAdapter` (un adaptador de embeddings, no de persistencia) y `spring-jdbc` desde `ChunkFilterSql`. Es un asunto de LAB-139: ese servicio decide allí si los aísla en `..jdbc..`/`..blocking..` o los retira antes de activar `noJdbcOutsideFlyway()`; LAB-135 no los toca.
- **Decisión confirmada por el coordinador y alineada con los servicios reales**:
  - `ReactivePersistenceArchitectureRules` compone dos comprobaciones (`CompositeArchRule`, ambas con
    `.allowEmptyShould(true)` para que evaluar conjuntos vacíos tras filtrar exclusiones no falle con
    `failed to check any classes`):
    1. Ninguna clase de producción fuera de Flyway (`..flyway..` o nombre simple `ModuleSchemaMigrator`) ni de las
       exclusiones transitorias depende de `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (cubre
       `JdbcTemplate`, `JdbcClient` y el resto de Spring JDBC) ni de ninguna clase con nombre simple `BlockingCalls`.
    2. Ninguna clase de producción fuera de las exclusiones transitorias tiene nombre simple `BlockingCalls` (impide que
       quede una clase `BlockingCalls` sobrante sin uso tras retirar JDBC, ADR-0041).
  - Sobrecargas:
    - `noJdbcOutsideFlyway()` (sin parámetros): cero exclusiones transitorias; activa por defecto en la plantilla y en
      cada servicio al terminar su migración.
    - `noJdbcOutsideFlyway(List<String> transitionalPackages, List<String> transitionalClassSimpleNames)` (o equivalente
      con paquetes + nombres simples de clase): durante la release de convivencia (`shoplab.persistence.mode=jdbc|r2dbc`),
      cada servicio mueve sus adaptadores JDBC heredados a un subpaquete aislado (p. ej. `..persistence.jdbc..`), incluye
      `..blocking..` y pasa `DatabaseConfig` como clase transitoria, manteniendo protegidos los nuevos adaptadores R2DBC
      en `..persistence..`. Al retirar JDBC cambia a `noJdbcOutsideFlyway()`.
  - No se amplía ArchUnit para `ResponseEntity` en `..infrastructure.out..` (confirmado por el coordinador: queda
    verificado en las pruebas del adaptador).
- **Autoverificación con fixtures**: `ReactivePersistenceArchitectureTest` comprueba la regla contra producción
  (`DO_NOT_INCLUDE_TESTS`) y mediante pruebas contra fixtures bajo `com.shoplab.template.architecture.violations` demuestra:
  - Falla con `AssertionError` para los seis casos prohibidos: `UsesJavaSql`, `UsesJavaxSql`, `UsesJdbcTemplate`,
    `UsesJdbcClient`, `UsesBlockingCalls` y la propia existencia aislada de `BlockingCalls`.
  - Pasa para `flyway/AllowedFlywayConfig`, `ModuleSchemaMigrator`, `transitional/LegacyJdbcAdapter` y
    `transitional/DatabaseConfig` (cuando se pasan las exclusiones transitorias), emparejando cada caso permitido con su
    control negativo equivalente (p. ej. `LegacyJdbcAdapter` y `DatabaseConfig` fallan bajo `noJdbcOutsideFlyway()`, y
    `UsesJavaxSql` falla fuera de `..flyway..`/`ModuleSchemaMigrator`) para evitar pruebas vacías.

## D-7. Cobertura JaCoCo, Checkstyle y PMD

- `shoplab-service-template/pom.xml` ejecuta JaCoCo (`>= 80 %` en líneas sobre `src/main`), Checkstyle (incluye
  `src/test`: máximo 121 caracteres, `NeedBraces`, `UnusedImports`) y PMD (incluye `src/test`: `UnnecessaryImport`,
  `UnusedFormalParameter`) en `./mvnw verify`.
- Como LAB-135 no añade código ficticio en `src/main`, la cobertura de producción de la plantilla (95,7 % tras LAB-134)
  debe mantenerse intacta (`>= 80 %`). El cumplimiento de Checkstyle y PMD sobre los fixtures de ArchUnit en `violations/`
  se verificará de forma efectiva durante la implementación con `./mvnw -B -ntp verify` (no se da por probado desde la
  spec).

## D-8. Qué no se hace

- No se tocan `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service` ni `shoplab-retrieval-service`
  (adoptarán esta base en LAB-136 a LAB-140).
- No se crea un módulo/artefacto Maven compartido para la base de pruebas (principio 4 de `F5`).
- No se toca `shoplab-infra`, `shoplab-ci` ni `shoplab-contracts`.
- No se implementa `PostgresqlConnection.cancelRequest()` (LAB-137 y LAB-139) ni se amplía ArchUnit con reglas ajenas.
