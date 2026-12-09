# Implementation Plan: Respuestas de producto comprensibles, no solo números de cita

**Branch**: `fix/LAB-144-citation-only-answers` | **Date**: 2026-12-07 | **Spec**: [spec.md](spec.md)

## Summary

La causa son las instrucciones ([research.md](research.md) R2): piden citar y no piden redactar. Los turnos cuyo contexto
son solo productos del catálogo usan dos prompts propios (`chat-system-products`, `chat-context-products`) y temperatura
0,2; el resto se envía como antes (research R9). `shoplab-eval` gana una medición determinista de respuestas de producto y
`shoplab-eval-service` admite los dos nombres nuevos. No cambian el modelo, la recuperación ni la API.

## Technical Context

**Language/Version**: Java 21, Spring Boot 4.1, Spring AI 2.0 (`chat-service`, `eval-service`); Python con `uv`
(`shoplab-eval`)

**Primary Dependencies**: las actuales; ninguna nueva

**Storage**: N/A (sin cambios de esquema)

**Testing**: JUnit con el gateway simulado; pytest con `fake_backend`; el modelo real solo en la validación local

**Target Platform**: clúster dev y Compose

**Project Type**: servicio web y herramienta de línea de comandos

**Performance Goals**: sin cambios; la respuesta sigue siendo en streaming

**Constraints**: no cambiar el modelo por defecto sin consultarlo; los textos publicados en Langfuse mandan sobre los del
código

**Scale/Scope**: 2 plantillas nuevas, 1 propiedad, 1 subcomando de evaluación, 1 regla de validación

## Constitution Check

| Principio | Antes del diseño | Después |
|---|---|---|
| II. Hexagonal | cumple | cumple: la condición de producto es del dominio; la elección, del adaptador del gateway |
| III. Inglés y errores tipados | cumple | cumple: identificadores en inglés; textos al cliente en español |
| IV. Test primero, ≥ 80 %, LLM simulado en CI | cumple | cumple: pruebas antes del cambio; `products` no corre en CI contra un modelo |
| V. RAG guiado por evaluación | exige medir | `quality` antes y después en el PR; citas obligatorias |
| VI. Observabilidad y secretos | cumple | cumple: la traza ya registra la temperatura; sin secretos |
| VII. Simplicidad | cumple | cumple: sin filtro de salida ni cambio del dataset golden; no requiere ADR |

Sin violaciones.

## Project Structure

```
specs/LAB-144-citation-only-answers/   spec, plan, research, data-model, contracts/, quickstart, tasks

shoplab-chat-service/
  src/main/resources/prompts/chat-system-products.txt, chat-context-products.txt
  src/main/resources/application.yml
  src/main/java/com/shoplab/chat/  domain (PromptName, ContextFragment), config, PromptValidator, GatewayChatAdapter
  src/test/java/com/shoplab/chat/...

shoplab-eval/
  product-answers.jsonl
  src/shoplab_eval/product_answers.py, __main__.py, quality_run.py, constants.py
  tests/test_product_answers.py
  README.md

shoplab-eval-service/
  domain/model/constants/EvalConstants.java, application/usecase/EvalRunValidator.java

shoplab-helpdesk/
  docs/chat-streaming.md
```

**Structure Decision**: cada cambio vive en el repositorio que ya posee esa responsabilidad.

## Rollout

1. Desplegar **primero** `eval-service`: hoy rechaza una medición de calidad que liste seis prompts.
2. PR de `shoplab-chat-service` (con el resultado de `quality` antes y después) y de `shoplab-eval`; release y despliegue.
3. Dev publica solo los dos prompts nuevos al arrancar (research R7); comprobar con `products`.
