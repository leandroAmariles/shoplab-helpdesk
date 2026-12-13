# Implementation Plan: R2DBC configurado de serie en la plantilla de servicio

**Branch**: `feature/LAB-134-r2dbc-service-template` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-134-r2dbc-service-template/spec.md`

## Summary

La plantilla pasa a acceder a la base por R2DBC (pool, `search_path`, salud y métricas) y deja JDBC solo para que Flyway
migre al arrancar, según ADR-0041. Gana trazado (spans por consulta, `traceId` y `requestId` en el MDC, exportación
apagada) y un `compose.yaml` propio. `shoplab-infra` declara `R2DBC_URL` y `shoplab-helpdesk` añade el panel del pool y
actualiza la documentación. Las decisiones están en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21 (plantilla); YAML de Kustomize y compose; JSON de Grafana.

**Primary Dependencies**: Spring Boot 4.1.2 (WebFlux, Actuator); nuevas, con versión del BOM:
`spring-boot-starter-data-r2dbc`, `r2dbc-postgresql` 1.1.3, `r2dbc-pool` 1.0.2, `r2dbc-proxy` 1.1.7,
`spring-boot-starter-opentelemetry`; `opentelemetry-sdk-testing` en pruebas.

**Storage**: PostgreSQL 16 con pgvector; un esquema por servicio; sin cambios de esquema.

**Testing**: JUnit 5, Testcontainers (`pgvector/pgvector:0.8.7-pg16`), `WebTestClient`; JaCoCo >= 80 %.

**Target Platform**: contenedor Linux; k3s local (`dev`) y Docker compose.

**Project Type**: plantilla de microservicio web reactivo, más manifiestos y observabilidad.

**Performance Goals**: ninguno en esta historia (se miden en LAB-141).

**Constraints**: ningún acceso JDBC fuera de Flyway; los servicios JDBC de `dev` siguen funcionando; sin subir versiones.

**Scale/Scope**: tres repositorios; sin endpoints HTTP nuevos.

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Resultado |
| --- | --- |
| I. Monolito modular primero | N/A: la extracción a servicios ya está decidida (ADR-0031) |
| II. Hexagonal y dominio puro | PASS: solo cambia configuración transversal (`shared`); ningún puerto ni dominio |
| III. Identificadores en inglés y errores tipados | PASS: sin códigos nuevos; los errores siguen en el `GlobalExceptionHandler` |
| IV. Pruebas primero y cobertura | PASS: cada comportamiento tiene su prueba antes del cambio; Testcontainers para la base |
| V. Evaluación RAG | N/A: no cambia recuperación, prompts ni modelos |
| VI. Observabilidad y secretos | PASS: aporta trazas, correlación y métricas; contraseñas por entorno, marcadores solo locales |
| VII. Simplicidad y decisiones documentadas | PASS: ADR-0041 cubre la persistencia; sin almacén de trazas ni mecanismo de orden propio |
| Arranque local de `shoplab-helpdesk` | PASS: su compose no cambia |

**Re-check tras el diseño**: sin cambios. No hay desviaciones que justificar.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-134-r2dbc-service-template/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/{configuration.md,observability.md}
├── checklists/requirements.md
├── tasks.md
└── validation.md          # lo crea la implementación
```

No hay `requests.http`: la historia no añade ni cambia endpoints.

### Source Code (tres repositorios)

```text
shoplab-service-template/
├── pom.xml
├── compose.yaml                                              # nuevo
├── README.md
├── src/main/resources/application.yml
├── src/main/java/com/shoplab/template/shared/config/ReactorContextConfig.java   # nuevo
├── src/main/java/com/shoplab/template/shared/filter/CorrelationFilter.java
└── src/test/
    ├── java/com/shoplab/template/ServiceSmokeTest.java
    ├── java/com/shoplab/template/support/TestDatabase.java
    ├── java/com/shoplab/template/persistence/R2dbcPersistenceIntegrationTest.java     # nuevo
    ├── java/com/shoplab/template/persistence/FlywayBeforePoolIntegrationTest.java     # nuevo
    ├── java/com/shoplab/template/observability/DatabaseHealthAndMetricsTest.java      # nuevo
    ├── java/com/shoplab/template/observability/DatabaseUnavailableReadinessTest.java  # nuevo
    ├── java/com/shoplab/template/observability/DatabaseCorrelationTracingTest.java    # nuevo
    └── resources/db/vector-check/V2__create_vector_extension.sql                      # nuevo

shoplab-infra/
├── apps/_template/base/{kustomization,deployment,externalsecret}.yaml
└── apps/{eval,catalog,chat,retrieval}-service/base/kustomization.yaml

shoplab-helpdesk/
├── infra/observability/dashboards/jvm.json
├── docs/observabilidad.md
├── docs/fases/F5-creacion-de-servicios-desde-plantilla.md
└── specs/LAB-134-r2dbc-service-template/
```

**Structure Decision**: la plantilla conserva su estructura; lo nuevo va en `shared/config`, como en
`retrieval-service` y `eval-service`.

## Repositorios, contratos y orden de merge

| Orden | Repositorio | Qué entrega | Efecto al fusionar |
| --- | --- | --- | --- |
| 1 | `shoplab-service-template` | Dependencias, configuración, trazado, compose y pruebas | Ninguno en `dev`: la plantilla no publica imagen |
| 2 | `shoplab-infra` | `R2DBC_URL` y la plantilla de manifiestos | **Toca la configuración de `eval`, `catalog`, `chat` y `retrieval` en `dev`: Argo CD reinicia los cuatro** |
| 3 | `shoplab-helpdesk` | Panel, documentación y esta spec | Argo CD sincroniza el panel; sale sin datos hasta que un servicio use R2DBC |

La spec se revisa antes en un PR propio de `shoplab-helpdesk`, solo documentación; el paso 3 es el PR de la
implementación.

No hay dependencia de compilación entre ellos. El orden es ese porque la infra describe lo que lee la plantilla y la
documentación describe las dos.

**Contratos compartidos afectados**: variables de entorno de persistencia
([configuration.md](contracts/configuration.md)), nombres de métricas y claves del MDC
([observability.md](contracts/observability.md)), la base `apps/_template` y el dashboard `shoplab-jvm`. No cambian
contratos HTTP, eventos ni `shoplab-contracts`.

## Riesgos

| Riesgo | Qué se hace |
| --- | --- |
| Reinicio simultáneo de cuatro servicios en un nodo pequeño | Comprobar con `make up` tras fusionar; con los componentes opcionales apagados hay margen (LAB-150). Vuelta atrás: revertir el commit de `shoplab-infra` |
| Algo abre una conexión antes de Flyway en un servicio futuro | Prueba `FlywayBeforePoolIntegrationTest` y regla 2 del contrato |
| El starter de trazas empieza a exportar sin querer | Métricas OTLP apagadas y endpoint de trazas sin declarar; lo comprueba el quickstart |
| El pool por defecto (10 por servicio) agota PostgreSQL al migrar todos | `initial-size` 2; revisar `max-size` con datos en LAB-141 |

## Complexity Tracking

Sin violaciones de la constitución.
