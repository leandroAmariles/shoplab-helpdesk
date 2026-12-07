# Feature Specification: make up-all usa las mismas versiones que dev

**Feature Branch**: `fix/LAB-157-compose-image-drift`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-157 (Error, prioridad media): "make up-all levanta versiones antiguas de chat-service y
retrieval-service". El compose fija `retrieval-service:v0.2.0` y `chat-service:v0.1.0`; dev corre `v0.5.0` y `v0.4.0`.
Hace falta además un mecanismo que detecte la diferencia.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - El entorno sin clúster se comporta como dev (Priority: P1)

Quien levanta `make up-all` prueba las mismas versiones que corren en dev.

**Why this priority**: hoy se prueban funcionalidades que no existen en esas imágenes.

**Independent Test**: comparar las versiones del compose con las desplegadas y ejecutar las pruebas de extremo a extremo.

**Acceptance Scenarios**:

1. **Given** el compose corregido, **When** se comparan las versiones por servicio, **Then** coinciden con dev.
2. **Given** `make up-all` terminado, **When** se ejecuta `make test-e2e`, **Then** termina en verde.

---

### User Story 2 - Una release nueva no deja atrás el compose sin avisar (Priority: P1)

Cuando dev cambia de versión y el compose no, alguien se entera.

**Why this priority**: actualizar los tags a mano arregla hoy y vuelve a fallar con la siguiente release.

**Independent Test**: poner a propósito una versión antigua y comprobar que el mecanismo lo señala.

**Acceptance Scenarios**:

1. **Given** una versión distinta entre compose y dev, **When** corre la comprobación, **Then** falla e indica servicio,
   versión del compose y versión de dev.
2. **Given** versiones iguales, **When** corre la comprobación, **Then** pasa.

### Edge Cases

- **Variable de imagen sobrescrita** (`CHAT_IMAGE`, `RETRIEVAL_IMAGE`): la comprobación mira el valor por defecto.
- **Servicio que dev no despliega**: se omite con una razón explícita.
- **Versiones nuevas incompatibles** con la configuración del compose: se corrige la configuración.
- **Repositorio de infraestructura no accesible** al comprobar: la comprobación falla de forma distinguible, no pasa.
- **Release recién publicada** aún no desplegada: la referencia es lo declarado como desplegado en dev.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El compose MUST usar por defecto, para cada servicio propio, la versión declarada para dev en
  `shoplab-infra`.
- **FR-002**: MUST existir una comprobación automática que falle ante cualquier diferencia.
- **FR-003**: La comprobación MUST ejecutarse de forma periódica o en cada cambio, sin depender de que alguien se
  acuerde.
- **FR-004**: `make up-all` seguido de `make test-e2e` MUST terminar en verde.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 servicios con versión distinta a la de dev.
- **SC-002**: Una diferencia introducida a propósito se detecta en la siguiente ejecución de la comprobación.
- **SC-003**: Pruebas de extremo a extremo en verde.

## Assumptions

- Se prefiere una **comprobación** a una actualización automática: es más simple y no escribe en el repositorio.
- La referencia son los overlays de dev en `shoplab-infra`, no el estado en vivo del clúster.
- Los tags `v0.5.0` y `v0.4.0` están preparados sin commit en la copia principal; se reutilizan, revisando antes qué
  versiones hay en dev al implementar.
- Repositorio afectado: `shoplab-helpdesk`.
- **Orden**: los arreglos del chat y de retrieval publicarán versiones nuevas. La comprobación se puede construir ya en
  paralelo; el ajuste final de tags se hace al cerrar los demás.
- No hay endpoints HTTP nuevos ni cambiados, así que no habrá `requests.http`.
