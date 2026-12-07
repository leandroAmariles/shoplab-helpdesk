# Feature Specification: main en verde y protegido en chat-service y retrieval-service

**Feature Branch**: `fix/LAB-155-qodana-main-ci`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-155 (Error, prioridad media): "CI en rojo en main de chat-service y retrieval-service por hallazgos
HIGH de Qodana". `chat-service`: 2 hallazgos (`Optional` como campo o parámetro, y valor nulo para `Optional`).
`retrieval-service`: 1 (nulabilidad en `JdbcLexicalSearchAdapter.java:116`). Comentario del 2026-12-07: `main` no está
protegida y se fusionaron PRs con `verify` en rojo; se añade que `verify` sea check obligatorio.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - main vuelve a estar en verde (Priority: P1)

Quien parte de `main` en cualquiera de los dos servicios parte de un CI que pasa.

**Why this priority**: bloquea los demás arreglos de estos servicios (LAB-144, LAB-145, LAB-146).

**Independent Test**: ejecutar el CI sobre la rama del arreglo y revisar el informe de Qodana.

**Acceptance Scenarios**:

1. **Given** los hallazgos corregidos, **When** corre `pipeline / verify`, **Then** Qodana informa 0 problemas HIGH y el
   job termina en verde en ambos servicios.
2. **Given** el código corregido, **When** corren las pruebas, **Then** el comportamiento no cambia.

---

### User Story 2 - Un PR en rojo no se puede fusionar (Priority: P1)

Quien intenta fusionar con `verify` en rojo queda bloqueado.

**Why this priority**: sin esto los hallazgos volverán a llegar a `main`.

**Independent Test**: abrir un PR con un fallo deliberado y comprobar que la fusión está bloqueada.

**Acceptance Scenarios**:

1. **Given** `main` protegida, **When** `verify` está en rojo, **Then** el PR no se puede fusionar.
2. **Given** un PR de release, **When** `verify` pasa, **Then** se puede fusionar con normalidad.

### Edge Cases

- **PR de release creado con token**: debe ejecutar `verify`; si no, quedaría bloqueado para siempre.
- **Resumen "Java sanity" (Critical)** y certificado rechazado de `maven.java.net`: puede que Qodana no resuelva bien el
  proyecto; se comprueba antes de dar por buenos los resultados.
- **Hallazgos nuevos** al resolver bien el proyecto: entran en este bug.
- **Falso positivo**: una supresión solo vale con justificación escrita junto a ella.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Los hallazgos HIGH MUST corregirse en el código, no ocultarse con supresiones sin justificar.
- **FR-002**: El umbral de Qodana MUST seguir siendo 0.
- **FR-003**: `verify` MUST ser check obligatorio para fusionar en `main` de ambos repositorios.
- **FR-004**: MUST quedar escrito por qué los hallazgos llegaron a `main`.
- **FR-005**: La corrección MUST mantener la cobertura ≥ 80 % y no cambiar el comportamiento.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 problemas HIGH en los 2 repositorios.
- **SC-002**: CI de `main` en verde en los 2 repositorios.
- **SC-003**: 1 PR de prueba en rojo bloqueado en cada repositorio.

## Assumptions

- Proteger `main` cambia ajustes de GitHub: se confirma con el responsable antes de ejecutarlo.
- Repositorios afectados: `shoplab-chat-service` y `shoplab-retrieval-service`.
- **Primero de la cadena del chat**: LAB-144, LAB-145 y LAB-146 se fusionan después.
- **Coordinar con LAB-152**: la protección de `main` se configura una vez con `verify` y el check de título.
- No cambian endpoints, así que no habrá `requests.http`.
