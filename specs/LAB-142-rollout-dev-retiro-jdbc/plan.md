# Implementation Plan: Activar R2DBC en `dev` y retirar JDBC

**Branch**: `feature/LAB-142-rollout-dev-retiro-jdbc` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

## Summary

Dos fases separadas por una puerta. La **Fase A** cambia en `dev` el modo de cada servicio con un commit de
`shoplab-infra`, prueba una vez la vuelta atrás y archiva evidencia de una ventana de observación. La **Fase B**, solo
tras la puerta G-B, borra el camino JDBC con una release por servicio y después limpia infra, Compose, plantilla y
documentación. Decisiones en [research.md](research.md).

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1 (cuatro servicios y plantilla); YAML de Kustomize (`shoplab-infra`)

**Primary Dependencies**: se quedan Spring Data R2DBC, `r2dbc-postgresql`, `r2dbc-pool`, `r2dbc-proxy`, Flyway y el
driver `postgresql`; se va `spring-boot-starter-jdbc` (y con él HikariCP)

**Storage**: PostgreSQL 16 + pgvector; sin cambios de esquema

**Testing**: JUnit 5, Testcontainers, `StepVerifier`, BlockHound, ArchUnit; en `dev`, consultas y registros de solo
lectura

**Target Platform**: clúster local de `dev` (k3s sobre Floci, Argo CD) y Compose multi-repo (LAB-110)

**Project Type**: varios repositorios de servicios web más infraestructura

**Performance Goals**: ninguno propio; la puerta usa el resultado de LAB-141 (≤ +10 %)

**Constraints**: nodo de `dev` pequeño (`maxSurge: 0`: cada cambio de modo implica un corte breve); Prometheus guarda
6 h; sin Loki ni receptores de alertas; sin `kubectl delete`

**Scale/Scope**: 4 servicios, 1 plantilla, `shoplab-infra`, `shoplab-helpdesk`

## Constitution Check

| Principio | Cumplimiento |
| --- | --- |
| II. Hexagonal | Se borran adaptadores; puertos, casos de uso y controladores no cambian |
| III. Errores tipados | La traducción de errores de los adaptadores R2DBC no cambia |
| IV. Test-first y cobertura | Lo que solo cubrían las pruebas JDBC se traslada antes de borrar (FR-016) |
| V. Evaluación RAG | La recuperación no cambia de comportamiento; CI de evaluación en el PR de `retrieval-service` si aplica |
| VI. Observabilidad y secretos | La evidencia se sanea; ningún token se lee ni se guarda |
| VII. Simplicidad y decisiones | Sin ADR nuevo (ejecuta ADR-0041); sin automatización nueva para la observación |
| Entorno local | Sigue levantando con `make up` |

Resultado: **PASS**, antes y después del diseño. Sin desviaciones.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-142-rollout-dev-retiro-jdbc/
├── spec.md, plan.md, research.md, data-model.md, quickstart.md, tasks.md
├── contracts/observation-evidence.md   # operaciones, consultas, comandos y veredicto
├── contracts/infra-commits.md          # forma de cada commit de dev
├── checklists/requirements.md
└── evidence/                           # se crea al implementar la Fase A
```

### Source Code

```text
shoplab-infra/apps/<servicio>/base/kustomization.yaml        # modo (Fase A) y retirada de la variable (Fase B)

shoplab-<servicio>-service/
├── pom.xml                                                   # sin spring-boot-starter-jdbc
├── src/main/java/.../infrastructure/…/persistence/jdbc/      # se borra
├── src/main/java/.../shared/infrastructure/out/blocking/     # se borra
├── src/main/java/.../config/PersistenceProperties.java       # se borra
├── src/main/java/.../shared/config/DatabaseConfig.java       # pasa a .../shared/config/flyway/ (no en catalog)
├── src/main/resources/application.yml                        # sin modo ni ajustes de Hikari
└── src/test/java/                                            # fuera las pruebas del modo jdbc

shoplab-service-template/    # README, dependencia de Flyway
shoplab-helpdesk/            # infra/docker-compose.yml, infra/.env.example, docs/
```

**Structure Decision**: no se crea estructura nueva salvo el paquete `flyway`, que la regla de arquitectura ya permite.

## Orden de merge

**Fase A** (un PR por línea; cada fusión en `shoplab-infra` es ASK-1):

1. `shoplab-helpdesk`: PR de esta spec.
2. `shoplab-infra`: activar `eval-service` → volver a `jdbc` (ASK-2) → reactivar.
3. `shoplab-infra`: activar `catalog-service`, luego `chat-service`, luego `retrieval-service`.
4. `shoplab-helpdesk`: PR con la evidencia de la Fase A.

**Puerta G-B** (ASK-4).

**Fase B**, por cada servicio en el orden `eval` → `catalog` → `chat` → `retrieval`, sin empezar el siguiente hasta
comprobar el anterior:

1. Repositorio del servicio: PR de retirada (`feat(persistence)!: …`).
2. Repositorio del servicio: PR de release (ASK-5); el bot fija la imagen nueva en `shoplab-infra`.
3. `shoplab-infra`: quitar `SHOPLAB_PERSISTENCE_MODE` (ASK-1).
4. `shoplab-helpdesk`: subir la imagen en Compose y quitar la variable de modo si existe.

Al final: `shoplab-service-template` y el PR de documentación de `shoplab-helpdesk`.

## Riesgos

| Riesgo | Mitigación |
| --- | --- |
| Borrar el camino de vuelta antes de tiempo | Puerta G-B explícita (FR-012); las tareas de la Fase B quedan bloqueadas por ella |
| La ventana "sin errores" está vacía por falta de tráfico | Lista de operaciones obligatorias (FR-009) |
| Se pierden registros o métricas al apagar el clúster | Captura cada 6 h y al cierre (FR-011) |
| La release de retirada no se publica | Tipo `feat!`: `refactor` no genera release |
| Tras borrar, `DatabaseConfig` hace fallar la regla ArchUnit | Moverla al paquete `flyway` |
| Se borra cobertura junto con las pruebas JDBC | Tarea de traslado previa por servicio |
| Fallo después de la Fase B | Revertir el commit de despliegue del bot; no hay migraciones |

## Complexity Tracking

Sin desviaciones que justificar.
