# Tasks: Clave privada de despliegue fuera del repositorio (LAB-143)

**Input**: Documentos de diseño de `specs/LAB-143-private-key-protection/`

**Prerequisites**: plan.md, spec.md, research.md, data-model.md, quickstart.md

**Regla para todas las tareas**: no mostrar, copiar ni leer el contenido de ningún `.pem` (FR-007) y no modificar otros
archivos sin seguimiento (FR-008).

## Phase 1: Setup

- [X] T001 Comprobar que la rama es `fix/LAB-143-private-key-protection`, que `.specify/feature.json` apunta a
  `specs/LAB-143-private-key-protection` y anotar con `git status --short` los cambios ajenos que no se tocan

## Phase 2: Foundational

- [X] T002 Verificar que no hay `.pem` ni `.key` versionados ni claves privadas en el historial con los comandos del
  apartado 3 de `specs/LAB-143-private-key-protection/quickstart.md` (los tres de git). Si aparece algo, parar: la
  rotación pasa a ser obligatoria (FR-006)

## Phase 3: User Story 1 - La protección viaja con el repositorio (P1) 🎯 MVP

**Goal**: cualquier clon ignora los `.pem` sin configuración local.

**Independent Test**: apartados 1 y 2 de `quickstart.md`.

- [X] T003 [US1] Ejecutar el apartado 1 de `specs/LAB-143-private-key-protection/quickstart.md` antes del cambio y
  confirmar que falla (los tres `.pem` quedan preparados)
- [X] T004 [US1] Añadir al `.gitignore` un bloque comentado de claves privadas con `*.pem` y `*.private-key.pem`
- [X] T005 [US1] Repetir el apartado 1 y ejecutar el apartado 2 de `specs/LAB-143-private-key-protection/quickstart.md`;
  las reglas señaladas deben ser de `.gitignore`

## Phase 4: User Story 2 - La clave deja de estar dentro del repositorio (P1)

**Goal**: ningún `.pem` en la carpeta de trabajo, sin afectar despliegues.

**Independent Test**: apartados 3 y 4 de `quickstart.md`.

- [X] T006 [US2] Verificar que `DEPLOY_APP_PRIVATE_KEY` sigue configurado en los seis repositorios (apartado 4 de
  `specs/LAB-143-private-key-protection/quickstart.md`)
- [X] T007 [US2] Pedir confirmación al responsable y, según responda, borrar `shoplsb-deploy.2026-11-25.private-key.pem`
  o moverlo a una carpeta protegida del usuario fuera de cualquier repositorio
- [X] T008 [US2] Ejecutar el apartado 3 de `specs/LAB-143-private-key-protection/quickstart.md` completo: sin salida
- [ ] T009 [US2] Confirmar que un despliegue a `dev` posterior termina bien (apartado 5 de
  `specs/LAB-143-private-key-protection/quickstart.md`). Queda abierta hasta la siguiente publicación de un servicio

## Phase 5: User Story 3 - La decisión de no rotar queda registrada (P2)

**Goal**: LAB-143 explica qué se hizo y por qué no se rota.

**Independent Test**: abrir LAB-143 y leer la decisión, la fecha y el motivo.

- [X] T010 [US3] Añadir un comentario en LAB-143 con la decisión de no rotar (fecha y motivo de FR-006), la evidencia de
  cada criterio de aceptación y lo que queda pendiente

## Phase 6: Polish

- [X] T011 Revisar con `git diff` y `git status --short` que solo cambian `.gitignore`, `.specify/feature.json` y
  `specs/LAB-143-private-key-protection/`, aparte de los cambios ajenos anotados en T001; escribir los resultados en
  `specs/LAB-143-private-key-protection/validation.md`

## Dependencies & Execution Order

- T001 -> T002 -> US1 (T003 -> T004 -> T005) -> US2 (T006 -> T007 -> T008) -> US3 (T010) -> T011.
- US2 va después de US1: mientras exista la clave, la protección versionada debe estar puesta primero.
- T007 es el único paso irreversible. T009 depende de una publicación futura y no bloquea el PR.

## Parallel Opportunities

Ninguna: son pocos pasos y cada uno verifica el anterior.

## Implementation Strategy

MVP = US1: por sí sola corrige el defecto de fondo. US2 y US3 completan los criterios de aceptación del bug.
