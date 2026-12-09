---

description: "Tareas de LAB-146: publicar los prompts que faltan aunque Langfuse tarde"
---

# Tasks: Publicar los prompts que faltan aunque Langfuse tarde (LAB-146)

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md),
[quickstart.md](./quickstart.md)

**Tests**: obligatorios (constitución IV, pruebas primero).

**Código**: `shoplab-chat-service-LAB-146`; en las rutas, `prompts/` = `src/main/java/com/shoplab/chat/infrastructure/out/prompts/`
y `prompts-test/` = `src/test/java/com/shoplab/chat/infrastructure/out/prompts/`.

## Phase 1: Setup

- [x] T001 Confirmar la causa leyendo `prompts/PromptRefresher.java`, `prompts/PromptPublisher.java` y
  `prompts/LangfusePromptClient.java` y registrarla en `research.md` (FR-001, FR-003)

## Phase 2: User Story 1 - El servicio se recupera solo (Priority: P1) 🎯 MVP

**Goal**: con Langfuse caído al arrancar, el siguiente refresco con Langfuse disponible publica los prompts que faltan.

**Independent Test**: `PromptRefresherTests` con WireMock (5xx al arrancar, disponible después).

### Tests (escribir primero, deben fallar)

- [x] T002 [P] [US1] En `prompts-test/PromptRefresherTests.java`: Langfuse responde 500 en el arranque; después responde 404
  para un prompt (etiqueta y `latest`) y 200 para el resto; al ejecutar la pasada programada se hace exactamente 1 `POST` y
  el prompt creado queda cargado con versión y origen distinto de `DEFAULT` en la pasada siguiente (FR-001, FR-005, SC-001)
- [x] T003 [P] [US1] En el mismo archivo: con Langfuse caído en el arranque y en la pasada, 0 `POST` (un fallo de
  conexión no es «no existe», FR-003)
- [x] T004 [P] [US1] En el mismo archivo: un `POST` rechazado (500) no detiene el servicio ni la pasada; en la pasada
  siguiente solo se reintenta el prompt pendiente, no los ya publicados (FR-004, recuperación parcial)
- [x] T005 [P] [US1] En el mismo archivo: dos pasadas solapadas (el `POST` tarda) crean una sola versión; la segunda se omite

### Implementation

- [x] T006 [US1] En `prompts/PromptRefresher.java`: extraer una pasada (`refreshAll` → prompts con `MISSING` →
  `publishMissing` → `refresh` de los creados), usarla en el arranque y en `refreshInBackground`, con una bandera
  `AtomicBoolean` que omite la pasada si hay otra en curso; solo con `publishMissing` activo se publica
- [x] T007 [US1] Ejecutar T002–T005 hasta que pasen; sin Checkstyle/PMD, líneas ≤ 121

**Checkpoint**: Langfuse vuelve → se publica sin reiniciar.

## Phase 3: User Story 2 - Nunca se pisa un prompt existente (Priority: P1)

**Goal**: los refrescos repetidos no crean versiones de lo que ya existe.

**Independent Test**: `PromptRefresherTests` y `PromptPublisherTests`.

- [x] T008 [P] [US2] En `prompts-test/PromptRefresherTests.java`: con todos los prompts existentes y publicación activa,
  varias pasadas hacen 0 `POST` (US2 escenario 1, SC-002)
- [x] T009 [P] [US2] En el mismo archivo: un prompt que existe pero sin la etiqueta de producción (404 con etiqueta, 200
  con `latest`) no se publica encima en ninguna pasada (US2 escenario 2)
- [x] T010 [P] [US2] En el mismo archivo: con `publishMissing` desactivado, ni al arrancar ni en las pasadas se publica
  (US2 escenario 3)

**Checkpoint**: son pruebas de caracterización; deben pasar con y sin el cambio de T006 salvo T010 en la pasada.

## Phase 4: Registro (FR-006)

- [x] T011 [P] En `prompts-test/PromptPublisherTests.java`: el aviso de fallo no menciona «próximo arranque» y, con un
  fallo repetido, se escribe una vez por intervalo y por prompt
- [x] T012 En `prompts/PromptPublisher.java`: cambiar el texto («se reintenta en el siguiente refresco») y limitarlo con
  `KeyedWarnThrottle` (5 minutos, clave por prompt); aceptar un limitador en un constructor de paquete para las pruebas

## Phase 5: Polish & Cross-Cutting

- [x] T013 Pre-commit del servicio: `mvn test`, `mvn checkstyle:check`, `mvn verify` (cobertura ≥ 80 %)
- [ ] T014 Escribir `specs/LAB-146-prompt-publish-retry/validation.md` con el resultado de las pruebas y de `quickstart.md`
  en dev (pendiente de desplegar)
- [ ] T015 Pedir autorización para commits y PR (chat-service y helpdesk)

## Dependencies & Execution Order

- T002–T005 [P] (ver fallar) → T006 → T007. T008–T010 son de caracterización y se pueden escribir antes de T006.
- T011 → T012. T013 al final; T014 tras desplegar para la parte de dev.

## Implementation Strategy

- **MVP**: US1 (T002–T007). US2 y el registro refuerzan que no se pisa nada y que no hay ruido.
- Sin `requests.http`: no hay endpoints nuevos ni cambiados.
