# Tasks: `catalog-service` con R2DBC (LAB-140)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/persistence-contract.md](contracts/persistence-contract.md), [quickstart.md](quickstart.md) y el
[patrón de LAB-136](../LAB-136-eval-service-r2dbc/contracts/migration-pattern.md).

Cada ruta empieza por el nombre del repositorio. Las pruebas van con o antes de la implementación (constitución IV). La
referencia a copiar es `origin/main` de `shoplab-eval-service`. Java bajo
`shoplab-catalog-service/src/main/java/com/shoplab/catalog/` se abrevia `…main/` y las pruebas bajo
`shoplab-catalog-service/src/test/java/com/shoplab/catalog/`, `…test/`.

## Orden de merge

0. PR de la spec en `shoplab-helpdesk`.
1. `shoplab-infra` (Fase 1).
2. `shoplab-catalog-service` (Fases 2 a 7, un solo PR), release `0.3.0`.
3. `shoplab-helpdesk` (Fase 8).

`shoplab-infra` y `shoplab-catalog-service` se trabajan con `git worktree add` desde `origin/main` bajo
`C:\Users\Leandro\orca\workspaces\<repo>\`.

## Fase 1: `shoplab-infra` (PR propio, primero) — US4

- [X] T001 [US4] Añadir `SHOPLAB_PERSISTENCE_MODE=jdbc`, con el comentario que lleva `eval-service`, a los literales de `shoplab-infra/apps/catalog-service/base/kustomization.yaml` (`R2DBC_URL` ya está); comprobar con `kubectl kustomize shoplab-infra/apps/catalog-service/overlays/dev` que es el único cambio. PR `chore(catalog): [LAB-140] keep catalog-service on jdbc until r2dbc is activated`. Los PR de infra, de uno en uno.

## Fase 2: `shoplab-catalog-service`, puertos reactivos sobre JDBC (bloquea el resto)

Al terminar, el servicio sigue en JDBC y todas las pruebas de hoy pasan.

- [X] T002 En `…test/architecture/CatalogArchitectureTest.java`, cambiar `domainIsPlainJava` para que su origen sea `..domain..` y admita solo el paquete exacto `reactor.core.publisher`; añadir en `…test/architecture/violations/domain/` un fixture que use `Schedulers` y una prueba que evalúe la regla sobre él y falle, y otra con un fixture que solo use `Mono` y pase. La comprobación de producción conserva `DO_NOT_INCLUDE_TESTS` (research D-2).
- [X] T003 Cambiar `…main/domain/ProductRepository.java` y `…main/domain/CategoryRepository.java` a las firmas de `contracts/persistence-contract.md`.
- [X] T004 Copiar `BlockingCalls` y su prueba de `shoplab-eval-service` a `…main/shared/infrastructure/out/blocking/BlockingCalls.java` y `…test/shared/infrastructure/out/blocking/BlockingCallsTests.java`.
- [X] T005 Mover `PostgresProductRepository` y `PostgresCategoryRepository` a `…main/infrastructure/persistence/jdbc/JdbcProductRepository.java` y `…main/infrastructure/persistence/jdbc/JdbcCategoryRepository.java`, implementando los puertos reactivos con `BlockingCalls`, sin cambiar el SQL.
- [X] T006 Devolver `Mono` en `…main/application/GetProductsPageUseCase.java`, `GetProductDetailUseCase.java`, `GetProductStockUseCase.java` y `GetCategoriesUseCase.java`: mismas validaciones, excepciones y mensajes como `Mono.error`; en el listado, `findProducts(...).collectList()` y después `countProducts` con `flatMap`, nunca `zip`. Pruebas nuevas en `…test/application/` (incluida: parámetros inválidos no llaman al puerto).
- [X] T007 Componer los `Mono` sin `Schedulers` en `…main/api/ProductController.java` y `…main/api/CategoryController.java`; en `…test/api/CatalogContractBase.java`, cambiar solo los `thenReturn`/`thenThrow` a `Mono.just`/`Mono.error`. Sin tocar `shoplab-catalog-service/src/test/resources/contracts/`.
- [X] T008 Devolver `Mono<String>` en `…main/mcp/tools/SearchProductsTool.java` y `GetProductDetailsTool.java` y componerlo en `…main/mcp/McpServerController.java` sin `boundedElastic`, conservando la traducción de errores de research D-1 (con `Mono.defer` para las excepciones síncronas). `./mvnw -B -ntp verify` pasa con `CatalogApiIntegrationTest` sin cambios.

## Fase 3: `shoplab-catalog-service`, base R2DBC (bloquea las historias)

- [X] T009 En `shoplab-catalog-service/pom.xml`, añadir las dependencias y la fijación `scram` 3.3 del punto 3 del patrón, más `spring-boot-testcontainers`, `testcontainers-r2dbc`, `opentelemetry-sdk-testing`, `junit-platform-launcher` (`test`, versión del BOM) y `blockhound` 1.0.18.RELEASE; declarar `maven-surefire-plugin`, que hoy no está, con `<argLine>@{argLine} -XX:+AllowRedefinitionToAddDeleteMethods</argLine>`, como en la plantilla. En el mismo paso, T010.
- [X] T010 Crear `…main/config/PersistenceProperties.java`, `…main/config/PersistenceConfig.java` (copiando de `EvalConfig`: `@EnableConfigurationProperties(PersistenceProperties.class)`, `static BeanFactoryPostProcessor persistenceModeValidator(Environment)` y `ApplicationRunner persistenceModeLogger`) y `…main/infrastructure/persistence/jdbc/JdbcPersistenceConfig.java` (`DataSource` con pool solo en `jdbc`, `@EnableConfigurationProperties(DataSourceProperties.class)`), y configurar `shoplab-catalog-service/src/main/resources/application.yml` según `contracts/persistence-contract.md` (research D-4), conservando los valores por defecto y las claves de LAB-65 (`percentiles-histogram` y `exposure.include: health,info,prometheus`). Poner `@ConditionalOnProperty` en los adaptadores JDBC. Crear `…main/shared/config/ReactorContextConfig.java` y ajustar `…main/shared/filter/CorrelationFilter.java` como en la plantilla, sin `MDC.put` y conservando la cabecera de respuesta (research D-9).
- [X] T011 [P] Copiar la base de pruebas a `…test/support/` (`ReactivePersistenceIntegrationTestBase`, `TestDatabaseConfiguration`, `TestDatabase`, `SqlFixtures`), con `search_path` `catalog,public`. `TestDatabase.registerJdbc` fija `spring.datasource.url` con `&currentSchema=catalog` (más usuario y contraseña); `register` fija `spring.r2dbc.{url,username,password}` y `spring.flyway.{url,user,password}` y llama a `registerJdbc` (research D-8).
- [X] T012 [P] Copiar BlockHound de `shoplab-service-template` (no de `eval-service`, que arrastra dos permisos ajenos) a `…test/blockhound/` y `shoplab-catalog-service/src/test/resources/META-INF/services/org.junit.platform.launcher.LauncherSessionListener`; único permiso, el de `TemplateBlockHoundIntegration`: `sun.security.provider.NativePRNG$RandomIO#implNextBytes`.

Nota: en modo `r2dbc` el contexto no arranca hasta que existan T015 y T017; las Fases 3 a 5 van en el mismo PR.

## Fase 4: US1 - Listar y buscar (P1)

**Prueba independiente**: la batería de productos da lo mismo con los dos adaptadores.

- [X] T013 [US1] Extraer el filtro y el escape de `LIKE` (8 palabras, research D-5) a `…main/infrastructure/persistence/ProductFilter.java`, sin tipos JDBC ni R2DBC, con prueba en `…test/infrastructure/persistence/ProductFilterTest.java`, y usarlo en `JdbcProductRepository`.
- [X] T014 [US1] Escribir la batería abstracta en `…test/infrastructure/persistence/CatalogPortContractTests.java` con `JdbcModePortContractTests.java` y `R2dbcModePortContractTests.java`: orden y páginas sin solape, categoría en los dos idiomas, varias palabras y más de 8, `%`, `_`, `\`, comillas, `inStock`, página fuera de rango (`page=2000000000`), conteo, nulos, `99.90` y `updatedAt`. `StepVerifier` con `verify(Duration)`, sin `.block()`.
- [X] T015 [US1] Crear `…main/infrastructure/persistence/r2dbc/R2dbcProductRepository.java` (`findProducts`, `countProducts`, `findById`) con `DatabaseClient`, todo valor enlazado, `@ConditionalOnProperty(... havingValue = "r2dbc", matchIfMissing = true)`.
- [X] T016 [US1] Añadir en `…test/infrastructure/persistence/r2dbc/R2dbcProductRepositoryDemandTests.java`: con al menos 3 productos sembrados, demanda 0 → 1 → cancelar (quedan filas pendientes) y `r2dbc.pool.acquired == 0` comprobado con Awaitility; error de SQL y conexión devuelta.

## Fase 5: US2 - Detalle, stock y categorías (P1)

**Prueba independiente**: API y contratos pasan en los dos modos.

- [X] T017 [US2] Crear `…main/infrastructure/persistence/r2dbc/R2dbcCategoryRepository.java` (`findAll`, `findByName`) y añadir sus casos, y los de `findById` inexistente, a `…test/infrastructure/persistence/CatalogPortContractTests.java`.
- [X] T018 [US2] Cambiar `…test/CatalogApiIntegrationTest.java` para heredar de la base y sembrar con `DatabaseClient`, y añadir `…test/CatalogApiJdbcModeIntegrationTest.java` que la ejecuta en `jdbc` con `@TestPropertySource(properties = "shoplab.persistence.mode=jdbc")`: otro `@SpringBootTest(properties = ...)` sustituiría al heredado, se perdería `management.prometheus.metrics.export.enabled=true` y fallaría la prueba de métricas de LAB-65. Las aserciones no cambian, incluidas las de `aDatabaseFailureHidesItsCause`.
- [X] T019 [US2] Dos pruebas distintas (research D-6). En `…test/persistence/DatabaseUnavailableTests.java`, base caída (`TestDatabase.register` y romper solo `spring.r2dbc.url`): 503 `SLHD_CATALOG_00003` sin SQL, readiness 503 y liveness 200, con una subclase en `jdbc` para readiness 503. En `…test/persistence/PoolExhaustedTests.java`, base viva con `spring.r2dbc.pool.max-size=1`, `initial-size=1`, `max-acquire-time` corto y la conexión retenida mientras llega otra petición: 503 `SLHD_CATALOG_00003`. Si alguno no llega como `DataAccessException`, traducir en los adaptadores R2DBC a `TechnicalException`. Ninguna hereda de la base.

## Fase 6: US3 - MCP (P1)

**Prueba independiente**: las pruebas MCP pasan en los dos modos (ya ejecutadas por T018).

- [X] T020 [US3] Crear `…test/mcp/McpToolsTest.java` con puertos simulados: producto inexistente (`isError: false`), sin argumento obligatorio, fallo del puerto como señal y como excepción síncrona (`SLHD_CATALOG_00003` sin la causa), alias y `tools/list` idéntico.

## Fase 7: US4 y cierre de `shoplab-catalog-service`

- [X] T021 [P] [US4] Copiar a `…test/persistence/` las pruebas de modo (por defecto, `jdbc`, valor inválido, sin `DataSource` en `r2dbc`, y componente `db` de `/actuator/health` ausente en `r2dbc` y presente en `jdbc`, con `show-components` activado en la prueba) y `FlywayBeforePoolTests.java` sobre base vacía (sobrescribiendo `spring.r2dbc.url`, `spring.flyway.url` y `spring.datasource.url`, sin `db/vector-check`; research D-8); las que arranquen con `SpringApplication` pasan URL y credenciales por argumentos de línea de comandos (research D-7).
- [X] T022 [P] Añadir `…test/observability/R2dbcQueryTracingTests.java`: span `r2dbc.query` sin valores de parámetros, `requestId` y `traceId` en el MDC de los logs de la base (también con peticiones concurrentes) y métricas `r2dbc_pool_*` y `http_server_requests_seconds_bucket`.
- [X] T023 [P] Copiar `ReactivePersistenceArchitectureRules` y sus fixtures a `…test/architecture/persistence/`, con `noJdbcOutsideFlyway(List.of("..persistence.jdbc..", "..blocking.."), List.of())`, y prohibir en producción `Schedulers` fuera de `..blocking..`, cualquier `block*()` de `Mono`/`Flux` (FR-003) y depender de `..persistence.jdbc..` desde fuera, cada regla con su fixture. Al copiar la prueba de `eval-service`, quitar `DatabaseConfig` de las clases transitorias de producción (el fixture `DatabaseConfig` se queda en las pruebas de la regla).
- [X] T024 [P] Documentar modos, variables y vuelta atrás en `shoplab-catalog-service/README.md`, incluido que readiness depende de `R2DBC_URL` en los dos modos y no vigila el pool JDBC.
- [X] T025 Ejecutar `./mvnw -B -ntp verify` y las comprobaciones de `quickstart.md` en `shoplab-catalog-service`; Trivy sin HIGH/CRITICAL; anotar en `shoplab-helpdesk/specs/LAB-140-catalog-service-r2dbc/validation.md` cada **A comprobar** (D-4, D-5, D-6) y `dependency:tree`. PR `feat(persistence): [LAB-140] read the catalog with R2DBC`; no fusionar sin T001 fusionada.

## Fase 8: `shoplab-helpdesk` (tras la release del catálogo) — US4

- [X] T026 [US4] En `shoplab-helpdesk/infra/docker-compose.yml`, subir `catalog-service` a la release y añadir `R2DBC_URL: r2dbc:postgresql://postgres:5432/catalog` y `SHOPLAB_PERSISTENCE_MODE: ${SHOPLAB_CATALOG_PERSISTENCE_MODE:-r2dbc}`, en el mismo commit.
- [x] T027 [US4] Desde `shoplab-helpdesk/Makefile`: `make up` funcionando (clúster, catálogo en `jdbc`) y `make up-all` (compose, catálogo en `r2dbc`) con los pasos de `quickstart.md`, por separado y con `make down` entre ambos (publican los mismos puertos 8080 y 4000); anotar en `shoplab-helpdesk/specs/LAB-140-catalog-service-r2dbc/validation.md`, incluido que no hay `requests.http` porque ningún endpoint cambia. PR `chore(compose): [LAB-140] run catalog-service with r2dbc locally`.

## Dependencias

- T001 antes de publicar la release; no bloquea el desarrollo.
- Fase 2: T002 → T003 → T004 → T005 → T006 → T007 y T008.
- T009 y T010 juntas; Fase 3 antes de las Fases 4 a 7.
- T013 → T014 → T015 → T016. T017 tras T014. T018 y T019 tras T015 y T017. T020 tras T008.
- Fase 8 tras la release.

## En paralelo

- T001 con las Fases 2 a 7. T011 y T012. T021 a T024.

## Estrategia

MVP: Fases 1 a 4 (listado, lo que más volumen mueve), que aún no es publicable en `r2dbc` sin T017. La release exige
todas las fases de `shoplab-catalog-service`.
