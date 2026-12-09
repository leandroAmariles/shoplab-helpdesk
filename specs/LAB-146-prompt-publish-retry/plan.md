# Implementation Plan: Publicar los prompts que faltan aunque Langfuse tarde (LAB-146)

**Branch**: `fix/LAB-146-prompt-publish-retry` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-146-prompt-publish-retry/spec.md`

## Summary

`chat-service` solo intenta publicar los prompts que faltan en Langfuse al arrancar, y solo para los que en ese momento
dieron «no existe». Si Langfuse no responde entonces, el resultado es «fallo» y no se publica nada; el refresco periódico
solo lee. La corrección ([research.md](./research.md)) mueve la publicación a cada pasada del refresco: carga → los que
dan `MISSING` → publicar → recargar los creados. Una sola pasada a la vez y avisos limitados en el registro.

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1, Spring AI 2.0 (`shoplab-chat-service`)

**Primary Dependencies**: ninguna nueva (Reactor, `KeyedWarnThrottle` existente)

**Storage**: N/A

**Testing**: JUnit 5, WireMock (`PromptRefresherTests`, `PromptPublisherTests`), Awaitility

**Target Platform**: Kubernetes (dev local con `make up`)

**Project Type**: servicio web reactivo (hexagonal)

**Performance Goals**: sin impacto: una pasada ya existe cada 60 s; el publicador solo actúa si falta algún prompt

**Constraints**: líneas ≤ 121, Checkstyle/PMD limpios, cobertura ≥ 80 %, sin endpoints nuevos ni propiedades nuevas

**Scale/Scope**: 2 archivos de producción (`PromptRefresher`, `PromptPublisher`) y sus pruebas

## Constitution Check

| Principio | Estado |
|---|---|
| I. Monolito modular | N/A: el servicio ya está extraído (LAB-130) |
| II. Hexagonal | Cumple: todo en `infrastructure/out/prompts`; sin dependencias nuevas hacia el dominio |
| III. Identificadores en inglés, errores tipados | Cumple; los fallos de publicación no llegan al usuario (FR-004) |
| IV. Pruebas primero, cobertura ≥ 80 % | Cumple: las pruebas del caso Langfuse-caído-luego-disponible se escriben antes |
| V. RAG guiado por evaluación | N/A: no cambia ningún texto ni parámetro de respuesta |
| VI. Observabilidad | Cumple: se conserva la métrica `RefreshOutcome`; los avisos se limitan por prompt |
| VII. Simplicidad | Cumple: sin temporizador ni estado nuevos más que una bandera de pasada en curso |

Sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-146-prompt-publish-retry/
├── plan.md
├── research.md      # causa confirmada y decisiones
├── data-model.md
├── quickstart.md
└── tasks.md         # /speckit-tasks
```

Sin `contracts/` ni `requests.http`: no hay endpoints nuevos ni cambiados.

### Source Code (`shoplab-chat-service`)

```text
src/main/java/com/shoplab/chat/infrastructure/out/prompts/
├── PromptRefresher.java   # cada pasada: refreshAll → publicar faltantes → recargar; una a la vez
└── PromptPublisher.java   # aviso con el texto correcto y limitado por prompt
src/test/java/com/shoplab/chat/infrastructure/out/prompts/
├── PromptRefresherTests.java
└── PromptPublisherTests.java
```

**Structure Decision**: sin clases nuevas.

## Validación

| Criterio | Cómo se mide |
|---|---|
| FR-001, FR-005, SC-001 | Prueba: Langfuse devuelve 5xx en el arranque; después responde con un prompt que falta → una pasada publica y la siguiente lo carga |
| FR-002, SC-002 | Pruebas: prompt existente (con y sin etiqueta de producción) → 0 `POST` en varias pasadas |
| FR-003 | Prueba: `FAILED` en la pasada → 0 `POST` |
| FR-004 | Prueba: `POST` con 500 → el servicio sigue y se reintenta; solo se reintentan los pendientes |
| FR-006 | Prueba del texto y de la limitación del aviso |
| Dev | `quickstart.md` |

**Orden**: depende de LAB-155 (CI en verde, ya fusionada). LAB-144 ya está desplegada, así que los textos actuales son
los que se publican.
