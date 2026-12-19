# Feature Specification: Pruebas de persistencia reactiva con Testcontainers, StepVerifier y reglas de arquitectura

**Feature Branch**: `feature/LAB-135-reactive-persistence-testing`

**Created**: 2026-12-19

**Status**: Draft

**Input**: User description: "LAB-135 (F9-03, epic LAB-132). Como desarrollador, quiero una base de pruebas común para la persistencia reactiva, para que cada migración demuestre con los mismos medios que no bloquea y que se comporta igual que con JDBC." Depende de LAB-134 (fusionada) y ADR-0041.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Base de integración reactiva común con Testcontainers y `@ServiceConnection` (Priority: P1)

Como desarrollador que crea un servicio nuevo o migra uno existente a R2DBC, quiero heredar una clase base de pruebas de integración con PostgreSQL (`pgvector/pgvector`) y `@ServiceConnection` para R2DBC y Flyway, para escribir pruebas contra base real sin repetir configuración ni duplicar contenedores.

**Why this priority**: Es la base sobre la que corren las pruebas de adaptadores, transacciones y observabilidad de persistencia; sin ella cada servicio repetiría el cableado de Testcontainers.

**Independent Test**: Ejecutar las pruebas de integración de la plantilla heredando de la clase base con Docker disponible y comprobar que Flyway migra el esquema del servicio, R2DBC resuelve tablas sin cualificar en `<esquema>,public`, no existe ningún bean `DataSource` y se reutiliza un único contenedor por JVM.

**Acceptance Scenarios**:

1. **Given** la plantilla con su base de pruebas reactiva, **When** arranca una prueba de integración que hereda de la clase base, **Then** Testcontainers usa `pgvector/pgvector:0.8.7-pg16` (verificado explícitamente contra la versión del compose) y cablea R2DBC y Flyway mediante `@ServiceConnection` en campo estático sobre `TestDatabase.instance()`.
2. **Given** una prueba que hereda de la clase base, **When** consulta la base por R2DBC sin cualificar el esquema, **Then** el `search_path` conserva `<esquema>,public` definido en `application.yml` y no se expone ningún bean `DataSource` al contexto de la aplicación.
3. **Given** una clase de prueba que cierra su contexto de Spring (p. ej. con `@DirtiesContext`) y otra prueba posterior en la misma JVM, **When** se ejecutan secuencialmente, **Then** reutilizan el contenedor único de `TestDatabase` sin levantar un segundo PostgreSQL ni detenerlo al cerrar el contexto.
4. **Given** las pruebas especializadas que sobrescriben URLs (base vacía para verificar orden Flyway/pool y base inaccesible para readiness), **When** corren en la misma suite, **Then** siguen funcionando sin romper el contenedor compartido.

---

### User Story 2 - Pruebas de referencia de adaptador con `StepVerifier` y rollback transaccional reactivo (Priority: P1)

Como desarrollador que escribe o migra un adaptador R2DBC, quiero ejemplos ejecutables y verificados en la plantilla que muestren cómo probar éxito, vacío, traducción de errores tipados, cancelación a mitad de un `Flux` y rollback de una transacción reactiva con varias escrituras, para aplicar exactamente el mismo contrato en cada servicio.

**Why this priority**: Establece el patrón verificable de comportamiento equivalente a JDBC (errores tipados, integridad transaccional y manejo de flujos reactivos) antes de migrar `eval`, `catalog`, `chat` y `retrieval`.

**Independent Test**: Ejecutar las pruebas de adaptador y transacción en `shoplab-service-template` con `./mvnw verify` y comprobar que pasan todos los casos con `StepVerifier` y que el rollback deja la tabla intacta.

**Acceptance Scenarios**:

1. **Given** el adaptador de referencia de pruebas sobre `service_entity`, **When** inserta y consulta registros existentes, **Then** `StepVerifier` verifica los elementos emitidos y la terminación completa sin bloqueos.
2. **Given** el mismo adaptador de referencia, **When** busca un identificador inexistente o una consulta sin filas, **Then** `StepVerifier` verifica un `Mono` o `Flux` vacío que completa sin error.
3. **Given** un fallo de persistencia (clave duplicada `SQLState 23505`, violación `NOT NULL` `SQLState 23502` o error SQL técnico), **When** el adaptador ejecuta la operación, **Then** traduce únicamente la clave duplicada (`23505` / `DuplicateKeyException`) a `BusinessException` (`DUPLICATE_ENTITY`) y el resto de fallos —incluidas otras `DataIntegrityViolationException` como `NOT NULL` y errores SQL técnicos— a `TechnicalException` (`DATABASE_ERROR`), sin devolver `ResponseEntity`; `StepVerifier` comprueba tipo y código de error.
4. **Given** varias filas en `service_entity`, **When** el consumidor cancela un `Flux` a mitad de la lectura (por ejemplo tras tomar los primeros elementos con `StepVerifier` con plazo acotado), **Then** se dispara la señal de cancelación sin completar el flujo (`doOnCancel` marcado, `doOnComplete` sin marcar) y repetir la cancelación más veces que `max-size` del pool devuelve `r2dbc.pool.acquired` a `0` sin colgar ni agotar conexiones.
5. **Given** una operación reactiva en transacción (`TransactionalOperator`) que realiza varias escrituras sobre `service_entity`, **When** ocurre un fallo después de haberse ejecutado realmente la primera escritura dentro de la transacción, **Then** el error se propaga y una consulta posterior verifica que ninguna escritura quedó persistida (rollback completo).

---

### User Story 3 - BlockHound activo en toda la suite sin excepciones JDBC (Priority: P1)

Como desarrollador que migra un servicio a R2DBC, quiero que BlockHound vigile toda la suite de pruebas de la plantilla sin ninguna excepción para JDBC y con una prueba negativa explícita, para tener la garantía automática de que ninguna llamada bloqueante JDBC llega al bucle de eventos.

**Why this priority**: Es la guardia de ejecución que demuestra que la persistencia reactiva realmente no bloquea hilos no bloqueantes.

**Independent Test**: Ejecutar `./mvnw verify` en `shoplab-service-template`: toda la suite pasa con BlockHound instalado por sesión JUnit, no existe ninguna excepción JDBC en su integración, y la prueba negativa demuestra que una llamada JDBC en un hilo no bloqueante provoca `BlockingOperationError`.

**Acceptance Scenarios**:

1. **Given** la suite de pruebas de la plantilla, **When** se ejecuta `./mvnw verify`, **Then** BlockHound se instala una vez al inicio de la sesión JUnit y vigila todas las pruebas, incluidas las de integración con Spring Boot y R2DBC.
2. **Given** la integración de BlockHound de la plantilla, **When** se comprueba mediante prueba automatizada qué registra sobre `BlockHound.Builder`, **Then** no registra ninguna excepción para JDBC ni comodines de paquete.
3. **Given** una llamada JDBC real (por ejemplo abrir conexión o ejecutar consulta con `DriverManager`) lanzada sobre un hilo no bloqueante (bucle de eventos / `Schedulers.parallel()`), **When** se ejecuta la prueba negativa con `StepVerifier`, **Then** falla con `BlockingOperationError`, demostrando que la detección está activa.
4. **Given** una consulta R2DBC ejecutada sobre la cadena reactiva, **When** corre bajo el mismo BlockHound activo, **Then** completa sin errores de bloqueo.

---

### User Story 4 - Regla ArchUnit contra JDBC y `BlockingCalls` fuera de Flyway (Priority: P2)

Como desarrollador que termina la migración de un servicio a R2DBC, quiero una regla ArchUnit reutilizable en la plantilla que prohíba `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` y `BlockingCalls` fuera de la configuración de Flyway —con soporte opcional para excluir el paquete JDBC mientras convivan ambos modos—, para impedir regresiones a código bloqueante en CI.

**Why this priority**: BlockHound detecta bloqueos solo en caminos ejecutados; ArchUnit impide que vuelvan a entrar dependencias JDBC o `BlockingCalls` en tiempo de compilación/verificación.

**Independent Test**: Ejecutar las pruebas de arquitectura de la plantilla: el código de producción pasa la regla sin exclusiones transitorias, y las pruebas parametrizadas con fixtures de violación demuestran que la regla falla para cada uso prohibido y permite la configuración de Flyway y la exclusión transitoria explícita.

**Acceptance Scenarios**:

1. **Given** el código de producción de la plantilla, **When** corre la regla ArchUnit sin exclusiones transitorias, **Then** pasa sin violaciones.
2. **Given** fixtures de prueba que usan `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` o una clase `BlockingCalls` fuera de la configuración de Flyway, **When** se evalúa la regla contra cada fixture, **Then** la regla falla con `AssertionError` en todos los casos.
3. **Given** un fixture ubicado en la configuración de Flyway (paquete `..flyway..` o clase `ModuleSchemaMigrator`), **When** usa `javax.sql.DataSource` o `java.sql.SQLException`, **Then** la regla lo permite.
4. **Given** un servicio en convivencia temporal (ADR-0041) que aísla sus adaptadores JDBC en un subpaquete dedicado (p. ej. `..jdbc..`) y pasa explícitamente sus paquetes/clases transitorias (incluyendo `DatabaseConfig` mientras exponga el `DataSource` de convivencia) a la fábrica de reglas, **When** evalúa la regla, **Then** tolera solo esas excepciones transitorias y protege el resto de adaptadores R2DBC; al retirar JDBC, la sobrecarga sin parámetros no admite ninguna exclusión transitoria e impide también que quede una clase `BlockingCalls` sobrante sin uso.

---

### Edge Cases

- `@ServiceConnection` reemplaza `PropertiesR2dbcConnectionDetails` en Spring Boot 4.x: si no se reenvían las entradas de `spring.r2dbc.properties.*` mediante un `ConnectionFactoryOptionsBuilderCustomizer`, se pierde `schema: ${SERVICE_SCHEMA:template},public` y las consultas sin cualificar el esquema fallan.
- Exponer `TestDatabase.instance()` como `@Bean @ServiceConnection` (incluso con `destroyMethod = ""`) hace que `TestcontainersLifecycleBeanPostProcessor` de Spring Boot cierre el contenedor compartido al destruirse un contexto (`@DirtiesContext` o al superar la caché de contextos); el contenedor debe declararse como campo `static final` anotado con `@ServiceConnection` en la clase base, sin registrarlo como bean `Startable`.
- En Spring Data R2DBC, `DataIntegrityViolationException` agrupa violaciones distintas (clave duplicada `23505`, `NOT NULL` `23502`, `CHECK` `23514`, clave foránea `23503`): mapear toda `DataIntegrityViolationException` a `DUPLICATE_ENTITY` clasifica mal errores técnicos o de esquema; la traducción debe discriminar por `DuplicateKeyException` / `SQLState 23505`.
- Evaluar una regla ArchUnit sobre un conjunto donde todas las clases quedan excluidas por el filtro `that()` (p. ej. fixtures de `..flyway..`, `ModuleSchemaMigrator` o paquetes transitorios) falla con `failed to check any classes` salvo que la regla declare `.allowEmptyShould(true)`.
- `@ServiceConnection` sin acotar tipos en un `PostgreSQLContainer` registra también `JdbcConnectionDetails` cuando `spring-boot-starter-jdbc` está en el classpath por Flyway; debe acotarse a `R2dbcConnectionDetails` y `FlywayConnectionDetails`.
- BlockHound en JDK 21 necesita `-XX:+AllowRedefinitionToAddDeleteMethods` en `maven-surefire-plugin`, preservando `@{argLine}` para no desactivar el agente de JaCoCo.
- El escaneo Trivy de CI exige mantener `scram-client` y `scram-common` en 3.3 (desviación documentada en LAB-134), y cualquier dependencia nueva de prueba no debe introducir vulnerabilidades HIGH/CRITICAL ni subir versiones ajenas.
- Las pruebas de Checkstyle y PMD en la plantilla incluyen `src/test`: todas las clases nuevas de prueba y fixtures deben cumplir longitud máxima de línea (121), llaves en bloques y cero imports o parámetros sin usar.
- La cancelación de suscripción en un `Flux` de R2DBC descarta filas en el driver sin detener la sentencia en PostgreSQL (ADR-0041); las pruebas de esta historia verifican el comportamiento reactivo del adaptador y la devolución de la conexión al pool, sin implementar `cancelRequest()` (alcance de LAB-137 y LAB-139).

## Clarifications

### Session 2026-12-19

Decisiones confirmadas por el coordinador a partir de la historia, ADR-0041 y el precedente de LAB-134:

- Q: ¿El adaptador de referencia para `StepVerifier` y rollback vive solo en `src/test` o en `src/main`? → A: Solo en `src/test`. LAB-134 no dejó código ficticio en `src/main` y así ningún servicio generado hereda código de ejemplo que deba borrar; la cobertura JaCoCo >= 80 % se mantiene sobre los módulos tocados.
- Q: ¿Qué convención de Flyway excluye la regla ArchUnit y cómo soporta servicios en migración? → A: Excluye la configuración de Flyway (convención `..flyway..` y `ModuleSchemaMigrator`) y admite un parámetro opcional para el paquete del adaptador JDBC transitorio (ADR-0041); al retirar JDBC queda sin excepciones transitorias.
- Q: ¿Se amplía ArchUnit para prohibir `ResponseEntity` en `..infrastructure.out..`? → A: No; se verifica en las pruebas del adaptador (error traducido a la excepción tipada, sin `ResponseEntity`).

## Requirements *(mandatory)*

### Functional Requirements

**Base de pruebas de integración (`shoplab-service-template`)**

- **FR-001**: La plantilla DEBE incluir `org.springframework.boot:spring-boot-testcontainers` y `org.testcontainers:testcontainers-r2dbc` en ámbito `test`, con las versiones del BOM de Spring Boot sin fijarlas a mano.
- **FR-002**: La plantilla DEBE proveer una clase base abstracta de pruebas de integración que reutilice el contenedor único de `TestDatabase` (`pgvector/pgvector:0.8.7-pg16`, misma versión que `compose.yaml` y `infra/docker-compose.yml`) declarado como campo `static final` con `@ServiceConnection` (sin registrarlo como bean `Startable` que Spring cierre al destruir un contexto), verificado mediante pruebas de imagen y de supervivencia tras cerrar un contexto (`@DirtiesContext`).
- **FR-003**: La clase base DEBE acotar `@ServiceConnection` a `R2dbcConnectionDetails` y `FlywayConnectionDetails`, y preservar las propiedades del driver declaradas en `spring.r2dbc.properties.*` (en particular `schema: ${SERVICE_SCHEMA:template},public`) mediante un `ConnectionFactoryOptionsBuilderCustomizer` en `@TestConfiguration`, sin exponer ningún bean `DataSource`.
- **FR-004**: Las pruebas de integración estándar de la plantilla (`ServiceSmokeTest`, `R2dbcPersistenceIntegrationTest`, `DatabaseHealthAndMetricsTest` y `DatabaseCorrelationTracingTest`) DEBEN heredar de la clase base; las pruebas con URLs personalizadas (`FlywayBeforePoolIntegrationTest` y `DatabaseUnavailableReadinessTest`) conservan `TestDatabase.register` con sus sobrescrituras.

**Patrones de prueba de adaptador y transacciones (`src/test`)**

- **FR-005**: La plantilla DEBE incluir pruebas de referencia en `src/test` con `StepVerifier` (con plazos acotados en `verify(Duration)`) sobre un adaptador R2DBC de prueba (sin añadir código ficticio en `src/main`) que cubran: (a) lectura/escritura con éxito; (b) consulta con resultado vacío (`Mono` y `Flux`); (c) traducción de fallos discriminada por `SQLState`: solo `DuplicateKeyException` / `SQLState 23505` a `BusinessException` (`DUPLICATE_ENTITY`), mientras otras `DataIntegrityViolationException` (como `NOT NULL`, `23502`) y fallos SQL técnicos se traducen a `TechnicalException` (`DATABASE_ERROR`), sin devolver ni depender de `ResponseEntity`; y (d) cancelación a mitad de un `Flux` comprobando `doOnCancel`/`!doOnComplete`, repitiendo por encima de `max-size` y verificando `r2dbc.pool.acquired == 0`.
- **FR-006**: La plantilla DEBE incluir una prueba de integración de transacción reactiva con `TransactionalOperator` que ejecute varias escrituras sobre `service_entity`, confirme que la primera escritura ocurrió dentro de la transacción antes del fallo (tanto con fallo inyectado tras la primera escritura como con clave duplicada en la segunda) y verifique mediante consulta posterior que la base queda sin cambios (rollback verificado), además del caso de confirmación (commit) cuando todas las escrituras tienen éxito.

**BlockHound**

- **FR-007**: La plantilla DEBE incorporar `io.projectreactor.tools:blockhound` (`1.0.18.RELEASE`, alineado con `eval`, `chat` y `retrieval`) y `org.junit.platform:junit-platform-launcher` (del BOM de Spring Boot, necesario para compilar `LauncherSessionListener`) en ámbito `test`, configurar `maven-surefire-plugin` con `@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods` e instalar BlockHound una vez por sesión JUnit mediante `LauncherSessionListener`.
- **FR-008**: La integración de BlockHound de la plantilla NO DEBE incluir ninguna excepción para JDBC ni comodines de paquete, verificado con una prueba automatizada sobre `TemplateBlockHoundIntegration`; cualquier permiso no JDBC solo se añade si una prueba real demuestra que es imprescindible, nombrando clase y método exactos con justificación explícita.
- **FR-009**: La plantilla DEBE incluir una prueba negativa que ejecute una llamada JDBC en un hilo no bloqueante y compruebe con `StepVerifier` que BlockHound la hace fallar con `BlockingOperationError`, junto con una comprobación positiva de que una consulta R2DBC reactiva pasa sin error bajo BlockHound.

**Regla ArchUnit**

- **FR-010**: La plantilla DEBE proveer una regla ArchUnit (con `.allowEmptyShould(true)`) que prohíba en código de producción cualquier dependencia a `java.sql..`, `javax.sql..`, `org.springframework.jdbc..` (incluidos `JdbcTemplate` y `JdbcClient`) y tanto las dependencias como la existencia de una clase `BlockingCalls`, excluyendo únicamente la configuración de Flyway (`..flyway..` y `ModuleSchemaMigrator`).
- **FR-011**: La regla ArchUnit DEBE ofrecer una sobrecarga parametrizada que acepte exclusiones transitorias de paquetes y clases concretas (para la convivencia de una release descrita en ADR-0041: subpaquete JDBC aislado como `..jdbc..`, `..blocking..` y `DatabaseConfig`) y una sobrecarga sin parámetros —activa en la plantilla— sin excepciones transitorias, que cada servicio adopta al terminar su migración.
- **FR-012**: La suite de arquitectura DEBE incluir pruebas de autoverificación con fixtures que demuestren que la regla falla para cada uno de los cinco tipos prohibidos (`java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` y `BlockingCalls`, incluida su existencia aislada), que permite la configuración de Flyway y la exclusión transitoria explícita, y que cada prueba permitida cuenta con un control negativo equivalente para evitar falsos positivos vacíos.

**Calidad, límites y documentación**

- **FR-013**: `./mvnw -B -ntp verify` DEBE pasar en local con Docker (pruebas, BlockHound, ArchUnit, Checkstyle, PMD y cobertura JaCoCo >= 80 % en los módulos tocados).
- **FR-014**: La historia NO DEBE modificar ningún servicio existente (`eval`, `catalog`, `chat`, `retrieval`), `shoplab-infra` ni `shoplab-contracts`, ni añadir código de negocio ficticio en `shoplab-service-template/src/main`, ni ampliar ArchUnit con reglas fuera de lo pedido.
- **FR-015**: El `README.md` de `shoplab-service-template` y la guía `docs/fases/F5-creacion-de-servicios-desde-plantilla.md` de `shoplab-helpdesk` DEBEN documentar la clase base de pruebas con `@ServiceConnection`, los patrones de `StepVerifier` y rollback, BlockHound sin excepciones JDBC y la activación de la regla ArchUnit por servicio.

### Key Entities

No hay entidades de negocio nuevas ni cambios de esquema. Las pruebas de referencia reutilizan la tabla existente `template.service_entity` de `V1__initial_schema.sql`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: El 100 % de los criterios de aceptación de LAB-135 queda respaldado por al menos una prueba automatizada en `./mvnw verify` con Docker.
- **SC-002**: Todas las pruebas de integración estándar de la plantilla arrancan contra un único contenedor `pgvector/pgvector:0.8.7-pg16` mediante `@ServiceConnection` sin duplicar configuración ni contenedores.
- **SC-003**: Cualquier llamada JDBC en un hilo no bloqueante falla automáticamente en la suite (`BlockingOperationError`) y cualquier importación de `java.sql`, `javax.sql`, `JdbcTemplate`, `JdbcClient` o `BlockingCalls` fuera de Flyway rompe la prueba ArchUnit en CI.
- **SC-004**: La cobertura de líneas JaCoCo de los módulos tocados se mantiene >= 80 %, sin violaciones de Checkstyle, PMD ni hallazgos HIGH/CRITICAL de Trivy.
- **SC-005**: Migrar cada servicio posterior (`eval`, `catalog`, `chat`, `retrieval` en LAB-136 a LAB-140) puede copiar la base de pruebas y la regla ArchUnit sin rediseñar contratos de prueba ni excepciones.

## Assumptions

- LAB-134 está fusionada en `shoplab-service-template`, `shoplab-infra` y `shoplab-helpdesk`, y dejó `TestDatabase`, la configuración R2DBC/Flyway y la fijación `scram` 3.3 en la plantilla.
- La infraestructura técnica de pruebas se distribuye como código fuente en `shoplab-service-template` (no como librería Maven compartida), según el principio 4 de `docs/fases/F5-creacion-de-servicios-desde-plantilla.md`.
- `shoplab-service-template` no tiene adaptador JDBC legado; por eso activa la regla ArchUnit sin exclusiones transitorias desde el primer día.
- Los servicios `eval`, `catalog`, `chat` y `retrieval` adoptarán esta base y añadirán la desviación `scram` 3.3 en sus propias historias de migración (LAB-136 a LAB-140); están fuera de alcance aquí.
- No se modifican servicios desplegados ni `shoplab-infra`; la comprobación de entorno al cierre de implementación consiste en confirmar `make up` funcionando sin pasadas extra.
