# Implementation Plan: Preguntas de producto sin resultado (LAB-145)

**Branch**: `fix/LAB-145-product-answers-not-found` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-145-product-answers-not-found/spec.md`

## Summary

«¿Venden sillas de oficina?» no encuentra productos porque el clasificador de intención de `chat-service` no la
reconoce como pregunta de producto (no conoce `venden` ni el plural `sillas`) y la envía a documentos con el umbral
de 0,60. La medición en dev ([research.md](./research.md)) muestra que no es un caso aislado: 18 de 66 preguntas de
producto se pierden por el enrutado y 9 por el umbral de recuperación. La corrección es:

1. Reconocer el patrón de compra (verbos de venta y disponibilidad, singular/plural) en `RuleBasedIntentClassifier`.
2. Buscar en productos sin filtro de categoría cuando la categoría no se reconoce.
3. Mantener el umbral de producto en 0,45, ahora justificado con la tabla de la medición (FR-004).

El código cambia solo en `shoplab-chat-service`; la spec, la medición y `requests.http` viven en este repositorio.

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1, Spring AI 2.0 (`shoplab-chat-service`)

**Primary Dependencies**: ninguna nueva; el cambio es de reglas del clasificador y de su léxico

**Storage**: N/A

**Testing**: JUnit 5 + Mockito (`RuleBasedIntentClassifierTests`, pruebas del caso de uso); medición end-to-end en dev
con `measurement/chat_sources.py`

**Target Platform**: Kubernetes (dev local con `make up`)

**Project Type**: servicio web reactivo (hexagonal)

**Performance Goals**: el clasificador sigue siendo determinista y por debajo de 1 ms (hoy ~0,25 ms de media)

**Constraints**: líneas ≤ 121, Checkstyle/PMD limpios, cobertura ≥ 80 %, sin cambios de contrato HTTP

**Scale/Scope**: un clasificador, su constante de léxico y sus pruebas; 2 archivos de producción

## Constitution Check

| Principio | Estado |
|---|---|
| I. Monolito modular | N/A: el servicio ya está extraído (LAB-130) y el cambio no cruza módulos |
| II. Hexagonal | Cumple: reglas en infraestructura (`RuleBasedIntentClassifier`), constantes en `domain/model/constants` |
| III. Identificadores en inglés | Cumple: el léxico en español/portugués son valores, no identificadores |
| IV. Pruebas primero, cobertura ≥ 80 % | Cumple: las pruebas del clasificador se escriben antes del cambio |
| V. RAG guiado por evaluación | Cumple: medición antes/después con 66 + 11 + 96 preguntas; 0 preguntas de políticas cambian de origen |
| VI. Observabilidad | Cumple: `shoplab_chat_intent_classifications_total` ya distingue `matched` y `fallback_low_confidence` |
| VII. Simplicidad | Cumple: sin clasificador nuevo ni umbral por categoría (alternativas descartadas en research.md) |

Sin violaciones; no hay nada que justificar.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-145-product-answers-not-found/
├── plan.md
├── research.md          # causa confirmada, medición y decisiones
├── data-model.md
├── quickstart.md
├── measurement/         # preguntas, puntuaciones, resultado base y scripts
├── requests.http        # se genera al implementar (regla http-test-requests)
└── tasks.md             # /speckit-tasks
```

### Source Code (`shoplab-chat-service`)

```text
src/main/java/com/shoplab/chat/
├── domain/model/constants/IntentRoutingConstants.java        # verbos de venta, términos de producto
└── infrastructure/out/intent/RuleBasedIntentClassifier.java  # patrón de compra, plural, política prevalece
src/test/java/com/shoplab/chat/infrastructure/out/intent/
└── RuleBasedIntentClassifierTests.java                       # casos del bug, plurales, política prevalece
```

**Structure Decision**: sin clases nuevas. El patrón de compra se añade a `scoreProduct` y el plural se resuelve en
`containsTerm`.

## Fase 1 — Diseño

- [data-model.md](./data-model.md): sin entidades nuevas; qué señales suman a la puntuación de producto.
- Contratos: ninguno; no cambia ni la API del chat ni el evento `sources`.
- [quickstart.md](./quickstart.md): cómo repetir la medición en dev.

## Validación

| Criterio | Cómo se mide |
|---|---|
| SC-001 | «¿Venden sillas de oficina?» y «Busco una silla de oficina» ×10 contra dev: fuentes `office_furniture` |
| SC-002 | `chat_sources.py` + `chat_report.py`: ≥ 90 % de las preguntas que superan el umbral reciben productos (hoy 39 de 57) |
| SC-003 | Mismo informe con el golden: 0 preguntas pasan de documentos a producto |
| FR-004 | Tabla de umbrales de `research.md`; se repite al desplegar |

**Orden**: depende de LAB-155 (estado del servicio en dev) y de LAB-144 (ya desplegado). LAB-146 publicará los
textos de los prompts; no bloquea este cambio.
