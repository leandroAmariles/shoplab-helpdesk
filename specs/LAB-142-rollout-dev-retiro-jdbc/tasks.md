# Tasks: Activar R2DBC en `dev` y retirar JDBC (LAB-142)

**Input**: [spec.md](spec.md), [plan.md](plan.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/), [quickstart.md](quickstart.md)

**Formato**: `[ID] [P?] [Story] descripción con ruta`. Cada ruta empieza por el nombre del repositorio. **ASK-n**
(tabla de la spec) significa: preguntar al usuario y esperar antes de hacer la tarea.

## Orden de merge

| # | Repositorio | PR | Tareas | Puerta |
| --- | --- | --- | --- | --- |
| 1 | `shoplab-helpdesk` | esta spec | — | — |
| 2-4 | `shoplab-infra` | activar `eval`, volver a `jdbc`, reactivar | T005-T007 | ASK-1, ASK-2 |
| 5-7 | `shoplab-infra` | activar `catalog`, `chat`, `retrieval` | T009-T011 | ASK-1 |
| 8 | `shoplab-helpdesk` | evidencia de la Fase A | T015 | — |
| — | — | **puerta G-B** | T016-T017 | **ASK-4** |
| 9-12 | `eval-service` → release → `shoplab-infra` → `shoplab-helpdesk` | retirada de `eval` | T018-T025 | ASK-5, ASK-1 |
| 13-16 | `catalog-service` → … | retirada de `catalog` | T026-T032 | ASK-5, ASK-1 |
| 17-20 | `chat-service` → … | retirada de `chat` | T033-T039 | ASK-5, ASK-1 |
| 21-24 | `retrieval-service` → … | retirada de `retrieval` | T040-T047 | ASK-5, ASK-1 |
| 25 | `shoplab-service-template` | alinear plantilla | T048-T049 | — |
| 26 | `shoplab-helpdesk` | documentación y cierre | T050-T055 | — |

---

# Fase A: activar (US1, US2, US3)

## Phase 1: Línea base (`shoplab-helpdesk`, bloquea toda la Fase A)

- [ ] T001 **ASK-3**. Levantar el entorno con `make up` en `shoplab-helpdesk/Makefile` y comprobar que las
  aplicaciones de Argo CD están `Synced`/`Healthy` y los cuatro servicios en `jdbc`; anotar versiones en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/baseline/versions.md`
- [ ] T002 [US3] Ejecutar en `jdbc` las operaciones de `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/contracts/observation-evidence.md`
  para los cuatro servicios (el token de guardado de `eval` lo aporta el usuario)
- [ ] T003 [US3] Capturar alertas, métricas, pods y registros de cada servicio en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/baseline/<servicio>/` y resumir
  los patrones `ERROR`/`WARN` en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/baseline/summary.md`
- [ ] T004 [US3] Confirmar contra el Prometheus real las series usadas y corregir lo que no exista en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/contracts/observation-evidence.md`

## Phase 2: US1 y US2 en `eval-service` (`shoplab-infra`)

- [ ] T005 [US1] **ASK-1**. Activar `r2dbc` en `shoplab-infra/apps/eval-service/base/kustomization.yaml` según
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/contracts/infra-commits.md`; comprobar modo, 0 migraciones y
  guardar una ejecución, anotando su `runId` en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/rollback-drill.md`
- [ ] T006 [US2] **ASK-2**. Volver a `jdbc` en `shoplab-infra/apps/eval-service/base/kustomization.yaml`; comprobar que
  la ejecución se lee, que hay 0 migraciones y cuánto tarda; documentar comandos, commits y resultado en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/rollback-drill.md`
- [ ] T007 [US2] **ASK-1**. Reactivar `r2dbc` en `shoplab-infra/apps/eval-service/base/kustomization.yaml`; la ventana
  de `eval` empieza aquí (`shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/session.md`)
- [ ] T008 [US3] Ejercitar y capturar `eval-service` en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/eval-service/`; sin hallazgos para continuar

## Phase 3: US1 en los otros tres servicios (`shoplab-infra`, de uno en uno)

Cada tarea incluye ejercitar el servicio y una captura sin hallazgos antes de la siguiente (FR-004).

- [ ] T009 [US1] **ASK-1**. Activar `r2dbc` en `shoplab-infra/apps/catalog-service/base/kustomization.yaml`; captura en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/catalog-service/`
- [ ] T010 [US1] **ASK-1**. Activar `r2dbc` en `shoplab-infra/apps/chat-service/base/kustomization.yaml`; captura en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/chat-service/`
- [ ] T011 [US1] **ASK-1**. Activar `r2dbc` en `shoplab-infra/apps/retrieval-service/base/kustomization.yaml`; captura
  en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/retrieval-service/`

## Phase 4: US3, ventana de observación (`shoplab-helpdesk`)

Ante cualquier error o alerta nuevos: volver ese servicio a `jdbc` en `shoplab-infra` (ASK-1), anotar el hallazgo,
corregir fuera de esta tarea y reiniciar su ventana (FR-006).

- [ ] T012 [US3] **ASK-3**. Cerrar la sesión 1 (captura final, `make down`) y registrar horas y operaciones en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-01/session.md`
- [ ] T013 [US3] **ASK-3**. Sesiones siguientes (`make up`, tráfico, captura cada 6 h como máximo, `make down`) hasta
  acumular `OBS_WINDOW_HOURS` (24, a confirmar) en al menos 2 sesiones, en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/session-NN/`
- [ ] T014 [US3] Escribir el veredicto por servicio (horas, sesiones, operaciones, errores y alertas nuevos) en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/verdict.md`
- [ ] T015 [US3] Revisar que la evidencia no contiene secretos ni datos personales y abrir el PR de
  `shoplab-helpdesk` con `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/`

## Puerta G-B (bloquea TODA la Fase B)

- [ ] T016 Comprobar que el informe de LAB-141 en `shoplab-helpdesk/specs/` está publicado y que ningún escenario es
  peor que +10 %; anotar enlace y peor escenario en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/gate-b.md`
- [ ] T017 **ASK-4**. Presentar al usuario `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/verdict.md` y el resultado de LAB-141; registrar en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/gate-b.md` quién
  aprueba, la fecha, el `OBS_WINDOW_HOURS` confirmado (si sube, completar T013-T014 antes) y que acepta perder la
  vuelta atrás por propiedad. **Sin este archivo completo no se ejecuta nada de lo que sigue**

---

# Fase B: retirar (US4, US5)

## Phase 5: US4, `eval-service`

**Prueba independiente**: build en verde sin JDBC fuera de Flyway; desplegado, sus operaciones responden.

- [ ] T018 [US4] En `shoplab-eval-service/src/test/java/com/shoplab/eval/`, comparar las pruebas del modo `jdbc` con las
  R2DBC y trasladar los casos que falten (incluidas `shoplab-eval-service/src/test/java/com/shoplab/eval/infrastructure/out/persistence/CrossModeTests.java` y
  `shoplab-eval-service/src/test/java/com/shoplab/eval/persistence/PersistenceModeTests.java`)
- [ ] T019 [US4] Cambiar `shoplab-eval-service/src/test/java/com/shoplab/eval/architecture/persistence/ReactivePersistenceArchitectureTests.java`
  a `noJdbcOutsideFlyway()` sin excepciones sobre producción (debe fallar ahora)
- [ ] T020 [US4] Borrar `shoplab-eval-service/src/main/java/com/shoplab/eval/infrastructure/out/persistence/jdbc/`,
  `shoplab-eval-service/src/main/java/com/shoplab/eval/shared/infrastructure/out/blocking/`,
  `shoplab-eval-service/src/main/java/com/shoplab/eval/config/PersistenceProperties.java`, el registro del modo en
  `shoplab-eval-service/src/main/java/com/shoplab/eval/config/EvalConfig.java`, los `@ConditionalOnProperty` de los
  adaptadores R2DBC y las pruebas que solo cubren `jdbc`
- [ ] T021 [US4] Mover `shoplab-eval-service/src/main/java/com/shoplab/eval/shared/config/DatabaseConfig.java` a
  `shoplab-eval-service/src/main/java/com/shoplab/eval/shared/config/flyway/DatabaseConfig.java`
- [ ] T022 [US4] Quitar `spring-boot-starter-jdbc` en `shoplab-eval-service/pom.xml`, y `shoplab.persistence`, los
  ajustes de Hikari y los comentarios del modo en `shoplab-eval-service/src/main/resources/application.yml` y
  `shoplab-eval-service/README.md`
- [ ] T023 [US4] Verificar `shoplab-eval-service/pom.xml` con `mvn verify`, `mvn checkstyle:check` y
  `mvn dependency:tree` (sin HikariCP, cobertura ≥ 80 %); PR `feat(persistence)!: [LAB-142] remove the JDBC adapters`
- [ ] T024 [US4] **ASK-5**. Fusionar la release de `shoplab-eval-service/.release-please-manifest.json` (no editarlo);
  comprobar el despliegue en `dev`, repetir sus operaciones y capturar en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/removal/eval-service/`
- [ ] T025 [US4] **ASK-1**. Quitar `SHOPLAB_PERSISTENCE_MODE` en `shoplab-infra/apps/eval-service/base/kustomization.yaml`
  y subir la imagen de `eval-service` en `shoplab-helpdesk/infra/docker-compose.yml`; comprobar `make up`

## Phase 6: US4, `catalog-service`

- [ ] T026 [US4] En `shoplab-catalog-service/src/test/java/com/shoplab/catalog/`, trasladar a pruebas R2DBC lo que solo
  cubran `shoplab-catalog-service/src/test/java/com/shoplab/catalog/CatalogApiJdbcModeIntegrationTest.java` y `shoplab-catalog-service/src/test/java/com/shoplab/catalog/persistence/*Jdbc*ModeTests.java`
- [ ] T027 [US4] Activar `noJdbcOutsideFlyway()` sin excepciones en
  `shoplab-catalog-service/src/test/java/com/shoplab/catalog/architecture/persistence/ReactivePersistenceArchitectureTests.java`
  y retirar de `shoplab-catalog-service/src/test/java/com/shoplab/catalog/architecture/ReactiveCodeArchitectureTest.java`
  la referencia al paquete `jdbc`
- [ ] T028 [US4] Borrar `shoplab-catalog-service/src/main/java/com/shoplab/catalog/infrastructure/persistence/jdbc/`,
  `shoplab-catalog-service/src/main/java/com/shoplab/catalog/shared/infrastructure/out/blocking/`,
  `shoplab-catalog-service/src/main/java/com/shoplab/catalog/config/PersistenceProperties.java`,
  `shoplab-catalog-service/src/main/java/com/shoplab/catalog/config/PersistenceConfig.java`, los
  `@ConditionalOnProperty` de `shoplab-catalog-service/src/main/java/com/shoplab/catalog/infrastructure/persistence/r2dbc/` y las pruebas que solo cubren `jdbc`
- [ ] T029 [US4] Quitar `spring-boot-starter-jdbc` en `shoplab-catalog-service/pom.xml`, y `shoplab.persistence`,
  `spring.datasource` y comentarios del modo en `shoplab-catalog-service/src/main/resources/application.yml` (se
  queda `spring.flyway.*`) y en `shoplab-catalog-service/README.md`
- [ ] T030 [US4] Verificar como en T023 sobre `shoplab-catalog-service/pom.xml` y abrir el PR
- [ ] T031 [US4] **ASK-5**. Release de `shoplab-catalog-service/.release-please-manifest.json`, despliegue,
  operaciones y captura en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/removal/catalog-service/`
- [ ] T032 [US4] **ASK-1**. Quitar la variable en `shoplab-infra/apps/catalog-service/base/kustomization.yaml`; subir la
  imagen y quitar `SHOPLAB_CATALOG_PERSISTENCE_MODE` en `shoplab-helpdesk/infra/docker-compose.yml` y
  `shoplab-helpdesk/infra/.env.example`; comprobar `make up`

## Phase 7: US4, `chat-service`

- [ ] T033 [US4] En `shoplab-chat-service/src/test/java/com/shoplab/chat/`, trasladar lo que solo cubran
  `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/persistence/jdbc/`,
  `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/persistence/JdbcMode*PortTests.java`, `shoplab-chat-service/src/test/java/com/shoplab/chat/infrastructure/out/persistence/CrossModeTests.java`,
  `shoplab-chat-service/src/test/java/com/shoplab/chat/ChatStreamModeEquivalenceTests.java`, `shoplab-chat-service/src/test/java/com/shoplab/chat/ChatCancellationIntegrationTests.java` y `shoplab-chat-service/src/test/java/com/shoplab/chat/persistence/*Jdbc*.java`
- [ ] T034 [US4] Activar `noJdbcOutsideFlyway()` sin excepciones en
  `shoplab-chat-service/src/test/java/com/shoplab/chat/architecture/persistence/ReactivePersistenceArchitectureTests.java`
- [ ] T035 [US4] Borrar `shoplab-chat-service/src/main/java/com/shoplab/chat/infrastructure/out/persistence/jdbc/`,
  `shoplab-chat-service/src/main/java/com/shoplab/chat/shared/infrastructure/out/blocking/`,
  `shoplab-chat-service/src/main/java/com/shoplab/chat/config/PersistenceProperties.java`, el registro del modo en
  `shoplab-chat-service/src/main/java/com/shoplab/chat/config/ChatConfig.java`, los `@ConditionalOnProperty` R2DBC y
  las pruebas que solo cubren `jdbc`
- [ ] T036 [US4] Mover `shoplab-chat-service/src/main/java/com/shoplab/chat/shared/config/DatabaseConfig.java` al paquete
  `shoplab-chat-service/src/main/java/com/shoplab/chat/shared/config/flyway/`; quitar `spring-boot-starter-jdbc` en `shoplab-chat-service/pom.xml` y el modo y
  Hikari en `shoplab-chat-service/src/main/resources/application.yml`
- [ ] T037 [US4] Verificar como en T023 sobre `shoplab-chat-service/pom.xml` y abrir el PR
- [ ] T038 [US4] **ASK-5**. Release de `shoplab-chat-service/.release-please-manifest.json`, despliegue, conversación
  con feedback y captura en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/removal/chat-service/`
- [ ] T039 [US4] **ASK-1**. Quitar la variable en `shoplab-infra/apps/chat-service/base/kustomization.yaml` y subir la
  imagen en `shoplab-helpdesk/infra/docker-compose.yml`; comprobar `make up`

## Phase 8: US4, `retrieval-service`

- [ ] T040 [US4] Comparar caso a caso `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/`
  (incluidos `ChunkFilterSqlTests`, filtros e híbrida) con las pruebas `R2dbc*` y escribir los que falten en
  `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/infrastructure/out/persistence/`
- [ ] T041 [US4] En el mismo directorio y en `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/`, borrar
  `SearchParityJdbcVsR2dbcIntegrationTests`, `PersistenceModeRollbackIntegrationTests` y la comparativa de escritura
  por lotes, conservando como aserciones fijas los resultados no cubiertos; quitar la dependencia de `jdbc` de
  `IndexingAcrossInstancesIntegrationTest`, `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/blockhound/BlockHoundDetectionTests` y `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/schema/`
- [ ] T042 [US4] Activar `noJdbcOutsideFlyway()` sin excepciones en
  `shoplab-retrieval-service/src/test/java/com/shoplab/retrieval/ArchitectureTests.java`
- [ ] T043 [US4] Borrar `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/jdbc/`
  (antes, confirmar que ninguna clase R2DBC usa `ChunkFilterSql` ni `VectorLiteral`),
  `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/shared/infrastructure/out/blocking/`,
  `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/PersistenceProperties.java`, sus usos en
  `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/config/` y los `@ConditionalOnProperty` de los
  adaptadores `R2dbc*`
- [ ] T044 [US4] Mover `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/shared/config/DatabaseConfig.java`
  a `shoplab-retrieval-service/src/main/java/com/shoplab/retrieval/shared/config/flyway/`; quitar `spring-boot-starter-jdbc` en `shoplab-retrieval-service/pom.xml` y el modo en
  `shoplab-retrieval-service/src/main/resources/application.yml` y `shoplab-retrieval-service/README.md`
- [ ] T045 [US4] Verificar como en T023 sobre `shoplab-retrieval-service/pom.xml` y abrir el PR (con la evaluación RAG
  de CI sin empeorar)
- [ ] T046 [US4] **ASK-5**. Release de `shoplab-retrieval-service/.release-please-manifest.json`, despliegue,
  operaciones y captura en `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/evidence/removal/retrieval-service/`
- [ ] T047 [US4] **ASK-1**. Quitar la variable en `shoplab-infra/apps/retrieval-service/base/kustomization.yaml`; subir
  la imagen y quitar `SHOPLAB_PERSISTENCE_MODE` de `retrieval-service` y sus comentarios en
  `shoplab-helpdesk/infra/docker-compose.yml`; comprobar `make up`

## Phase 9: US5, plantilla (`shoplab-service-template`)

- [ ] T048 [US5] Cambiar en `shoplab-service-template/pom.xml` `spring-boot-starter-jdbc` por lo que quedó en los
  servicios para Flyway y verificar con `mvn verify` (incluida la regla sin excepciones)
- [ ] T049 [US5] En `shoplab-service-template/README.md`, dejar la convivencia con `jdbc` como historia y no como paso
  de un servicio nuevo

## Phase 10: US5, documentación y cierre (`shoplab-helpdesk`)

- [ ] T050 [P] [US5] Actualizar la persistencia de los cuatro servicios en `shoplab-helpdesk/docs/mapa-servicios.md`
- [ ] T051 [P] [US5] Poner en pasado el modo `jdbc` en
  `shoplab-helpdesk/docs/fases/F5-creacion-de-servicios-desde-plantilla.md` y revisar
  `shoplab-helpdesk/docs/fases/F5-entorno-local-multi-repo.md`
- [ ] T052 [P] [US5] Comprobar en `shoplab-helpdesk/docs/adr/README.md` los estados de 0011 y 0041 (no se edita ningún
  ADR aceptado)
- [ ] T053 [P] [US5] Quitar la nota "un servicio con JDBC sale sin datos" en `shoplab-helpdesk/docs/observabilidad.md`
- [ ] T054 Buscar `persistence.mode`, `PERSISTENCE_MODE` y `BlockingCalls` en `shoplab-helpdesk/`, `shoplab-infra/` y
  los repositorios de servicio; solo deben quedar ADR, specs y changelogs (SC-005)
- [ ] T055 Ejecutar `make up` (`shoplab-helpdesk/Makefile`) y `make check-images`, y registrar el resultado en
  `shoplab-helpdesk/specs/LAB-142-rollout-dev-retiro-jdbc/validation.md`

---

## Dependencias

- T001-T004 → T005 → T006 → T007 → T008 → T009 → T010 → T011 → T012 → T013 → T014 → T015.
- LAB-141 → T016 → T017 → toda la Fase B.
- Fases 5 a 8 en serie. Dentro de cada una: traslado de pruebas → regla → borrado → verificación → release → infra.
- Fase 9 después de la Fase 5 (ya se sabe qué dependencia queda); Fase 10 al final.

## En paralelo

Las ventanas de observación de los cuatro servicios transcurren a la vez. Solo T050-T053 son `[P]` como tareas: el
resto altera `dev` o depende de la anterior.

## Estrategia

1. **Primera entrega**: Fase A completa. Vale por sí sola y es reversible.
2. **Segunda entrega**: la Fase B, solo tras G-B, un servicio por vez.
