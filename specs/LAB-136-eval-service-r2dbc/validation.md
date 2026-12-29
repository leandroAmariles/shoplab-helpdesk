# Validación: LAB-136

Resultado de implementar [tasks.md](tasks.md). Los repositorios y los PR están al final. **Nada de lo que sigue se ha comprobado en el
clúster de `dev` ni con `make up` / `make up-all`**: ver "Sin comprobar".

## 1. Línea base y resultado final (`shoplab-eval-service`)

| | Antes (`origin/main` 13e9bdd) | Después (rama `feature/LAB-136-eval-service-r2dbc`) |
|---|---|---|
| `./mvnw -B -ntp -o verify` | 443 pruebas, 0 fallos, BUILD SUCCESS | 553 pruebas, 0 fallos, BUILD SUCCESS |
| Cobertura de líneas (JaCoCo, mínimo 80 %) | 98,5 % (713 / 11 sin cubrir) | 98,3 % (850 / 15 sin cubrir); ramas 87,2 % |
| Checkstyle | 0 violaciones | 0 violaciones |
| PMD | pasa | pasa |

`verify` se ejecutó sin conexión (`-o`): `shoplab-contracts` 1.4.0 y los stubs del chat ya estaban en `~/.m2`, así que no hizo falta
`GITHUB_TOKEN` ni `.mvn/ci-settings.xml`. La CI lo repetirá con su configuración.

Comandos del [quickstart](quickstart.md), apartado 1:

- `git diff --stat origin/main -- src/test/resources/contracts .../EvalContractBase.java`: **vacío**.
- `git diff --stat origin/main -- src/main/java/.../domain .../application .../infrastructure/in`: **vacío**.
- `dependency:tree`: `scram-client` y `scram-common` solo en **3.3**; `r2dbc-postgresql` 1.1.3.RELEASE, `r2dbc-pool` 1.0.2.RELEASE,
  `r2dbc-proxy` 1.1.7.RELEASE; `postgresql` (JDBC) 42.7.14 en `runtime`.

Apartado 2 (jar `0.1.1` arrancado contra un PostgreSQL propio y efímero, ya eliminado):

| Arranque | Resultado |
|---|---|
| `SHOPLAB_PERSISTENCE_MODE=jdbc` | `Persistence mode: jdbc`; `readiness` `UP`; `r2dbc_pool_*` publicado; `GET /api/eval/history/runs?kind=QUALITY` 200 |
| sin definir | `Persistence mode: r2dbc`; `readiness` `UP`; `r2dbc_pool_*` publicado; el mismo listado 200 |
| `SHOPLAB_PERSISTENCE_MODE=otro` | no arranca; `Failed to bind properties under 'shoplab.persistence'` con el motivo que nombra la propiedad y los valores |

Hallazgo de esta comprobación: la primera vez, el modo inválido **sí paraba el arranque pero con el mensaje de un bean `EvalHistoryPort`
ausente**, sin nombrar la propiedad (los casos de uso se crean antes que la propiedad). Se corrigió con
`EvalConfig#persistenceModeValidator` y se probó con la aplicación real (`persistence/PersistenceModeStartupTests`).

## 2. Criterios de aceptación y requisitos

| Criterio / requisito | Dónde se comprueba |
|---|---|
| US1.1, FR-001, FR-003 (guardar completo) | `EvalPersistencePortContractTests` (39 casos) en `JdbcModePortContractTests` y `R2dbcModePortContractTests` |
| US1.2 (fallo a mitad, nada queda) | batería; `R2dbcEvalRunStoreAdapterFailureTests` (violación `CHECK` → `EvalRunInvalidException`, sin filas) |
| US1.3, FR-005 (`run_id` repetido) | batería; `eval_run_run_id_key` → `EvalRunAlreadyExistsException` |
| US1.4 (base inaccesible, pool agotado) | `R2dbcEvalRunStoreAdapterFailureTests` → `EvalStoreUnavailableException` |
| US1.5, FR-003 (cancelación) | `R2dbcEvalRunStoreAdapterFailureTests`: otra transacción retiene la clave, se cancela y `acquiredSize()==0`, sin filas; repetida `MAX_SIZE + 2` veces |
| US1.6 (dos guardados con el mismo `run_id`) | batería, prueba de carrera, en los dos modos |
| US1.7 (caso repetido en una ejecución) | batería y `R2dbcEvalRunStoreAdapterFailureTests`: `EvalRunInvalidException`, no `AlreadyExists` |
| US2.1–US2.3, FR-004, FR-006, FR-007 (lectura, `LIMIT`, tipos) | batería; `R2dbcTypesTests` (11); `EvalRowConverterTests` (7); consulta con subconsulta `ORDER BY … DESC LIMIT` y orden ascendente por fuera |
| US2.4 (`run_id` inexistente) | batería: `Optional.empty` |
| US2.5, FR-019 (comparación y equivalencia con `eval/queries/`) | `EvalHistory*Tests` sin cambios de fondo, en modo `r2dbc` |
| US2.6, SC-002 (contratos LAB-106) | `verify` verde (`EvalTest` generado) y `git diff --stat` vacío sobre `contracts` y `EvalContractBase` |
| US2.7, SC-003 (cruzado) | `CrossModeTests` (4: QUALITY y RETRIEVAL, en los dos sentidos) |
| US3.1, FR-010, FR-011 (sin `DataSource`, Flyway antes del pool) | `PersistenceModeR2dbcTests` (4); `FlywayBeforePoolTests` (`r2dbc.pool.allocated` es 0 tras el arranque y el esquema existe) |
| US3.2 (modo `jdbc`) | `PersistenceModeTests` (3): `DataSource`, `JdbcTemplate`, `TransactionTemplate` y adaptadores JDBC |
| US3.3 (`r2dbc` explícito) | `PersistenceModeR2dbcTests`, `PersistencePropertiesTests` (5) |
| US3.4, FR-008 (valor inválido) | `PersistencePropertiesTests`; `PersistenceModeStartupTests` (aplicación real); jar con `otro` |
| US3.5 (misma batería en los dos modos) | `JdbcModePortContractTests` 39 / `R2dbcModePortContractTests` 39 |
| US3.6, FR-015 (readiness) | `PersistenceHealthAndMetricsTests` y `…JdbcModeTests`; `DatabaseUnavailableReadinessTests` y `…JdbcModeTests` (503, y `liveness` 200) |
| US4.1 (BlockHound sobre R2DBC) | `BlockHoundPersistenceTests`: consulta y los dos adaptadores en `Schedulers.parallel()` |
| US4.2, FR-020 (permisos) | `BlockHoundPersistenceTests#allowsNoJdbcAndNoWildcard`; `HelpdeskBlockHoundIntegration` con `NativePRNG$RandomIO#implNextBytes`, `MimeTypeUtils` y Kotlin, cada uno con su motivo |
| US4.3, US4.4, FR-021 (regla `noJdbcOutsideFlyway`) | `ReactivePersistenceArchitectureTests` (15): producción pasa con las tres exclusiones; sin ellas fallan solo el paquete JDBC, `BlockingCalls` y `DatabaseConfig`; cada fixture prohibido falla |
| US4.5 (reglas de LAB-111) | `ArchitectureTests` y `ReactiveArchitectureTests` en verde |
| US4.6 (`Schedulers` en `..persistence.r2dbc..`) | regla A1 ampliada y fixture `architecture/violations/persistence/r2dbc/SchedulersInReactiveAdapter`; `grep` de `BlockingCalls`, `Schedulers` y `.block()` en producción: solo el paquete JDBC y `blocking` |
| US4.7, FR-026 (span, `requestId`, `traceId`) | `R2dbcQueryTracingTests` (6), con `scram` 3.3 y BlockHound activos. **Desviación**: el span se llama `query` (cliente, con el SQL en `r2dbc.query[0]`), no `r2dbc.query` |
| US5.1, FR-022 (infra) | `kustomize build apps/eval-service/overlays/dev`: la única diferencia es `SHOPLAB_PERSISTENCE_MODE: jdbc` y el nombre generado del `ConfigMap`; `maxSurge: 0` sin cambios. PR de infra #73 |
| US5.2 (orden de fusión) | **por hacer**: infra #73 antes de la release del servicio |
| US5.3, US5.4, FR-023, SC-005 | **sin comprobar**: ver apartado 4 |
| US6.1, US6.2, FR-024 | sección "Migrar un servicio existente a R2DBC" en la guía F5 y `README.md` del servicio; el contrato lleva ahora la ruta real de cada punto |
| FR-002, FR-025, SC-006 | `git diff` vacío en `domain`, `application`, `infrastructure/in`, contratos y `EvalContractBase`; `ModuleSchemaMigrator`, esquema y migraciones sin cambios; ni `shoplab-contracts`, ni gateway, ni frontend tocados |
| FR-009, FR-012 | adaptadores JDBC en `…/persistence/jdbc/`; conversión común en `…/persistence/EvalRowConverter` |
| FR-013, FR-014 | `pom.xml`; `dependency:tree` arriba; la autenticación SCRAM de JDBC y de R2DBC funciona con `scram` 3.3 (suite entera en verde) |
| FR-016 | `POSTGRES_URL`, `POSTGRES_USER`, `POSTGRES_PASSWORD` y `R2DBC_URL` conservan nombre y significado |
| FR-017, FR-018 | `ReactivePersistenceIntegrationTestBase`, `TestDatabase`, `TestDatabaseConfiguration`, `SqlFixtures`; batería abstracta con una subclase por modo |
| SC-001 | esta tabla |
| SC-004 | cobertura, Checkstyle y PMD arriba; **Trivy sin comprobar** hasta que corra la CI del PR |
| SC-007 | [contracts/migration-pattern.md](contracts/migration-pattern.md) |

Revisados sin cambios necesarios: `docs/admin-eval.md` y `docs/mapa-servicios.md` no dicen cómo accede `eval-service` a la base.

## 3. Puntos "A comprobar" de `research.md`

- **D-4** (a): en modo `r2dbc` no hay ningún bean `DataSource` ni adaptador JDBC (`PersistenceModeR2dbcTests`). (b): en modo `jdbc`,
  `JdbcTemplate` y `TransactionTemplate` los autoconfigura Spring Boot junto al `R2dbcTransactionManager` y el `DataSource` Hikari lo
  declara `JdbcPersistenceConfig` (`PersistenceModeTests`; 446 pruebas en verde en T013 con el código aún solo JDBC).
- **D-6** (tipos): `jsonb` se escribe como `String` con `CAST($n AS jsonb)` (también `Json.of`) y se lee como `::text`; `text[]` como
  `String[]`, también vacío; `count(*)` llega como `Long`; `bind(n, null)` lanza `IllegalArgumentException`, hay que usar
  `bindNull(n, Tipo.class)`; `IN (:ids)` expande una `List<Long>`. Con `R2dbcTypesTests`.
- **D-7** (cancelación): cancelar con la transacción abierta la deshace y devuelve la conexión (`acquiredSize()==0`, sin filas).
- **D-8** (errores): se traduce por el nombre de la restricción que da `PostgresqlException#getErrorDetails().getConstraintName()`;
  la carrera de dos guardados con el mismo `run_id` da exactamente un éxito y un conflicto, en los dos modos.
- **D-10** (`BlockingCalls` en su paquete): se queda en `shared/infrastructure/out/blocking` y la regla pasa con la exclusión `..blocking..`.
- **D-11** (convivencia proxy, pool, transacción, BlockHound y `scram` 3.3): `R2dbcQueryTracingTests` pasa con todo activo, y
  la autenticación SCRAM por JDBC funciona con 3.3. El `NativePRNG$RandomIO#implNextBytes` no dispara nunca en Windows: **no se ha
  podido ejercitar el permiso en Linux**; la CI lo hará.
- **D-12** (readiness): `r2dbc` en los dos modos; en modo `jdbc` no vigila el pool JDBC y aparece además el componente `db`.

## 4. Sin comprobar

- Trivy del servicio y `kustomize`/`kubeconform` de infra, que no corre en la CI para cambios en `apps/**` y no pudo ejecutarse en local.
- El permiso `NativePRNG` de BlockHound en Linux: la CI del servicio, que corre en Linux, pasó tras el arreglo de la prueba
  de guardados concurrentes (eval-service #28), pero ninguna prueba ejercita ese permiso en concreto.

## 5. Repositorios y PR

1. `shoplab-infra` #73, **fusionado**: `chore(dev): [LAB-136] keep eval-service on jdbc until r2dbc is activated`.
2. `shoplab-eval-service` #26, **fusionado**: `feat(persistence): [LAB-136] read and save the evaluation history with R2DBC`. Su PR de
   release #27 falló una vez en la CI por una carrera en la limpieza de una prueba (causa solo de la prueba: un `DELETE` de casos sin
   borrar antes sus resultados); se arregló en #28 y la release `v0.2.0` quedó **publicada y fusionada** (#27, 2026-12-29).
3. `shoplab-helpdesk` #268, este PR (**borrador**): el compose usa `eval-service:v0.2.0` con `R2DBC_URL`. `scripts/check_compose_images.py`
   contra `shoplab-infra` `main` da "Compose usa las versiones de dev en 7 imágenes", porque `dev` ya despliega `v0.2.0`.

## 6. Entornos (T031)

Verificación única de los cuatro servicios el 2026-12-29, autorizada por el usuario, con el compose de `origin/main`
(`7abf2be`) y `shoplab-infra` `0819abe`: `make up-all` sobre el PostgreSQL y el Ollama (`bge-m3`, GPU) locales y, después,
`make up OPTIONAL_COMPONENTS=grafana`. Entre ambos se usó `docker stop`, no `make down`: no se borró ningún contenedor ni
volumen.

| Comprobación | Resultado |
|---|---|
| `make up-all`: `eval-service:v0.2.0` | sano, `Persistence mode: r2dbc`, readiness `UP` (el grupo incluye `r2dbc`), `r2dbc_pool_*` publicadas |
| Guardado por R2DBC | `shoplab-eval retrieval --save` por el gateway, con un token temporal: 76 resultados y 0 revisiones de caso nuevas; MRR 0,6556 y recall@5 0,9276, como en LAB-28 |
| `/api/eval/history` y `/admin-eval` | lista de 4 ejecuciones, detalle de la nueva en la interfaz y comparación con `lab130-base-1` (200) |
| Limpieza | ejecución de prueba borrada: `eval_run`, `eval_case` y `eval_result` con el mismo recuento y suma de comprobación que antes; `eval-service` recreado sin token |
| `make up`: clúster de `dev` | Argo CD `Synced`/`Healthy`, `v0.2.0` con `Persistence mode: jdbc` y readiness `UP` |

`scripts/verify-eval-migration.sh` informa diferencias en `eval_run` y `eval_result`: compara con la base del monolito, que
dejó de escribirse; las filas de más son ejecuciones posteriores a la migración.
