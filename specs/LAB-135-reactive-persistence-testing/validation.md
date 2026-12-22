# Validación: LAB-135

Ejecutado el 2026-12-21 en Windows 11 con Docker Desktop, Java 21 y Maven offline (`shoplab-contracts` 1.2.0 desde la
caché local; no se usó `GITHUB_TOKEN`). PR de la plantilla:
[shoplab-service-template#12](https://github.com/leandroAmariles/shoplab-service-template/pull/12), commit `af8b302`,
sobre `origin/main` `e089c4b`.

## Línea base (T001)

`./mvnw -B -ntp verify` en un worktree limpio de `e089c4b`, sin cambios: **25 pruebas en verde**, JaCoCo cumplido
(cobertura de líneas de `src/main` **95,7 %**, 44 de 46), Checkstyle 0 violaciones, PMD sin hallazgos.

## Resultado (T015)

`./mvnw -B -ntp verify` en la rama de la plantilla, en Windows: **BUILD SUCCESS, 57 pruebas, 0 fallos, 0 omitidas**.

**CI en Linux** (`pipeline / verify` de [shoplab-service-template#12](https://github.com/leandroAmariles/shoplab-service-template/pull/12),
último commit `80ee7d8`): **verde**. Las dos primeras ejecuciones fallaron y revelaron un bloqueo que Windows no
muestra (ver «Hallazgo de BlockHound»).

| Comprobación | Resultado |
| --- | --- |
| Pruebas | 57 (25 antes). Nuevas o migradas: `ReactivePersistenceArchitectureTest` 15, `BlockHoundJdbcDetectionTest` 3, `ReactiveAdapterReferenceIntegrationTest` 7, `ReactiveTransactionRollbackIntegrationTest` 3, `SharedContainerSurvivalIntegrationTest` 3, `R2dbcPersistenceIntegrationTest` 6 (una nueva) |
| BlockHound | instalado por sesión; toda la suite pasa sin ninguna excepción JDBC y con un único permiso no JDBC (ver más abajo) |
| JaCoCo | "All coverage checks have been met"; cobertura de líneas de `src/main` **95,7 %**, igual que la línea base (`src/main` no cambia) |
| Checkstyle | 0 violaciones (incluye `src/test` y los fixtures de `architecture/violations`) |
| PMD | sin hallazgos (7.17.0, incluye `src/test`) |
| Trivy | solo en CI del PR (no se ejecuta en local) |

`dependency:tree` (filtrado): `spring-boot-testcontainers` 4.1.2, `testcontainers-r2dbc` 2.0.5,
`junit-platform-launcher` 6.0.3 (los tres del BOM, sin `<version>`), `blockhound` 1.0.18.RELEASE y
`scram-client` / `scram-common` **3.3** (desviación de LAB-134 intacta). `git status` de la plantilla: solo
`README.md`, `pom.xml` y `src/test`.

**Prueba de que las pruebas detectan fallos**: quitando `transactional(...)` del adaptador de referencia, 2 de las 3
pruebas de rollback fallan (la fila sigue ahí tras el fallo); se restauró y vuelven a pasar.

## Trazabilidad de los criterios de aceptación

| Criterio | Prueba o verificación |
| --- | --- |
| US1-1 imagen `pgvector/pgvector:0.8.7-pg16` y `@ServiceConnection` en campo estático | `SharedContainerSurvivalIntegrationTest.runsTheSameImageAsTheLocalCompose` compara la imagen de `TestDatabase` con el literal **y** con la imagen que lee de `compose.yaml` de la plantilla (detecta deriva). `infra/docker-compose.yml` de este repositorio usa `${POSTGRES_IMAGE:-pgvector/pgvector:0.8.7-pg16}`, la misma versión (comprobado a mano); `R2dbcPersistenceIntegrationTest.connectsToTheContainerOfTheTestsAndNotToTheDatabaseOfTheConfiguration` comprueba que la conexión sale del contenedor |
| US1-2 `search_path` y ausencia de `DataSource` | `R2dbcPersistenceIntegrationTest` (`SHOW search_path`, consulta sin esquema, `offersNoJdbcDataSourceToTheApplication`, cotas del pool) |
| US1-3 contenedor único que sobrevive al cierre de un contexto | `SharedContainerSurvivalIntegrationTest` (`@Order(1)` con `@DirtiesContext(AFTER_METHOD)`; `@Order(2)` comprueba `isRunning()`, el mismo `getContainerId()` y una consulta nueva) |
| US1-4 pruebas con URL propia | `FlywayBeforePoolIntegrationTest` y `DatabaseUnavailableReadinessTest`, sin cambios, en verde en la misma suite |
| US2-1 éxito | `ReactiveAdapterReferenceIntegrationTest.writesAndReadsARowAndAListOfRows` |
| US2-2 vacío | `completesWithoutEmittingWhenThereIsNothingToFind` |
| US2-3 errores por `SQLState` sin `ResponseEntity` | `translatesADuplicateKeyToABusinessError` (`TMPL_DB_00002`), `doesNotTakeAMissingRequiredValueForADuplicate` (`NOT NULL`, `TMPL_DB_00001`), `translatesATechnicalFailureOfTheDatabaseToATechnicalError`, `neverReturnsAnHttpResponse` |
| US2-4 cancelación de un `Flux` | `releasesItsConnectionWhenAFluxIsCancelledHalfWay` (6 filas, `expectNextCount(2).thenCancel()`, 15 cancelaciones con `max-size` 10, `doOnCancel` sí y `doOnComplete` no, `r2dbc.pool.acquired` a 0 con Awaitility, consulta posterior) |
| US2-5 rollback reactivo | `ReactiveTransactionRollbackIntegrationTest`: `rollsBackTheFirstWriteWhenAFailureComesAfterIt`, `rollsBackTheFirstWriteWhenTheSecondOneIsADuplicate` (ambas leen la primera fila dentro de la transacción antes del fallo) y `commitsEveryWriteWhenAllOfThemSucceed` |
| US3-1 BlockHound por sesión | `BlockHoundSessionListener` registrado en `META-INF/services`; toda la suite pasa vigilada |
| US3-2 cero excepciones JDBC y comodines | `BlockHoundJdbcDetectionTest.allowsNoJdbcAndNoWildcard` (sobre un `BlockHound.Builder` simulado: solo se registran las llamadas declaradas, con clase y método exactos, `verifyNoMoreInteractions`, y ninguna es de `java.sql`, `javax.sql`, `org.postgresql` ni Spring JDBC ni lleva comodín) |
| US3-3 prueba negativa | `failsAJdbcCallMadeOnANonBlockingThread` (`BlockingOperationError` en la cadena de causas) |
| US3-4 prueba positiva | `letsAnR2dbcQueryThroughUnderBlockHound` |
| US4-1 producción sin exclusiones | `ReactivePersistenceArchitectureTest.productionCodeHasNoJdbcAndNoTransitionalException` |
| US4-2 seis casos prohibidos | `failsForEveryForbiddenCase` (`UsesJavaSql`, `UsesJavaxSql`, `UsesJdbcTemplate`, `UsesJdbcClient`, `UsesBlockingCalls`, `BlockingCalls`) |
| US4-3 Flyway permitido, con control negativo | `letsFlywayAndTheModuleSchemaMigratorUseJdbc` y `failsForTheSameDataSourceOutsideFlyway` |
| US4-4 exclusiones transitorias | `letsTheTransitionalClassesUseJdbcWhileBothModesCoexist`, `failsForTheTransitionalClassesOnceJdbcIsRetired`, `excludesAClassByItsNameAloneAndAPackageByItsPatternAlone` (`List.of()` y `List.of("DatabaseConfig")`) y `doesNotLetTheTransitionalExceptionsHideAForbiddenCaseOutsideOfThem` |
| FR-015 documentación | `README.md` de la plantilla y `docs/fases/F5-creacion-de-servicios-desde-plantilla.md` de este repositorio |

## Alcance (T017)

Este PR solo cambia `docs/fases/F5-creacion-de-servicios-desde-plantilla.md` y `specs/LAB-135-reactive-persistence-testing/`.
No hay cambios en `shoplab-eval-service`, `shoplab-catalog-service`, `shoplab-chat-service`,
`shoplab-retrieval-service`, `shoplab-infra` ni `shoplab-contracts`, y no se toca ningún `compose` ni el `Makefile`,
por lo que `make up` queda como estaba. **No se ejecutó `make up`**: el entorno local del usuario ya tiene el clúster
en marcha y levantarlo otra vez no aporta evidencia, porque ningún archivo que lo define cambia (se comprobó con
`make -n up` que sigue resolviendo los mismos comandos).

## Hallazgo de BlockHound (solo visible en Linux)

La primera CI falló: `BlockingOperationError: Blocking call! java.io.FileInputStream#readBytes`. En Linux el JDK lee
`/dev/urandom` (`NativePRNG`) al pedir bytes seguros, y en el bucle de eventos lo piden el cliente SCRAM de
`r2dbc-postgresql` (`ScramFunctions.nonce`, al autenticar una conexión) y `CorrelationFilter.filter` de la plantilla
(`UUID.randomUUID()`, en cada petición). Cayeron `DatabaseCorrelationTracingTest`, `DatabaseHealthAndMetricsTest`,
`DatabaseUnavailableReadinessTest` y `ServiceSmokeTest`. Se añadió un único permiso por clase y método exactos,
`sun.security.provider.NativePRNG$RandomIO#implNextBytes`, con el motivo documentado en
`TemplateBlockHoundIntegration`; sigue sin haber JDBC ni comodines. **No se cambió**
`CorrelationFilter`: es producción y esta historia es de pruebas. Queda para quien decida si el id de correlación debe
evitar la lectura del sistema operativo.

## Notas de la implementación respecto a las tareas

- T006: toda la cadena (primer `INSERT`, `afterFirstWrite`, resto) va dentro de un único `TransactionalOperator`;
  la traducción de errores va fuera, tras el rollback. El `INSERT` con `name = null` usa `bindNull`.
- T009 y T010: `TemplateBlockHoundIntegration` no queda vacío (permiso del JDK descrito arriba); la prueba US3-2 comprueba
  que no hay JDBC ni comodines en lugar de `verifyNoInteractions`.
- T005: US1-1 lee `compose.yaml` en lugar de comparar dos literales.
- T013: se añadió el caso con `List.of()` y `List.of("DatabaseConfig")`.
- Las observaciones sobre `retrieval` (`BlockingCalls` en `SpringAiEmbeddingAdapter`, `spring-jdbc` en
  `ChunkFilterSql`) quedan anotadas en `research.md` D-6 para LAB-139.
