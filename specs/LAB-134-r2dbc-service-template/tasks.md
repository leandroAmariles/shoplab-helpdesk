# Tasks: R2DBC configurado de serie en la plantilla de servicio

**Input**: Design documents from `/specs/LAB-134-r2dbc-service-template/`

**Prerequisites**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [contracts/](contracts/),
[quickstart.md](quickstart.md)

**Tests**: obligatorias (principio IV de la constitución). Cada prueba se escribe antes del cambio que la hace pasar.

**Organization**: agrupadas por repositorio, en orden de merge. La etiqueta `[US#]` indica la historia de usuario de la
spec. Cada ruta empieza por el nombre del repositorio; los tres son carpetas hermanas
(`C:\Users\Leandro\IdeaProjects\<repo>`).

**Sin `requests.http`**: ninguna tarea añade ni cambia endpoints HTTP.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes).

**Orden de merge**: 1) `shoplab-service-template` → 2) `shoplab-infra` → 3) `shoplab-helpdesk`.

---

## Phase 1: `shoplab-service-template` — base

- [X] T001 Crear la rama `feature/LAB-134-r2dbc-service-template` desde `origin/main` en un worktree nuevo (el checkout local está en otra rama; no tocarlo), ejecutar `./mvnw -B -ntp verify` sin cambios en `shoplab-service-template/pom.xml` y anotar pruebas y cobertura como línea base en `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md`.
- [X] T002 Añadir en `shoplab-service-template/pom.xml`, sin `<version>`: `org.springframework.boot:spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql`, `io.r2dbc:r2dbc-pool`, `io.r2dbc:r2dbc-proxy`, `org.springframework.boot:spring-boot-starter-opentelemetry` y, en `test`, `io.opentelemetry:opentelemetry-sdk-testing`. Conservar `spring-boot-starter-jdbc`, `spring-boot-starter-flyway`, `flyway-database-postgresql` y `postgresql` (`runtime`), y cambiar el comentario "JDBC persistence (ADR-0011)" para que diga que JDBC es solo para Flyway (ADR-0041). No subir ninguna versión existente.
- [X] T003 Añadir a `shoplab-service-template/src/test/java/com/shoplab/template/support/TestDatabase.java` un método estático `register(DynamicPropertyRegistry)` que fije `spring.r2dbc.url` (`r2dbc:postgresql://<host>:<puerto>/<base>` del contenedor), `spring.r2dbc.username`, `spring.r2dbc.password`, `spring.flyway.url` (la URL JDBC), `spring.flyway.user` y `spring.flyway.password`, y usarlo en `shoplab-service-template/src/test/java/com/shoplab/template/ServiceSmokeTest.java` en lugar de las tres propiedades `spring.datasource.*`.

---

## Phase 2: `shoplab-service-template` — US1, arranca con acceso reactivo (P1) 🎯 MVP

**Goal**: un servicio generado migra con Flyway, consulta por R2DBC en su esquema y arranca con `docker compose up`.

**Independent Test**: `./mvnw verify` y el paso 2 del [quickstart](quickstart.md).

- [X] T004 [P] [US1] Crear `shoplab-service-template/src/test/java/com/shoplab/template/persistence/R2dbcPersistenceIntegrationTest.java` (`@SpringBootTest` con `TestDatabase.register`) que compruebe: (a) `template.flyway_schema_history` tiene la versión `1` con éxito; (b) `SHOW search_path` por `DatabaseClient` contiene `template` y `public`; (c) insertar y leer una fila de `service_entity` sin cualificar el esquema; (d) `ApplicationContext.getBeansOfType(DataSource.class)` está vacío; (e) `R2dbcProperties.getPool()` tiene `initialSize` 2, `maxSize` 10, `maxIdleTime` 10 min, `maxAcquireTime` 5 s y `validationQuery` `SELECT 1`.
- [X] T005 [P] [US1] Crear `shoplab-service-template/src/test/resources/db/vector-check/V2__create_vector_extension.sql` (`CREATE EXTENSION IF NOT EXISTS vector SCHEMA public;`) y `shoplab-service-template/src/test/java/com/shoplab/template/persistence/FlywayBeforePoolIntegrationTest.java`: en `@DynamicPropertySource` crear por JDBC una base nueva y vacía en el contenedor de `TestDatabase`, apuntar a ella R2DBC y Flyway, fijar `spring.flyway.locations=classpath:db/migration/template,classpath:db/vector-check` y `spring.r2dbc.pool.initial-size=2`; la prueba enlaza un `float[]` en `SELECT CAST(:v AS public.vector) AS v` con `DatabaseClient`, lo lee como `float[]` y comprueba que es igual.
- [X] T006 [US1] Ejecutar T004 y T005 y confirmar que fallan; después cambiar `shoplab-service-template/src/main/resources/application.yml` según [contracts/configuration.md](contracts/configuration.md): quitar `spring.datasource.*`; añadir `spring.r2dbc.*` (URL, credenciales, `properties.schema: ${SERVICE_SCHEMA:template},public` y el pool); añadir `spring.flyway.url/user/password`; cambiar `management.endpoint.health.group.readiness.include` a `readinessState,r2dbc` (con `db` no arranca); añadir `management.otlp.metrics.export.enabled: false`. **No declarar** `management.opentelemetry.tracing.export.otlp.endpoint`. Conservar el resto. T004, T005 y `ServiceSmokeTest` en verde.
- [X] T007 [US1] Crear `shoplab-service-template/compose.yaml` con dos servicios: `postgres` (`pgvector/pgvector:0.8.7-pg16`; base, usuario y contraseña `shoplab` / `shoplab` / `change-me-local-only`; puerto `${POSTGRES_PORT:-5432}:5432`; healthcheck `pg_isready`) y `service` (`build` con el `Dockerfile` y `secrets: [github_token]`; puerto `${SERVICE_PORT:-8080}:8080`; `POSTGRES_URL=jdbc:postgresql://postgres:5432/shoplab`, `R2DBC_URL=r2dbc:postgresql://postgres:5432/shoplab`, `POSTGRES_USER`, `POSTGRES_PASSWORD`; `depends_on` con `service_healthy`; healthcheck `wget -q --spider http://127.0.0.1:8080/actuator/health/readiness`), y `secrets.github_token.environment: GITHUB_TOKEN`. Ningún token ni secreto real en el archivo.
- [X] T008 [US1] Copiar la rama de `shoplab-service-template` a una carpeta temporal y ejecutar el paso 2 de `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/quickstart.md` (arranque, readiness, métricas, historial de Flyway, sin exportación OTLP y 503 con la base parada); anotar órdenes y salidas en `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md`.

**Checkpoint**: el servicio generado funciona en local.

---

## Phase 3: `shoplab-service-template` — US2, salud y pool (P1)

**Goal**: la salud refleja la base reactiva y el pool se puede medir. El panel va en `shoplab-helpdesk` (T023).

**Independent Test**: las dos pruebas de esta fase.

- [X] T009 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseHealthAndMetricsTest.java` (puerto aleatorio, `management.endpoint.health.show-components=always`): `/actuator/health` incluye `components.r2dbc` en `UP` y no incluye `db`; `/actuator/health/readiness` responde 200; `/actuator/prometheus` contiene `r2dbc_pool_acquired_connections`, `r2dbc_pool_idle_connections` y `r2dbc_pool_pending_connections`. Si el contexto de prueba desactiva la exportación de métricas, anotar la clase para activarla en vez de cambiar `application.yml`.
- [X] T010 [P] [US2] Crear `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseUnavailableReadinessTest.java`: Flyway apunta a `TestDatabase` y `spring.r2dbc.url` a `r2dbc:postgresql://localhost:1/shoplab`; `/actuator/health/readiness` responde 503 y `/actuator/health/liveness` 200. La configuración que las hace pasar es la de T006.

---

## Phase 4: `shoplab-service-template` — US3, seguir una petición hasta la base (P2)

**Goal**: `requestId` y `traceId` en los logs de cualquier hilo y un span por consulta, sin exportarlos.

**Independent Test**: `DatabaseCorrelationTracingTest`. No hay interfaz donde ver los spans.

- [X] T011 [US3] Crear `shoplab-service-template/src/test/java/com/shoplab/template/observability/DatabaseCorrelationTracingTest.java` (`@SpringBootTest` con puerto aleatorio y `TestDatabase.register`, porque ejecuta SQL contra PostgreSQL) con: un `@TestConfiguration` que publique un `RouterFunction` en `/test/query` que ejecute `SELECT CAST(:v AS text)` con `DatabaseClient` y escriba un log en el `doOnNext` posterior, y un bean `SpanProcessor` = `SimpleSpanProcessor` sobre `InMemorySpanExporter`; `management.tracing.sampling.probability=1.0`; un appender de Logback que llame a `prepareForDeferredProcessing()` al recibir cada evento. Comprobar: (a) enviando `traceparent` y `X-Request-Id`, el log tiene ese `requestId` y ese `traceId`; (b) hay un span de la consulta en la misma traza, descendiente del de la petición, y ningún atributo contiene el valor enlazado; (c) dos peticiones concurrentes no cruzan sus `requestId`; (d) un log fuera de una petición no tiene `requestId`. Confirmar que falla en (a).
- [X] T012 [P] [US3] Crear `shoplab-service-template/src/main/java/com/shoplab/template/shared/config/ReactorContextConfig.java`: `@Configuration` que en `@PostConstruct` registre `new Slf4jThreadLocalAccessor("requestId")` en `ContextRegistry.getInstance()` (mismo patrón que `shoplab-retrieval-service`).
- [X] T013 [US3] Cambiar `shoplab-service-template/src/main/java/com/shoplab/template/shared/filter/CorrelationFilter.java`: quitar el `MDC.put` de `doOnEach` y el `MDC.remove` de `doFinally`; en `contextWrite` añadir `requestId` y `Slf4jThreadLocalAccessor.KEY` con `Map.of("requestId", id)`; conservar la cabecera de respuesta. T011 y `ServiceSmokeTest` en verde.

---

## Phase 5: `shoplab-service-template` — cierre

- [X] T014 Actualizar `shoplab-service-template/README.md`: persistencia R2DBC con Flyway en JDBC (ADR-0041) en lugar de "persistencia JDBC (ADR-0011)"; tabla de variables de [contracts/configuration.md](contracts/configuration.md); `docker compose up` con `GITHUB_TOKEN`; trazas creadas y no exportadas, y cómo activarlas; en "Crear un servicio", cambiar también `compose.yaml` y la base de `R2DBC_URL` y `POSTGRES_URL`; la regla "ningún bean adquiere una conexión mientras arranca".
- [X] T015 En `shoplab-service-template`, ejecutar `./mvnw -B -ntp verify` (JaCoCo >= 80 %, Checkstyle, PMD), `./mvnw dependency:tree` para confirmar las versiones del BOM, `GITHUB_TOKEN=... docker build --secret id=github_token,env=GITHUB_TOKEN .` y `git status`; anotar resultados en `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md`.

---

## Phase 6: `shoplab-infra` — US4, variables en dev (P2)

**Goal**: `dev` declara `R2DBC_URL` sin cambiar lo que usan los servicios JDBC.

**Independent Test**: paso 4 del [quickstart](quickstart.md). **Al fusionar se reinician los cuatro servicios en `dev`.**

- [X] T016 Crear la rama `feature/LAB-134-r2dbc-service-template` desde `origin/main` en un worktree de `shoplab-infra` (sin tocar los cambios locales del checkout principal) y guardar fuera del repositorio el render de referencia: `kustomize build` de `shoplab-infra/apps/{eval,catalog,chat,retrieval}-service/overlays/dev`.
- [X] T017 [US4] En `shoplab-infra/apps/_template/base/kustomization.yaml`, añadir un `configMapGenerator` `SERVICE_NAME-config` con `MANAGEMENT_ENDPOINT_HEALTH_PROBES_ENABLED=true`, `POSTGRES_URL=jdbc:postgresql://postgres:5432/DB_NAME`, `R2DBC_URL=r2dbc:postgresql://postgres:5432/DB_NAME` y `POSTGRES_USER=DB_NAME`, con un comentario que explique `DB_NAME` (nombre corto, p. ej. `eval`).
- [X] T018 [US4] En `shoplab-infra/apps/_template/base/deployment.yaml`, sustituir las tres variables `SPRING_DATASOURCE_*` por `envFrom` con `configMapRef: SERVICE_NAME-config` y `secretRef: SERVICE_NAME-db`; conservar `SPRING_PROFILES_ACTIVE`, `SPRING_APPLICATION_NAME`, sondas y recursos.
- [X] T019 [US4] En `shoplab-infra/apps/_template/base/externalsecret.yaml`, alinear con los servicios reales: `apiVersion: external-secrets.io/v1`, `secretStoreRef` `aws-secrets-manager`, nombre y destino `SERVICE_NAME-db`, y una sola clave `POSTGRES_PASSWORD` desde `/shoplab/dev/DB_NAME-db-password`.
- [X] T020 [P] [US4] Añadir `- R2DBC_URL=r2dbc:postgresql://postgres:5432/eval` tras `POSTGRES_URL` en `shoplab-infra/apps/eval-service/base/kustomization.yaml`, y lo equivalente con `catalog`, `chat` y `retrieval` en `shoplab-infra/apps/catalog-service/base/kustomization.yaml`, `shoplab-infra/apps/chat-service/base/kustomization.yaml` y `shoplab-infra/apps/retrieval-service/base/kustomization.yaml`. No cambiar ninguna otra clave.
- [X] T021 [US4] Validar en `shoplab-infra`: `kustomize build apps/_template/base`; renderizar los cuatro overlays y comparar con la referencia de T016 (solo cambian `R2DBC_URL`, el nombre con hash del `ConfigMap` y sus referencias); `make check`. Anotar en `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md`.

---

## Phase 7: `shoplab-helpdesk` — US2, panel y documentación

- [X] T022 En `shoplab-helpdesk`: la spec se revisa en un PR propio. Si ya está fusionado, recrear `feature/LAB-134-r2dbc-service-template` desde `origin/main`; si sigue abierto, continuar en la rama. Hacerlo antes de editar `shoplab-helpdesk/infra/observability/dashboards/jvm.json`.
- [X] T023 [US2] Añadir en `shoplab-helpdesk/infra/observability/dashboards/jvm.json` un panel `timeseries` con `id` 7, título "Pool R2DBC", `gridPos` `{x: 0, y: 24, w: 24, h: 8}`, datasource `${datasource}` y tres consultas `sum by (instance) (<métrica>{application="$application"})` para `r2dbc_pool_acquired_connections` ("adquiridas"), `r2dbc_pool_idle_connections` ("ociosas") y `r2dbc_pool_pending_connections` ("pendientes"), con una descripción que diga que un servicio JDBC sale sin datos. Validar con `bash infra/observability/check-dashboards.sh` y `kubectl kustomize infra/observability`.
- [X] T024 [P] [US2] Actualizar la fila `ShopLab · JVM` de la tabla de dashboards en `shoplab-helpdesk/docs/observabilidad.md` con el panel del pool.
- [X] T025 [P] Actualizar `shoplab-helpdesk/docs/fases/F5-creacion-de-servicios-desde-plantilla.md`: la persistencia pasa a R2DBC con Flyway en JDBC (ADR-0041), con las variables nuevas, el `compose.yaml` de la plantilla, las trazas sin exportar y la base `apps/_template` de `shoplab-infra`.

---

## Phase 8: entrega y comprobación de entorno

- [X] T026 Completar `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md` con cada criterio de aceptación de LAB-134 y la prueba o el paso que lo demuestra, confirmar que no hay cambios en ningún repositorio `shoplab-*-service` de los que corren en `dev` y marcar estas tareas.
- [X] T027 Con permiso del usuario, abrir los PR en orden `shoplab-service-template` → `shoplab-infra` → `shoplab-helpdesk`, con título `feat(<ámbito>): [LAB-134] <descripción>`, y avisar en el de `shoplab-infra` de que reinicia `eval`, `catalog`, `chat` y `retrieval` en `dev`.
- [ ] T028 Tras fusionar `shoplab-infra`, ejecutar `make up` en `shoplab-helpdesk` y comprobar con `kubectl -n shoplab-dev get pods` que los cuatro servicios quedan listos con `R2DBC_URL` en su `ConfigMap`; anotar en `shoplab-helpdesk/specs/LAB-134-r2dbc-service-template/validation.md`. Si alguno no arranca, revertir el commit de `shoplab-infra`.

---

## Dependencies & Execution Order

- **Fase 1** (T001 → T002 → T003) bloquea las fases 2 a 5.
- **US1** (fase 2) bloquea US2 y US3: T006 es la configuración que usan sus pruebas.
- **US2** (fase 3) y **US3** (fase 4) son independientes entre sí; T023 usa los nombres de métrica que fija T009.
- **US4** (fase 6) no depende del código; va segunda en el merge.
- **Fase 7** puede editarse en paralelo, pero se fusiona la última.
- T028 exige T027 fusionado.

## Parallel Opportunities

- US1: T004 y T005. US2: T009 y T010. US3: T012 mientras se escribe T011.
- T020 (cuatro archivos) y T024 con T025.
- Las fases 6 y 7 pueden hacerse a la vez que las de la plantilla.

## Implementation Strategy

1. **MVP**: fases 1 y 2 (un servicio generado funciona en local con R2DBC).
2. Añadir salud y métricas (fase 3) y correlación (fase 4); cerrar la plantilla.
3. Infra, panel y documentación; fusionar en orden y comprobar con `make up`.
