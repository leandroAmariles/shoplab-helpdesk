# Research: LAB-134

Comprobado el 2026-12-13 contra `origin/main` de `shoplab-service-template` (`902972e`, Spring Boot 4.1.2),
`shoplab-infra` (`098c5bd`) y los jar de Spring Boot 4.1.2, `r2dbc-pool` 1.0.2 y `r2dbc-postgresql` 1.1.3, resueltos en
un proyecto temporal con el `pom.xml` de la plantilla (sin `shoplab-contracts`).

## D-1. Dependencias y versiones

- **Decisión**: `spring-boot-starter-data-r2dbc`, `org.postgresql:r2dbc-postgresql`, `io.r2dbc:r2dbc-pool`,
  `io.r2dbc:r2dbc-proxy` y `spring-boot-starter-opentelemetry`; en pruebas, `opentelemetry-sdk-testing`. Sin versiones
  en el `pom.xml`.
- **Verificado**: el BOM resuelve driver 1.1.3, pool 1.0.2, proxy 1.1.7 y OpenTelemetry 1.62.0.
- **JDBC**: `spring-boot-starter-flyway` solo trae `spring-boot-flyway`, no JDBC. Por eso se conservan
  `spring-boot-starter-jdbc` y `org.postgresql:postgresql` (Flyway), con un comentario que lo diga.
- **Alcance del driver reactivo**: `compile`, no `runtime`: LAB-137 y LAB-139 usarán `cancelRequest()` y no deberían
  tocar el `pom.xml`.

## D-2. Flyway separado y sin bean `DataSource`

- **Decisión**: `spring.flyway.url/user/password` y ningún `spring.datasource.*`.
- **Motivo**: con un `ConnectionFactory` presente, Spring Boot no crea el `DataSource` (comprobado en LAB-133). Con
  `spring.flyway.url`, Flyway crea el suyo para migrar y no lo registra como bean.
- **Descartado**: declarar un bean `DataSource`; es lo que necesitan los servicios que conservan el adaptador JDBC
  (LAB-136 a LAB-140), no un servicio nuevo.

## D-3. Flyway antes de la primera conexión del pool

- **Hallazgo**: la autoconfiguración solo construye `ConnectionPool`; ni ella ni el constructor llaman a `warmup()`,
  así que las conexiones de `initial-size` se abren en la primera adquisición. Las métricas, la salud y el proxy de
  observación no adquieren conexiones al arrancar. Flyway migra mientras se crea el contexto, antes de abrir el puerto.
- **Decisión**: no añadir ningún mecanismo de orden; fijarlo con una prueba que parte de una base vacía, crea la
  extensión `vector` en una migración de prueba, usa `initial-size` 2 y después escribe y lee un `float[]`. Si algún día
  algo abre una conexión antes de tiempo, la conexión no tiene el códec y la prueba falla.
- **Regla para los servicios**: ningún bean adquiere una conexión mientras se crea el contexto.

## D-4. `search_path`

- **Decisión**: `spring.r2dbc.properties.schema: ${SERVICE_SCHEMA:template},public`.
- **Verificado**: el driver envía `schema` como parámetro de arranque `search_path`.
- **Motivo**: ADR-0041 (el tipo `vector` y sus operadores viven en `public`). Las tablas sin cualificar se resuelven en
  el esquema del servicio, como en las migraciones.
- **Descartado**: confiar en el `search_path` del rol; en local el rol `shoplab` no apunta al esquema del servicio.

## D-5. Pool

| Propiedad | Valor | Defecto de Boot | Motivo |
| --- | --- | --- | --- |
| `initial-size` | 2 | 10 | El nodo de `dev` es pequeño y PostgreSQL admite 100 conexiones para todos |
| `max-size` | 10 | 10 | El mismo que hoy da Hikari |
| `max-idle-time` | 10m | 30m | Devolver antes las conexiones ociosas |
| `max-acquire-time` | 5s | sin límite | Un pool agotado debe fallar, no esperar para siempre |
| `validation-query` | `SELECT 1` | ninguna | La pide la historia |

Se cambian por entorno con el enlace estándar de Spring (`SPRING_R2DBC_POOL_MAX_SIZE`, etc.). No son valores medidos.

## D-6. Salud

- **Hallazgo**: el componente se llama `r2dbc` (bean `r2dbcHealthContributor`). Sin `DataSource` desaparece `db`, y el
  grupo `readiness` de la plantilla nombra `db`: Spring Boot rechaza el arranque si un grupo nombra algo que no existe.
- **Decisión**: `management.endpoint.health.group.readiness.include: readinessState,r2dbc`.

## D-7. Métricas del pool y panel

- **Verificado**: Boot enlaza `r2dbc.pool.{acquired,allocated,idle,pending,max.allocated,max.pending}` con unidad
  `connections` y la etiqueta `name`, también con el proxy de observación (desenvuelve `Wrapped`). En Prometheus:
  `r2dbc_pool_acquired_connections`, `r2dbc_pool_idle_connections`, `r2dbc_pool_pending_connections`.
- **Decisión**: un panel en `infra/observability/dashboards/jvm.json`, que ya filtra por `application` y describe un
  servicio. No cambia `kustomization.yaml`.
- **Límite**: Grafana es opcional y está apagado por defecto en `dev` (LAB-150); en local, el perfil `observability`
  recoge puertos fijos y no incluye un servicio generado.

## D-8. `requestId` en el MDC

- **Hallazgo**: la plantilla escribe el MDC a mano en `doOnEach` y no registra ningún `ThreadLocalAccessor`: en los
  hilos del driver no habría `requestId`, y el valor puede quedar puesto en un hilo que atienda otra petición.
- **Decisión**: el patrón que ya usan `retrieval-service` y `eval-service`: registrar
  `Slf4jThreadLocalAccessor("requestId")` y escribirlo en el contexto de Reactor desde el filtro; quitar el
  `MDC.put/remove` manual. `context-propagation` llega con el starter de trazas.

## D-9. Trazas

- **Decisión del usuario**: Micrometer Tracing con puente OpenTelemetry y `r2dbc-proxy`; exportación OTLP apagada por
  defecto; sin Langfuse ni almacén nuevo.
- **Cómo funciona**: con `r2dbc-proxy` en el classpath, Boot registra el listener de observación y cada consulta es una
  observación `r2dbc.query` (span y temporizador). Los parámetros no se incluyen
  (`management.observations.r2dbc.include-parameter-values=false`, el defecto); el texto SQL sí.
- **Apagado por defecto**: el exportador OTLP de trazas solo se crea si existe la propiedad
  `management.opentelemetry.tracing.export.otlp.endpoint`. **No se declara en `application.yml`**: una variable vacía ya
  contaría como presente. Se activa con `MANAGEMENT_OPENTELEMETRY_TRACING_EXPORT_OTLP_ENDPOINT`.
- **Métricas OTLP**: el starter trae `micrometer-registry-otlp`, que exporta por defecto a `localhost`; se apaga con
  `management.otlp.metrics.export.enabled: false`.
- **Muestreo**: se deja el defecto (0,1); el `traceId` está en los logs aunque la traza no se muestree. La prueba lo sube
  a 1.
- **Descartado**: exportar a Langfuse (es para trazas del modelo y es opcional desde LAB-150) y desplegar Tempo o Jaeger
  (amplía el alcance).
- **Sin ADR**: el principio VI de la constitución ya exige trazas; no cambia base de datos, mensajería ni límites.

## D-10. `docker compose` de un servicio generado

- **Decisión del usuario**: `compose.yaml` en la raíz de la plantilla, con `pgvector/pgvector:0.8.7-pg16` (la imagen de
  las pruebas y de `dev`) y el servicio construido con su `Dockerfile`. El token de GitHub Packages entra como secreto de
  construcción desde `GITHUB_TOKEN`. Puertos cambiables con `SERVICE_PORT` y `POSTGRES_PORT` para convivir con el compose
  de `shoplab-helpdesk`.

## D-11. `shoplab-infra`

- **Decisión del usuario**: `R2DBC_URL` en `apps/_template` y en la configuración de los cuatro servicios con base.
- **Hallazgo**: `apps/_template` declara `SPRING_DATASOURCE_*`, un `ExternalSecret` `v1beta1` contra un almacén
  `shoplab-secret-store` que no existe y una clave que no crea nadie. Un servicio generado con la plantilla nueva no
  arrancaría con eso. Se alinea **solo la parte de la base de datos** con la forma que usan los servicios reales.
- **Hallazgo**: el CI solo construye `k8s/overlays` y `k8s/argocd`; `apps/*` se comprueba con `kustomize build` a mano.
- **Efecto al fusionar**: `configMapGenerator` cambia el nombre del `ConfigMap`, así que los cuatro `Deployment` se
  reinician a la vez. `eval` y `catalog` usan `maxSurge: 0`; `chat` y `retrieval` levantan un pod más mientras tanto.
  Con Langfuse y Grafana apagados el nodo tiene margen (LAB-150).

## D-12. Qué no se hace

- Sin `shoplab.persistence.mode` ni adaptador JDBC en la plantilla: son de los servicios que migran.
- Sin `statement_timeout` ni `cancelRequest()`: los fija cada adaptador (ADR-0041). Para llegar a
  `PostgresqlConnection` desde el proxy habrá que desenvolver dos veces (pool y proxy); es nota para LAB-137 y LAB-139.
- Sin base de pruebas común ni reglas ArchUnit nuevas (LAB-135).
- Sin subir `shoplab-contracts`, ArchUnit, Checkstyle ni el parent, aunque haya ramas de Dependabot.
