# Validación: R2DBC configurado de serie en la plantilla de servicio

Comprobaciones del 2026-12-13 en Windows 11, JDK 21, Docker 29.6.1 y Compose 5.3.0.

PR en orden de merge: [shoplab-service-template#8](https://github.com/leandroAmariles/shoplab-service-template/pull/8),
[shoplab-infra#70](https://github.com/leandroAmariles/shoplab-infra/pull/70) y
[shoplab-helpdesk#253](https://github.com/leandroAmariles/shoplab-helpdesk/pull/253), que trae este
archivo.

## Línea base (T001)

`./mvnw -B -ntp verify` sobre `902972e`, sin cambios: 12 pruebas, 0 fallos; cobertura de líneas 94,0 % (47 de 50);
Checkstyle y PMD sin violaciones.

## Pruebas antes del cambio

| Fase | Resultado sin la implementación |
| --- | --- |
| US1 (T006) | 9 de 9 con error: el contexto no arranca (`Health contributor 'db' ... does not exist`) |
| US3 (T011) | 2 de 4 fallan: el log tiene `traceId` pero no `requestId`, y en las peticiones concurrentes tampoco. El span de la consulta y el log sin `requestId` fuera de petición ya pasaban |

`FlywayBeforePoolIntegrationTest` detecta lo que dice detectar: con una estrategia temporal que abre las conexiones del
pool antes de migrar, falla con `Cannot encode parameter of type ... [F`. La estrategia no se conserva.

## Plantilla (T015)

- `./mvnw -B -ntp verify`: 25 pruebas, 0 fallos; cobertura de líneas 95,7 % (44 de 46); Checkstyle y PMD sin violaciones.
- Versiones del BOM (`dependency:tree`): `spring-boot-starter-data-r2dbc` 4.1.2, `r2dbc-postgresql` 1.1.3,
  `r2dbc-pool` 1.0.2, `r2dbc-proxy` 1.1.7, `opentelemetry-sdk-testing` 1.62.0.
- `docker build --secret id=github_token,env=GITHUB_TOKEN .`: correcto. El CI de la plantilla no construye la imagen
  (`publish-image: false`), así que esta comprobación es solo local. La orden suelta se ejecutó antes de fijar `scram`; la
  repetición de T008 construye la imagen con el mismo `Dockerfile` y el `pom.xml` final.
- `git status`: limpio.

## Desviación de la spec: `scram` 3.3 (FR-001 y FR-015)

La CI de `shoplab-service-template#8` falló en el escaneo Trivy: `r2dbc-postgresql` 1.1.3, la última publicada, trae
`com.ongres.scram:scram-client` y `scram-common` 3.2, con CVE-2026-53712 (HIGH). El `pom.xml` de la plantilla fija ambos
a **3.3** con `dependencyManagement` y un comentario para quitarlo cuando el driver o el BOM traigan 3.3 o posterior. Se
aparta de "versiones del BOM, sin fijar ninguna a mano" (FR-001) y de no subir versiones (FR-015 y el plan); lo decidió
el usuario, sin `.trivyignore`.

Con el ajuste: `verify` con 25 pruebas y 0 fallos, `trivy fs` sin hallazgos HIGH ni CRITICAL, T008 repetido con los
mismos resultados (salud, pool, migración, sin exportación y `503` sin base) y la CI del PR en verde.

**LAB-136 a LAB-140 necesitarán el mismo ajuste** al añadir `r2dbc-postgresql`.

## Servicio en local (T008)

Copia de la rama en una carpeta temporal, proyecto de compose `lab134-quickstart`, `SERVICE_PORT=8090`,
`POSTGRES_PORT=5434` y `GITHUB_TOKEN` solo en el entorno de la orden, como secreto de construcción.

| Orden | Salida |
| --- | --- |
| `docker compose up -d --wait --build` | `postgres` y `service` en `healthy` |
| `curl .../actuator/health/readiness` | `{"status":"UP"}` |
| `curl .../actuator/prometheus` | `r2dbc_pool_acquired_connections` 0, `idle` 2, `pending` 0, `allocated` 2, `max_allocated` 10 |
| `select version, success from template.flyway_schema_history` | versión `1` con éxito (y la fila de creación del esquema) |
| Petición con `X-Request-Id: lab134-quickstart` | el log lleva ese `requestId`, `traceId` y `spanId` |
| `docker compose logs service \| grep -ciE 'otlp\|failed to export'` | `0` |
| `docker compose stop postgres` | readiness `503`, liveness `200` |
| `docker compose down -v --rmi local` | se borran solo los contenedores, la red y la imagen de este proyecto |

## Casos límite sin tarea propia

- Base inaccesible al arrancar (`java -jar` con las dos URL a un puerto cerrado): el proceso termina con código 1 por
  `FlywaySqlUnableToConnectToDbException` y no llega a arrancar.
- Pool agotado (prueba temporal, `max-size` 1 y `max-acquire-time` 1 s): la segunda petición recibe `500`
  `TMPL_GE_99999` del manejador central, con `Connection acquisition timed out after 1000ms` en el log. La prueba no se
  conserva.

## `shoplab-infra` (T021)

- `kustomize build apps/_template/base`: genera el `ConfigMap` con `POSTGRES_URL`, `R2DBC_URL` y `POSTGRES_USER`, y el
  `ExternalSecret` `v1` contra `aws-secrets-manager`.
- Overlays `dev` de `eval`, `catalog`, `chat` y `retrieval` frente al render de `main`: solo cambian `R2DBC_URL`, el
  nombre con hash del `ConfigMap` y su referencia.
- `make check` se detiene en `check-tools`: faltan `kubeconform`, `yq` y `promtool`. Uno a uno pasan `fmt-check`,
  `validate`, `lint`, `pins`, `tf-test` y `test-ci-scripts`; no se completaron `kustomize`, `policies`, `test-policies`,
  `prom-rules` ni `trivy`.
- La CI del PR omite `static`, `kustomize` y `plan` porque no cambian `terraform/` ni `k8s/`; pasan `changes`, `trivy`,
  `pr-title` y `ci-gate`.

## Panel y documentación (T023 a T025)

`bash infra/observability/check-dashboards.sh`: 3 dashboards válidos. `kubectl kustomize infra/observability`: correcto
e incluye el panel "Pool R2DBC".

## Criterios de aceptación (T026)

| Criterio | Cómo se demuestra |
| --- | --- |
| US1-1: migra en el esquema del servicio y lo registra | `R2dbcPersistenceIntegrationTest`; historial en T008 |
| US1-2: tablas sin cualificar y `public` disponible | `R2dbcPersistenceIntegrationTest` (`search_path`, escritura y lectura) |
| US1-3: sin `DataSource` para la aplicación | `R2dbcPersistenceIntegrationTest.offersNoJdbcDataSourceToTheApplication` |
| US1-4: la migración termina antes de la primera conexión | `FlywayBeforePoolIntegrationTest` |
| US1-5: `docker compose up` arranca, migra y queda sano | T008 |
| US2-1: la salud incluye la base reactiva | `DatabaseHealthAndMetricsTest` |
| US2-2: readiness no disponible sin base | `DatabaseUnavailableReadinessTest`; T008 |
| US2-3: métricas del pool | `DatabaseHealthAndMetricsTest`; T008 |
| US2-4: panel con las tres series | T023. **No se ha visto en Grafana** (paso 5 del quickstart, opcional) |
| US3-1: el log lleva `requestId` y traza | `DatabaseCorrelationTracingTest` |
| US3-2: span de la consulta sin valores | `DatabaseCorrelationTracingTest` |
| US3-3: sin cruces entre peticiones concurrentes | `DatabaseCorrelationTracingTest` (50 peticiones a la vez) |
| US4-1: `R2DBC_URL` sin cambiar las variables JDBC | T021 |
| US4-2: `make up` deja los servicios sanos | T028 (más abajo): los cuatro servicios quedan listos |

No hay cambios en ningún repositorio `shoplab-*-service`.

## Despliegue en `dev` (T028)

Del 2026-12-19, con los tres PR fusionados (`shoplab-infra#70` el último, a las 13:37Z) y el clúster de `dev` detenido
desde antes: al reanudarlo, Argo CD sincronizó `main` y reinició los cuatro servicios.

- **Cómo se ejecutó**: `make -C shoplab-infra up`, desde el checkout de infra que guarda el estado del entorno, y no
  `make up` de `shoplab-helpdesk`. Su paso previo `deps` habría recreado `shoplab-postgres-1` y `shoplab-ollama-1`, que
  el compose del usuario tenía en marcha, y cambiado Ollama de 0.40.8 a 0.40.16. Se omitió para no reiniciar su base ni
  sus servicios; las bases ya existían. Los túneles de 8080 y 4000 no se abrieron: esos puertos los ocupa ese compose.
  Los pods se comprobaron con el kubeconfig del entorno.
- **Servicios** (`kubectl -n shoplab-dev get pods` y `wait --for=condition=Available`):

| Servicio | Pod | Listo | Reinicios | `ConfigMap` | `R2DBC_URL` |
| --- | --- | --- | --- | --- | --- |
| `eval-service` | `eval-service-bc79dfc65-prhj7` | 1/1 | 0 | `eval-service-config-9g69g9m8bd` | `r2dbc:postgresql://postgres:5432/eval` |
| `catalog-service` | `catalog-service-7b9bdfbb97-nxmpz` | 1/1 | 0 | `catalog-service-config-788948hcgh` | `r2dbc:postgresql://postgres:5432/catalog` |
| `chat-service` | `chat-service-6fd9ff988c-bqfg9` | 1/1 | 0 | `chat-service-config-bbdd2gm2t2` | `r2dbc:postgresql://postgres:5432/chat` |
| `retrieval-service` | `retrieval-service-6c4fc5f44b-wbhf8` | 1/1 | 0 | `retrieval-service-config-bf8kkmfgg9` | `r2dbc:postgresql://postgres:5432/retrieval` |

  Los nombres con hash de los `ConfigMap` coinciden con los del render de `shoplab-infra#70`. Las `Application` de
  los cuatro están `Synced` y `Healthy`.
- **Fuera del alcance, solo como estado**: tras reanudar el clúster, `litellm` tardó en quedar listo (pasó de `0/1` a
  `1/1`) y `shoplab-root` figuraba `Degraded` y `shoplab-dev` `Progressing` en la primera consulta. No se investigó.

## Notas

- T022: la rama de este PR es `docs/LAB-134-r2dbc-service-template` porque la `feature/...` la ocupaba el worktree de la
  spec. Está basada en `main` con el PR #251 ya fusionado.
