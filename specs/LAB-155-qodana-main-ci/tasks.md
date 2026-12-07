# Tasks: main en verde y protegido en chat-service y retrieval-service (LAB-155)

**Input**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `quickstart.md`

**Rutas** (worktrees hermanos de este repositorio): `CHAT` = `../shoplab-chat-service-LAB-155`,
`RET` = `../shoplab-retrieval-service-LAB-155`.

**Reglas**: commits a nombre del usuario, sin co-autores ni pie. Título de PR `fix(scope): [LAB-155] ...`. En `CHAT` y
`RET` el commit usa ese mismo formato, porque con un solo commit GitHub toma su mensaje como título del squash
(`COMMIT_OR_PR_TITLE`); en `helpdesk`, `LAB-155 type(scope): ...`. Publicar, fusionar y cambiar ajustes de GitHub se
confirma antes.

## Phase 1: Setup

- [x] T001 Crear los worktrees `CHAT` y `RET` en la rama `fix/LAB-155-qodana-main-ci` desde `origin/main`
- [X] T002 [P] Ejecutar `./mvnw -B -ntp clean verify` en `CHAT` sin cambios y anotar el resultado de partida
- [X] T003 [P] Ejecutar `./mvnw -B -ntp clean verify` en `RET` sin cambios y anotar el resultado de partida

## Phase 2: Foundational

No hay requisitos previos comunes: los dos servicios se corrigen por separado.

## Phase 3: User Story 1 - main vuelve a estar en verde (P1) 🎯 MVP

**Goal**: 0 problemas HIGH y CI en verde sin cambiar el comportamiento.

**Independent Test**: la ejecución de `main` de cada repositorio termina en verde con Qodana sin problemas.

- [X] T004 [P] [US1] En `CHAT/src/main/java/com/shoplab/chat/domain/model/RewrittenQueryPlan.java`, cambiar
  `fallbackReason` a `@Nullable QueryRewriteFallbackReason` (JSpecify; `null` si no hubo respaldo) en el record y en
  `single(...)`, quitar la normalización a `Optional.empty()` y actualizar el Javadoc
- [X] T005 [US1] Adaptar las llamadas en `CHAT/src/main/java/com/shoplab/chat/application/usecase/QueryPreparationService.java`
  y `StreamChatUseCase.java` (`Optional.empty()` pasa a `null`, `Optional.of(reason)` a `reason`)
- [X] T006 [US1] En `CHAT/src/main/java/com/shoplab/chat/infrastructure/in/rest/RetrievalPreviewController.java`,
  devolver el nombre del motivo o `null`, igual que hoy
- [X] T007 [US1] Actualizar las aserciones en
  `CHAT/src/test/java/com/shoplab/chat/application/usecase/QueryPreparationServiceTest.java` y
  `CHAT/src/test/java/com/shoplab/chat/infrastructure/in/rest/RetrievalPreviewControllerTest.java`
- [X] T008 [P] [US1] En `RET/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/JdbcLexicalSearchAdapter.java`,
  envolver `jdbc.getDataSource()` en `Objects.requireNonNull(..., "the lexical search needs a data source")`
- [X] T009 [P] [US1] Verificar `CHAT` con los pasos 1 y 2 de `quickstart.md` (pruebas, cobertura >= 80 %, Checkstyle)
- [X] T010 [P] [US1] Verificar `RET` con los pasos 1 y 2 de `quickstart.md`
- [X] T011 [US1] (chat verificado; retrieval no reproducible en local, ver `validation.md`) Ejecutar el análisis Qodana completo (paso 3 de `quickstart.md`) en `CHAT` y `RET`; si aparecen
  hallazgos HIGH nuevos, corregirlos o consultarlos antes de seguir
- [X] T012 [US1] (`chat-service#16`, `retrieval-service#24`) Revisar `git diff` en ambos worktrees, hacer el commit y, **con confirmación**, publicar y abrir los dos
  PR
- [ ] T013 [US1] Tras fusionar **con confirmación**, comprobar que la ejecución de `main` termina en verde con 0
  problemas en los dos repositorios (SC-001, SC-002)

**Checkpoint**: LAB-144, LAB-145 y LAB-146 quedan desbloqueados.

## Phase 4: User Story 2 - Un PR en rojo no se puede fusionar (P1)

**Goal**: `pipeline / verify` obligatorio en `main`.

**Independent Test**: un PR de prueba en rojo no se puede fusionar en ninguno de los dos repositorios.

- [ ] T014 [US2] **Con confirmación**, crear el ruleset `main-protect` en `shoplab-chat-service` y
  `shoplab-retrieval-service`: exigir PR y el check `pipeline / verify`, sin actores de bypass, partiendo de
  `shoplab-infra/.github/rulesets/main-protection.json` (sin aplicar los cambios de ajustes de fusión del script
  `apply-ruleset.sh` salvo que se pida)
- [ ] T015 [US2] Abrir en cada repositorio un PR de prueba con un fallo deliberado, comprobar que la fusión está
  bloqueada, cerrarlo y borrar la rama (SC-003)
- [ ] T016 [US2] Comprobar que el siguiente PR de release o de Dependabot ejecuta `pipeline / verify` y se puede
  fusionar

## Phase 5: Polish & Cross-Cutting

- [ ] T017 Registrar en LAB-155 por qué los hallazgos llegaron a `main` (research D-4, FR-004) y la evidencia de cada
  criterio
- [ ] T018 Proponer en Jira, **con confirmación**, una incidencia para las dependencias sin resolver en Qodana
  (research D-6)
- [ ] T019 (D-5 aprobada el 2026-12-07; cambio preparado en `shoplab-ci-LAB-155`, sin publicar; va tras T013) añadir `pr-mode: false` al paso de Qodana en
  `shoplab-ci/.github/workflows/java-service.yml`, comprobar `main` de los demás servicios Java y mover la etiqueta `v1`
- [ ] T020 Anotar el resultado en `specs/LAB-155-qodana-main-ci/validation.md` de `shoplab-helpdesk-LAB-155`

## Dependencies

- Fase 1 → Fase 3 → Fase 4 (el ruleset se aplica con `main` en verde) → Fase 5.
- T004 → T005, T006, T007 → T009. T008 → T010. T009 y T010 → T011 → T012 → T013.
- T019 va después de T013 y no bloquea el resto.

## Parallel Example

```text
chat-service:      T002 → T004 → T005 → T006 → T007 → T009
retrieval-service: T003 → T008 → T010
```

## Implementation Strategy

MVP: US1. Con `main` en verde se desbloquea el carril del chat. US2 y el cierre pueden hacerse justo después sin
bloquear el arranque de LAB-144.
