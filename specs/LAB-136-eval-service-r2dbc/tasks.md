# Tasks: `eval-service` lee y guarda el historial de evaluación con R2DBC

**Input**: Design documents from `/specs/LAB-136-eval-service-r2dbc/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/migration-pattern.md](contracts/migration-pattern.md), [quickstart.md](quickstart.md)

**Tests**: obligatorias (principio IV de la constitución): cada comportamiento se escribe con su prueba antes del cambio
(la prueba falla, después se implementa). La única excepción es la configuración que el contexto necesita para arrancar
(T005): sus pruebas son la suite actual y las de la Fase 6.

**Organization**: agrupadas por repositorio, en orden de merge. La etiqueta `[US#]` indica la historia de usuario de la
spec. Cada ruta empieza por el nombre del repositorio; son carpetas hermanas (`C:\Users\Leandro\IdeaProjects\<repo>`).
Trabajar siempre desde un worktree nuevo de `origin/main` de cada repositorio, sin cambiar la rama del checkout local.
`validation.md` es `shoplab-helpdesk/specs/LAB-136-eval-service-r2dbc/validation.md`.

**Sin `requests.http`**: ninguna tarea añade ni modifica endpoints HTTP.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).

**Orden de merge**: 0) `shoplab-helpdesk` (esta spec, PR propio) → 1) `shoplab-infra` → 2) `shoplab-eval-service`
(después su PR de release) → 3) `shoplab-helpdesk` (implementación). El 1 va antes del 2 porque el job de despliegue sube
la imagen de `dev` al publicar la release (ADR-0041, punto 2). Ningún PR se fusiona sin permiso del usuario.

**Entornos**: `make up` levanta el clúster de `dev` (k3s; `eval-service` en `jdbc`) y es la comprobación de entorno;
`make up-all` levanta el sistema completo con Docker Compose (LAB-110; `eval-service` en `r2dbc`).

---

## Phase 1: `shoplab-infra` — fijar `jdbc` en `dev` (merge 1) [US5]

**Goal**: que `dev` arranque con JDBC cuando llegue la imagen nueva; activar `r2dbc` será un solo commit (LAB-142).

- [ ] T001 [US5] En un worktree de `shoplab-infra`, rama `chore/LAB-136-eval-service-persistence-jdbc`: añadir `SHOPLAB_PERSISTENCE_MODE=jdbc` a los `literals` de `eval-service-config` en `shoplab-infra/apps/eval-service/base/kustomization.yaml`, con un comentario que cite ADR-0041 y LAB-142. No tocar `POSTGRES_URL`, `R2DBC_URL`, `POSTGRES_USER` ni nada más.
- [ ] T002 [US5] Comprobar con `kustomize build shoplab-infra/apps/eval-service/overlays/dev` contra el de `origin/main`: la única diferencia es el literal nuevo (y el nombre generado del `ConfigMap`). Anotar la salida y que el `Deployment` de `eval-service` se reiniciará con `maxSurge: 0` en `validation.md`.
- [ ] T003 [US5] Con permiso del usuario, abrir el PR de `shoplab-infra` con título `chore(dev): [LAB-136] keep eval-service on jdbc until r2dbc is activated`; verificar la CI y, tras fusionarlo, comprobar que `eval-service` vuelve a estar sano en `dev`. **Bloquea la fusión del PR de release de `shoplab-eval-service`.**

---

## Phase 2: `shoplab-eval-service` — preparación (merge 2)

**Orden obligatorio**: en cuanto Spring Boot ve un `ConnectionFactory` deja de autoconfigurar el `DataSource`; por eso las dependencias R2DBC y la declaración explícita del `DataSource` entran en **el mismo paso** (T005) y no se ejecuta ninguna prueba `@SpringBootTest` entre los dos.

- [ ] T004 En un worktree de `shoplab-eval-service`, rama `feature/LAB-136-eval-service-r2dbc` desde `origin/main`: ejecutar `GITHUB_TOKEN=... ./mvnw -B -ntp -s .mvn/ci-settings.xml verify` sin cambios y anotar pruebas y cobertura de línea base en `validation.md`.
- [ ] T005 En un solo paso, en `shoplab-eval-service`: (a) `pom.xml`: añadir sin `<version>` el stack R2DBC estándar de la plantilla (`spring-boot-starter-data-r2dbc`; `org.postgresql:r2dbc-postgresql` con alcance **`compile`**, porque el adaptador lee `PostgresqlException`; `io.r2dbc:r2dbc-pool`; `io.r2dbc:r2dbc-proxy`; `spring-boot-starter-opentelemetry`) y, en `test`, `spring-boot-testcontainers`, `testcontainers-r2dbc` y `opentelemetry-sdk-testing`; añadir `<scram.version>3.3</scram.version>` con `dependencyManagement` de `scram-client` y `scram-common` y el comentario de CVE-2026-53712 de la plantilla; conservar `spring-boot-starter-jdbc`, `postgresql` (`runtime`) y Flyway con un comentario que diga que quedan por el adaptador de convivencia y por Flyway; no subir ninguna otra versión. (b) `src/main/resources/application.yml`: `spring.r2dbc.*` (`R2DBC_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `schema: eval,public`, pool de la plantilla), `management.endpoint.health.group.readiness.include: readinessState,r2dbc`, `management.otlp.metrics.export.enabled: false` y **sin declarar** la propiedad del endpoint de trazas (ni vacía); conservar `spring.datasource.*` y `spring.flyway.enabled: false`. (c) `shared/config/DatabaseConfig.java`: declarar de forma explícita el `DataSource` (con pool, de `spring.datasource.*`) para que `JdbcTemplate`, `TransactionTemplate` y el migrador sigan arrancando; **incondicional por ahora** (la Fase 4 lo condiciona a `jdbc`). (d) Mientras `SharedPostgres` siga existiendo, que su inicializador fije también `spring.r2dbc.url`, `.username` y `.password` desde el contenedor (provisional: lo retira T009).
- [ ] T006 Con T005 aplicado, ejecutar `./mvnw -B -ntp dependency:tree -Dincludes='com.ongres.scram:*,org.postgresql:*,io.r2dbc:*,io.opentelemetry:*'` (confirmar `scram` solo en 3.3 y las versiones del BOM) y `./mvnw -B -ntp test` con todo el código de producción de adaptadores sin cambios: **la suite actual en verde**, incluidas las del adaptador JDBC y Flyway (el driver JDBC autentica con `scram` 3.3). Anotar la salida en `validation.md`.

---

## Phase 3: `shoplab-eval-service` — base de pruebas de LAB-135 (bloquea las historias)

**Goal**: la suite actual pasa, sin cambiar el código de producción, sobre la base de pruebas común con `@ServiceConnection`.

- [ ] T007 Copiar de `shoplab-service-template` (`origin/main`) a `shoplab-eval-service/src/test/java/com/shoplab/eval/support/`: `shoplab-service-template/src/test/java/com/shoplab/template/support/TestDatabase.java` (con el contenedor `pgvector/pgvector:0.8.7-pg16`, el `max_connections` 600 de `SharedPostgres` y su comentario), `.../support/TestDatabaseConfiguration.java` (conserva `spring.r2dbc.properties.schema`) y `.../support/ReactivePersistenceIntegrationTestBase.java` (`@ServiceConnection(type = {R2dbcConnectionDetails.class, FlywayConnectionDetails.class})` en un campo estático). **Cableado exacto de `spring.datasource.*`**: en `eval-service` `spring.flyway.enabled` es `false` y migra `DatabaseConfig`, así que nadie consume `FlywayConnectionDetails`; la clase base añade un `@DynamicPropertySource` que fija `spring.datasource.url`, `.username` y `.password` desde `TestDatabase.instance()` mientras exista `ModuleSchemaMigrator` o el modo `jdbc`, sin `JdbcConnectionDetails` ni bean `DataSource` en modo `r2dbc`. No trasladar `shoplab.retrieval.client.base-url` de `SharedPostgres`: el servicio no lo lee. Borrar `SharedPostgres` y `PostgresTest` al migrar las clases (T009).
- [ ] T008 [P] Crear `shoplab-eval-service/src/test/java/com/shoplab/eval/support/SqlFixtures.java`: ayudante con `DatabaseClient` para sembrar, limpiar, contar y consultar filas de las tres tablas sin `JdbcTemplate`; convierte las columnas `jsonb` que llegan como `io.r2dbc.postgresql.codec.Json` con `Json#asString()` para que `HistoryQueryFixtures.run(...)` y `02-run-parameters.sql` sigan sin tocar los `.sql`. Migrar a él `shoplab-eval-service/src/test/java/com/shoplab/eval/HistoryQueryFixtures.java` y las pruebas que usan `JdbcTemplate` fuera del adaptador JDBC: `EvalApiIntegrationTests`, `EvalHistoryEquivalenceTests`, `EvalHistoryNoTextTests`, `EvalHistoryQueriesTests`, `EvalNoTextStoredTests` y `schema/EvalSchemaIntegrationTests` (esta última inserta con `?` y nulos en `commit_sha`, `judge` y `evaluator`: reescribir los marcadores y usar `bindNull`). Confirmar con `grep -rl JdbcTemplate shoplab-eval-service/src/test` que solo quedan las pruebas del adaptador JDBC.
- [ ] T009 Migrar cada clase de prueba que arranca la aplicación contra la base (hoy `@PostgresTest`) a `extends ReactivePersistenceIntegrationTestBase`, retirar `SharedPostgres`, `PostgresTest` y las propiedades provisionales de T005(d). Ejecutar `./mvnw -B -ntp test`: **todo en verde con el código de producción sin cambios** respecto a T005.

**Checkpoint**: la suite actual sobre la base de LAB-135. Un cambio de producción a partir de aquí tiene una prueba que lo respalda.

---

## Phase 4: `shoplab-eval-service` — US3, el modo de persistencia y el aislamiento de JDBC (P1) 🎯

**Goal**: `shoplab.persistence.mode` elige el par de adaptadores; JDBC vive en un subpaquete y el `DataSource` solo existe en modo `jdbc`. `ModuleSchemaMigrator` no cambia.

**Independent Test**: `./mvnw -B -ntp test -Dtest='PersistenceModeTests,Jdbc*Tests'`.

- [ ] T010 [US3] Escribir `shoplab-eval-service/src/test/java/com/shoplab/eval/persistence/PersistenceModeTests.java` (fallan primero): con `jdbc` existen los adaptadores JDBC, un bean `DataSource`, `JdbcTemplate` y `TransactionTemplate`; un valor inválido hace fallar el arranque y el mensaje nombra `shoplab.persistence.mode`, `jdbc` y `r2dbc`; el modo activo sale en el log de arranque; sin definir y con `r2dbc` no existe ningún bean `DataSource` ni adaptador JDBC (esta parte se completa en T020).
- [ ] T011 [US3] Crear `shoplab-eval-service/src/main/java/com/shoplab/eval/config/PersistenceProperties.java` (`@ConfigurationProperties("shoplab.persistence")`, `mode` con defecto `r2dbc`, valores `jdbc` y `r2dbc` sin distinguir mayúsculas, mensaje claro si es otro) y registrarla en `EvalConfig` con `@EnableConfigurationProperties` (la aplicación no usa `@ConfigurationPropertiesScan`); escribir el modo activo en el log de arranque. Mover `JdbcEvalRunStoreAdapter` y `JdbcEvalHistoryAdapter` a `shoplab-eval-service/src/main/java/com/shoplab/eval/infrastructure/out/persistence/jdbc/` con `@ConditionalOnProperty(prefix = "shoplab.persistence", name = "mode", havingValue = "jdbc")`, y mover sus pruebas (`Jdbc*Tests`) al mismo paquete. Sin cambiar su lógica.
- [ ] T012 [US3] Cambiar solo `shoplab-eval-service/src/main/java/com/shoplab/eval/shared/config/DatabaseConfig.java`, **sin tocar `ModuleSchemaMigrator` ni su constructor**: el `@Bean` `moduleSchemaMigrator` crea un `DriverManagerDataSource` sin pool de `spring.datasource.*`, construye el migrador con él y llama a `migrate()` dentro del método (sin `initMethod`); el `DataSource` no sale del método y no es bean, y como no hay pool no hay nada que cerrar. El `DataSource` con pool, y `JdbcTemplate` y `TransactionTemplate` si la autoconfiguración no los crea junto a un `R2dbcTransactionManager`, pasan a una configuración condicionada a `mode=jdbc`. Comprobar que ninguna prueba (`ModuleSchemaMigratorTests`, `ModuleSchemaMigratorFailureTests`) construye `DatabaseConfig` esperando el `initMethod`.
- [ ] T013 [US3] Con el código aún solo JDBC, ejecutar `./mvnw -B -ntp test` con `shoplab.persistence.mode=jdbc` fijado provisionalmente en la base de pruebas: **todo en verde**. (El defecto cambia a `r2dbc` solo cuando existan los adaptadores, T020.)

---

## Phase 5: `shoplab-eval-service` — US1 y US2, adaptadores R2DBC con equivalencia (P1)

**Goal**: los dos puertos funcionan con R2DBC, con las mismas garantías que con JDBC y una sola transacción al guardar.

**Independent Test**: `./mvnw -B -ntp test -Dtest='EvalPersistencePortContractTests*,R2dbcTypesTests,CrossModeTests,R2dbcEvalRunStoreAdapterFailureTests'` y los contratos de LAB-106.

- [ ] T014 [US2] Escribir `shoplab-eval-service/src/test/java/com/shoplab/eval/persistence/R2dbcTypesTests.java` contra la base real: `jsonb` (con `CAST(:p AS jsonb)` y como `Json`; no se usa `:p::jsonb` con parámetros nombrados), `timestamptz`, `numeric`, `text[]` **incluido el vacío** (`new String[0]`), nulos con `bindNull`, `RETURNING id` y el tipo de `count(*)` (`Long`), comprobando en los dos sentidos con las filas que escribe el adaptador JDBC (fallan o se ajustan primero; decide la ruta de escritura de `jsonb` de D-6 en `research.md`).
- [ ] T015 [US1] [US2] Crear `shoplab-eval-service/src/test/java/com/shoplab/eval/infrastructure/out/persistence/EvalPersistencePortContractTests.java` (abstracta) con los casos de `EvalRunStorePort` y `EvalHistoryPort` salidos de las pruebas actuales del adaptador JDBC (`JdbcEvalRunStoreAdapterTests`, `JdbcEvalHistoryAdapterFindTests`, `JdbcEvalHistoryAdapterListTests`) y los de la spec: guardado completo y `casesCreated`; fallo inyectado tras la primera escritura sin filas residuales (también las revisiones de caso); `run_id` repetido; dos guardados simultáneos con el mismo `run_id`; **un caso repetido dentro de la misma ejecución (`eval_result_case_once_per_run_key`) da `EvalRunInvalidException`, no `EvalRunAlreadyExistsException`**; `find` inexistente vacío; listado con `limit`, `origin`, orden cronológico y `total`, `totalAllOrigins`, `origins`; detalle con nulos; con `StepVerifier` y `verify(Duration.ofSeconds(10))`, sin `.block()`. Subclase `JdbcModePortContractTests` (`mode=jdbc`, verde) y `R2dbcModePortContractTests` (`mode=r2dbc`, roja hasta T019).
- [ ] T016 [P] [US1] Escribir `shoplab-eval-service/src/test/java/com/shoplab/eval/infrastructure/out/persistence/r2dbc/R2dbcEvalRunStoreAdapterFailureTests.java`: base inaccesible, pool agotado (`max-acquire-time` corto) y violación `CHECK` dan los errores tipados de FR-005. **Cancelación determinista**: otra conexión abre una transacción que inserta el mismo `run_id` sin confirmar, de modo que el `INSERT` del guardado espera con su transacción ya abierta; entonces se cancela la suscripción, se deshace la otra transacción y, con Awaitility, `r2dbc.pool.acquired` vuelve a `0` y no hay filas de la ejecución; repetir más veces que `max-size`. (Cancelar a ciegas un `Mono` rápido puede ocurrir antes de adquirir la conexión o después del commit.)
- [ ] T017 [US2] Extraer la conversión común (`jsonb` ↔ prompts, juez, evaluador y configuración de recuperación; filas ↔ `StoredRun`, `StoredResult`, `RunListItem`, `MetricStat`) de los adaptadores JDBC a `shoplab-eval-service/src/main/java/com/shoplab/eval/infrastructure/out/persistence/EvalRowConverter.java` (componente sin tipos JDBC), con sus pruebas unitarias; los adaptadores JDBC la usan y su suite sigue verde.
- [ ] T018 [US1] Implementar `shoplab-eval-service/src/main/java/com/shoplab/eval/infrastructure/out/persistence/r2dbc/R2dbcEvalRunStoreAdapter.java` (`@ConditionalOnProperty(... havingValue = "r2dbc", matchIfMissing = true)`, `@DependsOn("moduleSchemaMigrator")`): `DatabaseClient`, un único `TransactionalOperator.transactional(...)` sobre `INSERT eval_run … RETURNING id`, y por resultado y en orden (`concatMap`) el `INSERT eval_case … ON CONFLICT … RETURNING id, inserted` y el `INSERT eval_result`; `find` por `run_id`; ayudante `bindNull` para opcionales; `translate` por tipo de excepción, `SQLState` y nombre de restricción leído de `PostgresqlException#getErrorDetails().getConstraintName()` (`eval_run_run_id_key` es el único conflicto), fuera de la transacción.
- [ ] T019 [US2] Implementar `shoplab-eval-service/src/main/java/com/shoplab/eval/infrastructure/out/persistence/r2dbc/R2dbcEvalHistoryAdapter.java` (mismas anotaciones): listado con `LIMIT` y orden resuelto en SQL (subconsulta `ORDER BY started_at DESC, run_id DESC LIMIT n` y `ORDER BY started_at ASC, run_id ASC` por fuera; ver D-2), métricas de esas ejecuciones en una sola consulta con `WHERE r.run_ref IN (:ids)` y una `Collection<Long>` (alternativa `= ANY(:ids)` con `Long[]`), conteo por origen, `find` con cabecera, resumen, resultados y medias; las mismas sentencias que el adaptador JDBC con `jsonb` leído como `::text` y `CAST(:p AS jsonb)` al escribir. Sin `Collections.reverse`.
- [ ] T020 [US3] Completar `PersistenceModeTests` (sin definir y `r2dbc`: adaptadores R2DBC, ningún `DataSource`, ningún adaptador JDBC) y fijar el defecto `r2dbc`: quitar el `mode=jdbc` provisional de la base de pruebas (T013). Añadir `shoplab-eval-service/src/test/java/com/shoplab/eval/persistence/FlywayBeforePoolTests.java`: sobre una base vacía, el esquema está migrado antes de la primera conexión reactiva y ningún bean la abre al crearse el contexto.
- [ ] T021 [US2] Escribir `shoplab-eval-service/src/test/java/com/shoplab/eval/infrastructure/out/persistence/CrossModeTests.java`: lo que guarda un adaptador lo lee el otro sin diferencias (en los dos sentidos), con una ejecución `QUALITY` (con `judge` y `evaluator`) y una `RETRIEVAL` (sin ellos, con `search_mode`).
- [ ] T022 [US2] Ejecutar `./mvnw -B -ntp test` completo: pasan las dos subclases de la batería, `CrossModeTests`, las pruebas de equivalencia con `eval/queries/` y las de contrato de LAB-106. Comprobar `git diff --stat origin/main -- shoplab-eval-service/src/test/resources/contracts shoplab-eval-service/src/test/java/com/shoplab/eval/infrastructure/in/rest/EvalContractBase.java` vacío.

**Checkpoint**: dos adaptadores equivalentes, defecto `r2dbc`. Falta cerrar las guardas y el entorno.

---

## Phase 6: `shoplab-eval-service` — US4, sin bloqueo y con las guardas de LAB-135 (P1)

**Goal**: BlockHound y ArchUnit demuestran que el camino de producción no bloquea y que el stack de trazas convive con todo.

**Independent Test**: `./mvnw -B -ntp test -Dtest='ReactivePersistenceArchitectureTests,ReactiveArchitectureTests,BlockHound*,R2dbcQueryTracingTests,PersistenceHealthAndMetricsTests'`.

- [ ] T023 [P] [US4] Copiar de `shoplab-service-template` (`src/test/java/com/shoplab/template/architecture/ReactivePersistenceArchitectureRules.java` y su carpeta `violations/`, con `flyway/` y `transitional/`) a `shoplab-eval-service/src/test/java/com/shoplab/eval/architecture/persistence/`, con los fixtures en `com.shoplab.eval.architecture.persistence.violations` (un paquete que `ReactiveArchitectureTests` de LAB-111, que importa todo `architecture.violations`, no vea), y escribir `ReactivePersistenceArchitectureTests`: el código de producción pasa `noJdbcOutsideFlyway(List.of("..persistence.jdbc..", "..blocking.."), List.of("DatabaseConfig"))`; cada fixture prohibido la rompe; `ModuleSchemaMigrator` y el paquete JDBC están permitidos; sin exclusiones, solo fallan el paquete JDBC, `BlockingCalls` y `DatabaseConfig`. Ampliar la regla A1 de `shoplab-eval-service/src/test/java/com/shoplab/eval/architecture/ReactiveArchitectureRules.java` a `..persistence.r2dbc..` (hoy solo cubre `..domain..`, `..application..` y `..in.rest..`) con su fixture `architecture/violations/persistence/r2dbc/SchedulersInReactiveAdapter.java`, y mantener `ReactiveArchitectureTests` en verde.
- [ ] T024 [P] [US4] Ajustar BlockHound en `shoplab-eval-service/src/test/java/com/shoplab/eval/blockhound/`: añadir **desde el principio** a `HelpdeskBlockHoundIntegration` el permiso `sun.security.provider.NativePRNG$RandomIO#implNextBytes` con el motivo de `specs/LAB-135-reactive-persistence-testing/validation.md` (el cliente SCRAM del driver lee `/dev/urandom` al autenticar una conexión nueva: en Windows no dispara BlockHound, en Linux, el de la CI, falla siempre); mantener sin tocar `MimeTypeUtils` y el de Kotlin (heredado de LAB-84, no es JDBC ni comodín). Añadir una prueba que afirme que la integración no registra permisos de `java.sql`, `javax.sql` ni del driver JDBC ni comodines, la prueba negativa de LAB-135 (una llamada JDBC en un hilo no bloqueante falla con `BlockingOperationError`) y una positiva con `DatabaseClient`. Confirmar que ningún adaptador R2DBC, caso de uso ni controlador usa `BlockingCalls`, `Schedulers` ni espera un publicador.
- [ ] T025 [P] [US3] [US4] Escribir en `shoplab-eval-service/src/test/java/com/shoplab/eval/`: (a) `persistence/PersistenceHealthAndMetricsTests.java`: con la base encendida la disponibilidad responde sana en los dos modos y `/actuator/prometheus` publica `r2dbc_pool_acquired_connections`, `r2dbc_pool_idle_connections` y `r2dbc_pool_pending_connections`; (b) `persistence/DatabaseUnavailableReadinessTests.java`, **sin heredar de la base** (como `DatabaseUnavailableReadinessTest` de la plantilla): `TestDatabase.register` con `spring.datasource.*` apuntando al contenedor, porque la migración necesita la base, y rompiendo solo `spring.r2dbc.url`; la disponibilidad responde no disponible; (c) `observability/R2dbcQueryTracingTests.java` con `opentelemetry-sdk-testing`: una petición con `X-Request-Id` que acaba en una consulta produce un span `r2dbc.query` hijo de la traza de la petición, sin valores de parámetros, y los logs posteriores llevan `requestId` y `traceId` sin cruzarse entre dos peticiones concurrentes; se sube el muestreo a 1 en la prueba. Verificar que sin la propiedad del endpoint de trazas no hay exportación OTLP. La configuración correspondiente ya está en T005.

---

## Phase 7: `shoplab-eval-service` — documentación y cierre (merge 2)

- [ ] T026 [P] Actualizar `shoplab-eval-service/README.md`: los dos modos y su propiedad, variables (`R2DBC_URL`, `POSTGRES_URL`, usuario, contraseña), cómo volver atrás con `SHOPLAB_PERSISTENCE_MODE=jdbc`, que la disponibilidad depende de `R2DBC_URL` en los dos modos y **no vigila el pool JDBC** en modo `jdbc`, el stack de trazas con OTLP apagado y cómo retirar JDBC (qué se borra y qué regla de arquitectura pasa a la sobrecarga sin parámetros).
- [ ] T027 Ejecutar en `shoplab-eval-service`: `./mvnw -B -ntp -s .mvn/ci-settings.xml verify` (pruebas con Docker, BlockHound, ArchUnit, Checkstyle, PMD y JaCoCo >= 80 %), los comandos de [quickstart.md](quickstart.md) apartados 1 y 2, y `git status`; anotar salidas, cobertura y el resultado de los puntos **A comprobar** de `research.md` (D-4, D-6, D-7, D-8, D-10, D-11) en `validation.md`.
- [ ] T028 Con permiso del usuario, abrir el PR de `shoplab-eval-service` con título `feat(persistence): [LAB-136] read and save the evaluation history with R2DBC`, verificar la CI (incluido Trivy) y, **solo después de que el PR de `shoplab-infra` (T003) esté fusionado**, fusionarlo y su PR de release de release-please. Comprobar que la release publica `v0.2.0` y la imagen en GHCR.

---

## Phase 8: `shoplab-helpdesk` — entorno local, documentación y cierre (merge 3)

- [ ] T029 [US5] En `shoplab-helpdesk`, una vez publicada la imagen, recrear la rama de implementación desde `origin/main` (o continuar en la rama si sigue abierta) y editar `shoplab-helpdesk/infra/docker-compose.yml`: en `eval-service` añadir `R2DBC_URL: r2dbc:postgresql://postgres:5432/eval` y subir `EVAL_IMAGE` a `v0.2.0` (o a la versión publicada). Sin tocar `POSTGRES_URL` ni las demás variables.
- [ ] T030 [P] [US6] Actualizar `shoplab-helpdesk/docs/fases/F5-creacion-de-servicios-desde-plantilla.md` con una sección "Migrar un servicio existente a R2DBC" que enlace [contracts/migration-pattern.md](contracts/migration-pattern.md), resuma los puntos y cite los archivos de `eval-service` que los implementan; actualizar las rutas reales de ese contrato si la implementación las cambió. Revisar `shoplab-helpdesk/docs/admin-eval.md` y `shoplab-helpdesk/docs/mapa-servicios.md` por si afirman cómo accede `eval-service` a la base.
- [ ] T031 [US5] Verificar `make up` en `shoplab-helpdesk` sin pasadas extra (comprobación de entorno): todos los servicios sanos. Después de que el job de despliegue suba la imagen de `dev`, comprobar que `eval-service` está sano allí y arrancó en `jdbc` (línea `Persistence mode: jdbc`). Con `make up-all` (Docker Compose, LAB-110), comprobar que `eval-service` arranca en `r2dbc` (línea `Persistence mode: r2dbc` y `r2dbc_pool_*` en `/actuator/prometheus`) y que `/admin-eval` lista y muestra el detalle de una ejecución guardada.
- [ ] T032 Completar `validation.md` trazando cada criterio de aceptación de LAB-136 y cada FR a su prueba o paso, confirmando que no hay cambios en `domain`, `application`, `infrastructure/in`, `ModuleSchemaMigrator`, contratos, esquema, `shoplab-contracts`, gateway ni frontend, y marcando estas tareas.
- [ ] T033 Con permiso del usuario, abrir el PR de `shoplab-helpdesk` con título `chore(persistence): [LAB-136] run eval-service on r2dbc locally and document the migration pattern` (Conventional Commits en inglés; `chore` y `docs` no publican release). No cerrar la historia en Jira sin confirmación: queda por validar la primera release.

---

## Dependencies & Execution Order

- **Phase 1** (`T001 → T002 → T003`) es independiente del código y se fusiona antes de la release del servicio.
- **Phase 2** (`T004 → T005 → T006`) bloquea todo `shoplab-eval-service`; T005 es un solo paso (dependencias, `application.yml`, `DatabaseConfig`), sin pruebas `@SpringBootTest` en medio.
- **Phase 3** (`T007`, `T008` en paralelo, `T009`) bloquea las fases 4 a 6 porque las pruebas heredan de la base.
- **Phase 4** (US3: `T010 → T011 → T012 → T013`) antecede a la Phase 5, que cambia el defecto a `r2dbc` (`T020`).
- **Phase 5**: `T014`, `T015`, `T016` y `T017` pueden empezar a la vez; `T018` y `T019` dependen de `T014`–`T017`; `T020` y `T021` de `T018`–`T019`; `T022` cierra.
- **Phase 6** (`T023`, `T024`, `T025` en paralelo) puede avanzar en paralelo con la Phase 5 una vez cerrada la 4; `T025` necesita los adaptadores R2DBC (T018–T019) para el span.
- **Phase 7** (`T026`, `T027 → T028`) cierra `shoplab-eval-service`; `T028` espera al merge de `T003`.
- **Phase 8** (`T029`–`T033`) espera a la imagen publicada.

## Parallel Opportunities

- `T007` y `T008` tras `T004`–`T006`; `T014` a `T017` en paralelo; `T023` a `T025` en paralelo.
- `T026` (`README`) y `T030` (guía F5) se pueden redactar a la vez una vez fijadas las rutas.

## Implementation Strategy

1. **Seguridad primero (Fases 1 a 3)**: `dev` fijado en `jdbc`, dependencias y `DataSource` explícito en el mismo paso, y la suite actual sobre la base de LAB-135, sin cambiar los adaptadores.
2. **Modo y aislamiento (Fase 4)**: JDBC en su subpaquete, modo por propiedad y `DataSource` solo donde hace falta, todo verde.
3. **MVP (Fase 5)**: adaptadores R2DBC con la batería compartida, la prueba cruzada y los contratos de LAB-106 sin tocar.
4. **Guardas y cierre (Fases 6 a 8)**: BlockHound, ArchUnit, disponibilidad, métricas y trazas, documentación, release y `make up`.
