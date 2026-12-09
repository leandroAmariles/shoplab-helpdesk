# Feature Specification: Un título de PR mal formado no puede dejar un cambio sin versión

**Feature Branch**: `fix/LAB-152-pr-title-release-check`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-152 (Error, prioridad media): "eval-service no publicó el cambio de LAB-35 porque release-please no
pudo leer el título del commit". El commit `1366dcd LAB-35 feat(history): ...` no se pudo interpretar, el workflow
terminó en verde y dev sigue en `v0.1.0`. `gateway`, `chat-service`, `retrieval-service`, `catalog-service` y
`eval-service` no tienen la validación del título.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El título incorrecto se bloquea antes de fusionar (Priority: P1)

Quien abre un PR con un título que no se puede publicar ve un check en rojo y no puede fusionar.

**Why this priority**: es el fallo de fondo y hoy es silencioso.

**Independent Test**: abrir un PR titulado `LAB-35 feat(x): y` en cada repositorio de servicio.

**Acceptance Scenarios**:

1. **Given** un PR titulado `LAB-35 feat(history): x`, **When** corren los checks, **Then** el de título queda en rojo y
   la fusión está bloqueada.
2. **Given** un PR titulado `feat(history): [LAB-35] x`, **When** corren los checks, **Then** queda en verde.
3. **Given** los PRs automáticos (release y Dependabot), **When** corren los checks, **Then** no quedan bloqueados.

---

### User Story 2 - El cambio perdido se publica (Priority: P1)

`eval-service` publica una versión que incluye el modo de búsqueda de LAB-35 y dev la despliega.

**Why this priority**: dev ejecuta hoy una versión sin esa funcionalidad.

**Independent Test**: comprobar la versión desplegada y que las ejecuciones guardan el modo de búsqueda.

**Acceptance Scenarios**:

1. **Given** el commit ya en `main`, **When** se publica la versión que corrige, **Then** el changelog menciona el
   cambio de LAB-35.
2. **Given** la versión publicada, **When** termina el despliegue, **Then** dev usa la versión nueva.

### Edge Cases

- **Reescribir el historial**: publicar el cambio perdido MUST NOT exigir reescribir `main`.
- **Título editado tras abrir el PR**: el check se vuelve a evaluar.
- **Fusión con título distinto** al del PR en el momento del squash: el mensaje resultante sigue el formato (FR-006).
- **Cambio rompedor** (`feat(api)!:`): el check lo acepta.
- **Administrador que fuerza la fusión**: queda fuera de lo que el check puede impedir.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Los cinco repositorios de servicios MUST validar el título con el formato
  `type(scope): [LAB-<n>] descripción`.
- **FR-002**: Esa validación MUST ser un check obligatorio para fusionar en `main`.
- **FR-003**: Un título que empiece por la clave de Jira MUST quedar en rojo.
- **FR-004**: `eval-service` MUST publicar una versión con el cambio de LAB-35 y dev MUST desplegarla.
- **FR-005**: Los PRs de release y de dependencias MUST seguir pudiendo fusionarse.
- **FR-006** *(añadido al investigar, 2026-12-09)*: El mensaje del commit de squash en `main` MUST ser el título del PR
  (`squash_merge_commit_title = PR_TITLE`). El PR #7 de `eval-service` tenía el título correcto; GitHub dejó en `main` el
  mensaje de su único commit (`LAB-35 feat(history): …`) por usar `COMMIT_OR_PR_TITLE`. Sin esto, el check no basta.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 5 de 5 repositorios con el check obligatorio.
- **SC-002**: 100 % de los PRs de prueba mal titulados bloqueados.
- **SC-003**: dev ejecuta una versión de `eval-service` que incluye el cambio de LAB-35.
- **SC-004** *(añadido)*: 5 de 5 repositorios con `squash_merge_commit_title = PR_TITLE` y un PR de un solo commit de prueba
  deja en `main` el título del PR.

## Assumptions

- Se reutiliza el check de título que ya tienen `frontend`, `ingest`, `eval`, `contracts` e `infra`.
- Activar la protección de `main` cambia ajustes de GitHub: se confirma con el responsable antes de ejecutarlo.
- La constitución pide commits `LAB-<n> type(scope): ...` en las ramas; el **título del PR** es otro formato
  (guía de desarrollo 5.1), y es el que se valida.
- Repositorios afectados: `shoplab-gateway`, `chat-service`, `retrieval-service`, `catalog-service`, `eval-service`.
- **Coordinar con LAB-155**: ambos fijan checks obligatorios en `main` de `chat-service` y `retrieval-service`; la
  regla de protección se configura una sola vez con los dos checks.
- No hay endpoints HTTP nuevos ni cambiados, así que no habrá `requests.http`.
