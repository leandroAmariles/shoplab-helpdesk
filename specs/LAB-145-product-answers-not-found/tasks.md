---

description: "Tareas de LAB-145: preguntas de producto sin resultado"
---

# Tasks: Preguntas de producto sin resultado (LAB-145)

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md),
[quickstart.md](./quickstart.md)

**Tests**: obligatorios (constitución IV, pruebas primero). Cada tarea de prueba se escribe y se ve fallar antes de la
implementación que la cubre.

**Código**: `C:\...\shoplab-chat-service-LAB-145` (en las rutas, `chat/` = `src/main/java/com/shoplab/chat/` y
`chat-test/` = `src/test/java/com/shoplab/chat/`). Medición y `requests.http`: este repositorio, en
`specs/LAB-145-product-answers-not-found/`.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: se puede hacer en paralelo (archivos distintos, sin dependencias pendientes)
- **[Story]**: historia de usuario de la spec (US1, US2, US3)

---

## Phase 1: Setup

- [x] T001 Confirmar la causa con evidencia en dev y registrarla en `specs/LAB-145-product-answers-not-found/research.md` (FR-006)
- [x] T002 Preparar el conjunto de medición (66 preguntas de producto, 11 de lo que no se vende, 96 golden) y los scripts
  en `specs/LAB-145-product-answers-not-found/measurement/`
- [x] T003 Medir la línea base en dev (chat v0.4.2) y guardarla en `measurement/chat-sources-before.json`

---

## Phase 2: Foundational

- [x] T004 Leer `chat-test/infrastructure/out/intent/RuleBasedIntentClassifierTests.java` y fijar con una prueba de
  caracterización el comportamiento actual de las preguntas de políticas y pedidos que no deben cambiar (FR-005)

**Checkpoint**: las pruebas de caracterización pasan antes de tocar el clasificador.

---

## Phase 3: User Story 1 - La pregunta por un producto busca en el catálogo (Priority: P1) 🎯 MVP

**Goal**: «¿Venden sillas de oficina?» y preguntas con el mismo patrón se enrutan a productos; las de políticas siguen
en documentos.

**Independent Test**: `RuleBasedIntentClassifierTests` + `measurement/chat_report.py` contra dev (SC-001, SC-002, SC-003).

### Tests (escribir primero, deben fallar)

- [x] T005 [P] [US1] En `chat-test/infrastructure/out/intent/RuleBasedIntentClassifierTests.java`: «¿Venden sillas de
  oficina?», «Vocês vendem cadeiras de escritório?», «¿Venden sofás?», «¿Hay mesas de comedor?» y «Necesito un taladro»
  se clasifican `PRODUCT` con confianza ≥ 0,60
- [x] T006 [P] [US1] En el mismo archivo: singular y plural son la misma palabra (`silla`/`sillas`, `perfume`/`perfumes`,
  `escritorio`/`escritorios`) y dan la misma intención y categoría
- [x] T007 [P] [US1] En el mismo archivo: con un tema de políticas la pregunta sigue siendo `POLICY` aunque lleve un
  verbo de venta («¿Venden con garantía y puedo devolver el producto?», «¿Puedo devolver unas zapatillas que me
  vendieron?») (FR-005)
- [x] T008 [P] [US1] En el mismo archivo: una pregunta de producto sin categoría reconocida («¿Venden vino?») es
  `PRODUCT` con `hints.category() == null`, y `IntentFilterMapperTests` confirma que la búsqueda no filtra por categoría
- [x] T009 [P] [US1] En el mismo archivo: «¿Venden coches?» y «¿Venden entradas de cine?» se clasifican como producto
  (el filtro del umbral 0,45 y no el clasificador decide que no hay resultado)

### Implementation

- [x] T010 [US1] En `chat/domain/model/constants/IntentRoutingConstants.java`: añadir la lista de verbos de venta y
  disponibilidad (`venden`, `vende`, `vendem`, `vendes`, `hay`, `tem`) y los términos de producto que faltan para las
  preguntas de la medición, sin identificadores en español
- [x] T011 [US1] En `chat/infrastructure/out/intent/RuleBasedIntentClassifier.java`: hacer que `containsTerm` coincida
  en singular y plural, y sumar 0,65 en `scoreProduct` cuando hay un verbo de venta con un sustantivo
  (`data-model.md`); el tema de políticas sigue prevaleciendo (`productScore > policyScore`)
- [x] T012 [US1] Ejecutar T005–T009 y la caracterización de T004 hasta que pasen; línea ≤ 121, sin Checkstyle/PMD

**Checkpoint**: el clasificador reconoce el patrón de compra y no cambia las preguntas de políticas.

---

## Phase 4: User Story 2 - La respuesta cuenta lo que hay, incluso agotado (Priority: P1)

**Goal**: cuando llegan fuentes de producto, la respuesta las menciona con precio y marca los agotados como agotados.
Es el comportamiento de LAB-144; aquí solo se verifica que sigue así con el nuevo enrutado.

**Independent Test**: preguntas del bug contra dev, 10 intentos cada una.

- [ ] T013 [US2] Revisar las respuestas de «¿Venden sillas de oficina?» y «Busco una silla de oficina» ×10 contra dev:
  mencionan productos con precio y «agotado» cuando el stock es 0 (sin «no encontré información»); anotar el resultado
  en `validation.md`
- [ ] T014 [US2] Si alguna respuesta niega tener productos con fuentes presentes, abrir un seguimiento con la pregunta
  y la respuesta; no cambiar prompts en esta historia

**Checkpoint**: SC-001 verificado de extremo a extremo.

---

## Phase 5: User Story 3 - El umbral de productos está justificado (Priority: P2)

**Goal**: el umbral 0,45 queda respaldado por una medición reproducible.

**Independent Test**: `python measurement/threshold_table.py`.

- [x] T015 [US3] Medir hits y falsos positivos por umbral (0,30–0,65) y registrar la tabla y la decisión en `research.md`
  (FR-004)
- [ ] T016 [US3] Repetir `threshold_table.py` tras el despliegue, confirmar que el umbral 0,45 sigue siendo el mejor
  equilibrio y anotarlo en `validation.md`

---

## Phase 6: Polish & Cross-Cutting

- [ ] T017 Medir el después en dev: `chat_sources.py` y `chat_report.py chat-sources-after.json chat-sources-before.json`;
  guardar `measurement/chat-sources-after.json`. Debe cumplirse SC-002 (≥ 52 de 57) y SC-003 (0 golden de documentos a
  producto); si no, volver a T010–T011
- [x] T018 Generar `specs/LAB-145-product-answers-not-found/requests.http` según la regla http-test-requests: un caso por
  escenario de la spec (silla, «busco», plural/singular, política que no cambia, producto que no se vende, política y
  producto juntos) con el resultado esperado
- [x] T019 Pre-commit del servicio: `mvn test`, `mvn checkstyle:check`, `mvn verify` (cobertura ≥ 80 %) en
  `shoplab-chat-service-LAB-145`
- [ ] T020 Escribir `specs/LAB-145-product-answers-not-found/validation.md` con las mediciones antes/después, el
  resultado de T013 y T016, y lo que queda fuera (calidad del embedding: 26 de 66 sin la categoría esperada)
- [ ] T021 Pedir autorización para commits y PR (chat-service y helpdesk); el PR de helpdesk lleva spec, medición y
  `requests.http`

---

## Dependencies & Execution Order

- Phase 1 ya está hecha (T001–T003) y T015 también.
- T004 → T005–T009 [P] (escribir y ver fallar) → T010 → T011 → T012.
- Phase 4 y T016 necesitan el servicio desplegado en dev con el cambio (tras fusionar y desplegar, o con la imagen local
  en el clúster); T017 también.
- Phase 6: T017 → T020; T018 y T019 pueden ir en paralelo; T021 al final.

## Implementation Strategy

- **MVP**: US1 (T004–T012) con T017 como comprobación de SC-002 y SC-003.
- US2 y US3 son verificaciones sobre el MVP; no añaden código.
- Si T017 no llega al 90 %, revisar primero qué preguntas siguen sin enrutarse (las listadas en `research.md`) antes de
  tocar el umbral.
