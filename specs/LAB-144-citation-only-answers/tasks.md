# Tasks: Respuestas de producto comprensibles, no solo números de cita

**Input**: [plan.md](plan.md), [spec.md](spec.md), [research.md](research.md), [data-model.md](data-model.md),
[contracts/](contracts/). Pruebas primero (constitución IV).

Repositorios: `chat/` = `shoplab-chat-service`, `eval/` = `shoplab-eval`, `eval-service/` = `shoplab-eval-service`,
el resto es este repositorio.

T005-T007 describen la primera versión del arreglo; la fase 5 la sustituye (research R9).

## Phase 1: Setup

- [x] T001 Crear la rama `fix/LAB-144-citation-only-answers` desde `main` en `chat/` y `eval/` (worktrees)
- [x] T002 Empaquetar `chat/` desde `main`, antes de cambiarlo, como servicio de la línea base

## Phase 2: User Story 1 - El cliente recibe información del producto (P1) 🎯 MVP

**Independent Test**: "Quiero un perfume barato" 10 veces: producto, precio y disponibilidad en todas.

- [x] T003 [US1] Prueba que falla: las plantillas por defecto piden frases completas y prohíben responder solo con
  números, en `chat/src/test/java/com/shoplab/chat/infrastructure/out/prompts/PromptDefaultsTests.java`
- [x] T004 [US1] Prueba que falla: la petición al gateway lleva `temperature` 0,2, en las pruebas de integración de
  `chat/src/test/java/com/shoplab/chat/`
- [x] T005 [P] [US1] Reescribir la regla 5 en `chat/src/main/resources/prompts/chat-system.txt` (research R3)
- [x] T006 [P] [US1] Reescribir la instrucción final en `chat/src/main/resources/prompts/chat-context.txt`
- [x] T007 [P] [US1] `spring.ai.openai.chat.temperature: ${SHOPLAB_CHAT_GATEWAY_TEMPERATURE:0.2}` en
  `chat/src/main/resources/application.yml`
- [x] T008 [US1] `mvn verify` en `chat/`: pruebas, checkstyle y cobertura ≥ 80 %

## Phase 3: User Story 2 - El defecto no vuelve sin que se note (P2)

**Independent Test**: una respuesta formada solo por citas hace que `products` termine con código 1.

- [x] T009 [US2] Pruebas que fallan en `eval/tests/test_product_answers.py`: cada defecto de
  `contracts/products-eval-cli.md`, dentro y fuera del límite; dataset con `id` `P` + tres dígitos único y `question`
  no vacía (claves desconocidas, ids repetidos o archivo sin casos son errores); `--repeat` de 1 a 50; códigos 0, 1, 2
- [x] T010 [P] [US2] Prueba que falla: `answer_has_content` trata `[1, 2]` y `[1-4]` como citas, en
  `eval/tests/test_quality_run.py`
- [x] T011 [US2] Ampliar la marca de cita en `eval/src/shoplab_eval/quality_run.py`
- [x] T012 [US2] Implementar `eval/src/shoplab_eval/product_answers.py` y sus constantes
- [x] T013 [US2] Subcomando `products` en `eval/src/shoplab_eval/__main__.py` y casos en `eval/product-answers.jsonl`
- [x] T014 [US2] Documentarlo en `eval/README.md`; `uv run pytest` y `uv run ruff check .`

## Phase 4: Validación y cierre

- [x] T015 Línea base: `products` y `quality` contra el servicio de T002 con temperatura 0,8 (la de hoy)
- [x] T016 Después: `products` y `quality` contra la rama del arreglo; `compare` (SC-001, SC-002, SC-003)
- [x] T017 [P] Temperatura y publicación de las versiones nuevas de los prompts en `docs/chat-streaming.md`
- [x] T018 [P] `specs/LAB-144-citation-only-answers/requests.http`
- [x] T019 Resultados y huecos en `specs/LAB-144-citation-only-answers/validation.md`

## Phase 5: Limitar el cambio a los turnos de producto (research R9)

- [x] T022 [US1] Pruebas que fallan en `chat/`: un contexto de solo productos usa los prompts `*-products` y temperatura
  0,2; uno de documentos o mezclado envía los textos de antes y ninguna temperatura
- [x] T023 [US1] Restaurar `chat-system.txt` y `chat-context.txt`; añadir los dos prompts de producto, la condición en el
  dominio y `shoplab.chat.gateway.product-temperature` (de 0 a 2); `mvn verify`
- [x] T024 [P] [US2] Admitir los dos nombres nuevos en `eval/src/shoplab_eval/constants.py`
- [x] T025 [US2] `eval-service/`: una medición de calidad lista exactamente cuatro o exactamente seis prompts; `mvn verify`
- [x] T027 [US1] Prueba y frase de guarda en `chat-context-products.txt`: no responder con productos a preguntas de políticas
  (research R10)
- [x] T026 Repetir `products` y `quality` y anotar el resultado en `validation.md`

## Pendiente de autorización o de la fusión

- [ ] T020 Commits y pull requests (con el resultado de T015/T026); release y despliegue, `eval-service` antes que
  `chat-service`
- [ ] T021 En dev, comprobar que se publicaron `chat-system-products` y `chat-context-products` y repetir `products`

## Dependencies

T002 antes de T005-T007. US1 y US2 son independientes entre sí; T015 y T016 necesitan ambas (T015 usa solo el servicio
de T002). MVP: US1.
