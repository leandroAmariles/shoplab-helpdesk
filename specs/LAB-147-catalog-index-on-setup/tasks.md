---

description: "Tareas de LAB-147: preparar el entorno deja funcionando la búsqueda de productos"
---

# Tasks: Preparar el entorno deja funcionando la búsqueda de productos (LAB-147)

**Input**: [spec.md](./spec.md), [plan.md](./plan.md), [research.md](./research.md), [data-model.md](./data-model.md),
[quickstart.md](./quickstart.md)

**Tests**: obligatorios (constitución IV, pruebas primero): pruebas de scripts con un `curl` simulado.

**Código**: `shoplab-infra-LAB-147` (scripts, Makefile y README) y `shoplab-helpdesk-LAB-147` (README).

## Phase 1: Setup

- [x] T001 Confirmar la causa leyendo `scripts/seed.sh`, el `Makefile` y el contrato de retrieval, y registrarla en `research.md`
- [x] T002 Medir en dev que repetir la sincronización no recalcula nada (FR-003, SC-002) y registrarlo en `research.md`:
  84 s, `indexedCount=0`, `unchangedCount=32951`

## Phase 2: User Story 1 - Un entorno nuevo encuentra productos (Priority: P1) 🎯 MVP

**Goal**: `make seed` deja la búsqueda de productos con resultados y falla con un mensaje claro si la sincronización no acaba.

**Independent Test**: `bash scripts/tests/catalog-sync.test.sh` y `make seed` en un entorno vacío.

### Tests (escribir primero, deben fallar)

- [x] T003 [US1] En `scripts/tests/catalog-sync.test.sh` (shoplab-infra): `202` + avance + `COMPLETED` termina bien y resume
  los contadores; `409` espera a la existente; `FAILED` falla con código y detalle; `IDLE`, estado desconocido, tiempo
  agotado, API sin respuesta, `503` y otro código fallan con mensaje; catálogo vacío falla; `failedCount > 0` avisa del número;
  un fallo suelto al consultar el estado se tolera y varios seguidos no; el resultado de otra ejecución se ignora

### Implementation

- [x] T004 [US1] Crear `scripts/catalog-sync.sh` (shoplab-infra): lanza `POST /api/knowledge/catalog/sync`, espera con
  `CATALOG_SYNC_TIMEOUT`/`CATALOG_SYNC_POLL`, muestra el avance y valida el resultado según la tabla de `research.md`
- [x] T005 [US1] En `scripts/seed.sh`: llamar a `catalog-sync.sh` tras cargar los documentos (FR-001, FR-002)
- [x] T006 [US1] En `Makefile`: añadir la prueba a `test-ci-scripts` (la CI la ejecuta) y actualizar el comentario de `seed`
- [x] T007 [US1] Ejecutar el script real contra dev: repetición sin cambios y camino `409`; corregir lo que las pruebas
  simuladas no ven (el `curl` de Windows no entiende `/tmp` de Git Bash: sin archivos temporales)

**Checkpoint**: el script pasa sus pruebas y funciona contra el servicio real.

## Phase 3: User Story 2 - Repetir es barato y seguro (Priority: P2)

- [x] T008 [US2] La repetición no recalcula (84 s, 0 indexados): lo da la sincronización existente; la prueba de T003
  comprueba que el script lo muestra («indexados 0», «sin cambios N»)

## Phase 4: Documentación (FR-004, FR-005)

- [x] T009 [P] `README.md` de shoplab-infra: paso de `make seed`, tabla de duraciones, interrupción y equivalente sin clúster
- [x] T010 [P] `README.md` de shoplab-helpdesk: `make seed` tras `make up` con duración, y el equivalente con `make up-all`

## Phase 5: Polish & Cross-Cutting

- [x] T011 `make test-ci-scripts`, `check-layout.sh` y `check-pins.sh` en shoplab-infra
- [ ] T012 Entorno nuevo completo (`make destroy && make up && make seed`, ~11 min con GPU) y búsqueda de «perfume» con
  resultados (SC-001): pendiente, porque borraría la base de dev; se hace tras fusionar con autorización
- [ ] T013 Escribir `validation.md` y pedir autorización para commits y PR (shoplab-infra y shoplab-helpdesk)

## Dependencies & Execution Order

- T003 (ver fallar) → T004 → T005 → T006 → T007. T009 y T010 son independientes. T012 al final.
- Los PR de infra y de helpdesk no dependen entre sí.

## Implementation Strategy

- **MVP**: T003–T007. La documentación y la repetición (US2) ya están cubiertas por la sincronización existente.
- Sin `requests.http`: no hay endpoints nuevos ni cambiados.
