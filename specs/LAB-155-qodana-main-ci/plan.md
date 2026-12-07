# Implementation Plan: main en verde y protegido en chat-service y retrieval-service

**Branch**: `fix/LAB-155-qodana-main-ci` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `specs/LAB-155-qodana-main-ci/spec.md`

## Summary

Corregir tres hallazgos HIGH de Qodana (dos en `chat-service`, uno en `retrieval-service`), comprobar que `main` queda en
verde y exigir `pipeline / verify` para fusionar. La investigación muestra que el check de PR no analiza lo mismo que
`main` (research D-4); igualarlo requiere cambiar `shoplab-ci` y queda pendiente de aprobación (D-5).

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.x

**Primary Dependencies**: Reactor, Spring JDBC; Qodana for JVM Community 2026.2 en CI

**Storage**: N/A (no cambian datos)

**Testing**: JUnit 5, Testcontainers, JaCoCo (>= 80 %), Checkstyle

**Target Platform**: GitHub Actions (`shoplab-ci/java-service.yml@v1`)

**Project Type**: dos servicios web en repositorios separados

**Performance Goals**: N/A

**Constraints**: umbral de Qodana 0; sin supresiones sin justificar; sin cambios de comportamiento

**Scale/Scope**: 3 hallazgos, unos 6 archivos, 2 rulesets

## Constitution Check

| Principio | Estado |
|---|---|
| I. Extracción de servicios | No aplica: no se mueve nada |
| II. Hexagonal y dominio puro | Cumple: el cambio de dominio no añade dependencias de infraestructura |
| III. Identificadores en inglés, errores tipados | Cumple |
| IV. Pruebas y cobertura | Cumple: las pruebas existentes cubren ambos puntos y se actualizan con el tipo |
| V. Evaluación RAG | Sin cambio de recuperación, prompts ni modelo. El CI de estos repos no ejecuta la evaluación (preexistente) |
| VI. Observabilidad | Cumple: métricas y respuestas iguales |
| VII. Simplicidad | Cumple: corrección mínima; lo demás se registra aparte |

Re-evaluado tras el diseño: sin violaciones. Sin seguimiento de complejidad.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-155-qodana-main-ci/
├── spec.md
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── tasks.md
└── checklists/requirements.md
```

Sin `contracts/`: no cambia ninguna interfaz externa. Sin `requests.http`: no se añade ni cambia ningún endpoint.

### Source Code (worktrees hermanos)

```text
shoplab-chat-service-LAB-155/src/
├── main/java/com/shoplab/chat/domain/model/RewrittenQueryPlan.java
├── main/java/com/shoplab/chat/application/usecase/QueryPreparationService.java
├── main/java/com/shoplab/chat/application/usecase/StreamChatUseCase.java
├── main/java/com/shoplab/chat/infrastructure/in/rest/RetrievalPreviewController.java
└── test/java/com/shoplab/chat/{application/usecase/QueryPreparationServiceTest,
    infrastructure/in/rest/RetrievalPreviewControllerTest}.java

shoplab-retrieval-service-LAB-155/src/main/java/com/shoplab/retrieval/infrastructure/out/persistence/
└── JdbcLexicalSearchAdapter.java
```

**Structure Decision**: la spec vive en `shoplab-helpdesk`; el código, en un worktree por repositorio con la misma rama
`fix/LAB-155-qodana-main-ci`.

## Orden y puertas

1. Corregir cada servicio (en paralelo) y verificar en local.
2. PR por repositorio, fusionar y ver `main` en verde. **Publicar y fusionar requieren confirmación.**
3. Aplicar el ruleset y probar el bloqueo. **Cambiar ajustes de GitHub requiere confirmación.**
4. Registrar la explicación en LAB-155.
5. Con `main` en verde: `pr-mode: false` en `shoplab-ci` (D-5, aprobada). **Publicar y mover `v1` requieren confirmación.**
