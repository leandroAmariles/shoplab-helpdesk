# Feature Specification: Un entorno sano sin alertas críticas falsas

**Feature Branch**: `fix/LAB-149-k3s-false-critical-alerts`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-149 (Error, prioridad media): "Tres alertas críticas permanentes en dev por componentes que
Prometheus no puede descubrir en k3s". `KubeControllerManagerDown`, `KubeSchedulerDown` y `KubeProxyDown` están siempre
disparadas y sus jobs tienen 0 targets. Causa probable: k3s ejecuta esos componentes dentro de su propio proceso.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Las alertas que suenan importan (Priority: P1)

Quien mira las alertas de dev solo ve problemas reales.

**Why this priority**: tres alertas críticas permanentes enseñan a ignorarlas todas.

**Independent Test**: dejar el entorno sano 30 minutos y listar las alertas disparadas.

**Acceptance Scenarios**:

1. **Given** un entorno sano, **When** pasan 30 minutos, **Then** las tres alertas no aparecen.
2. **Given** un servicio de la tienda detenido a propósito, **When** pasa el plazo de la alerta, **Then** `ServiceDown`
   sigue disparándose.

---

### User Story 2 - La decisión queda escrita (Priority: P2)

Quien revise la monitorización sabe por qué esos componentes no se vigilan por separado.

**Why this priority**: sin registro, alguien vuelve a activarlas.

**Independent Test**: encontrar la decisión y su motivo en la documentación de `shoplab-infra`.

**Acceptance Scenarios**:

1. **Given** la corrección, **When** se abre la documentación, **Then** explica qué se desactivó o expuso y por qué.

### Edge Cases

- **Reglas hermanas**: las reglas o paneles que dependen de los mismos tres jobs también quedan coherentes.
- **Otro tipo de clúster** (modo `kind`): la decisión no debe ocultar componentes que allí sí se pueden vigilar, o se
  documenta que se aplica igual.
- **Otras alertas permanentes**: tras LAB-148 solo debe quedar `Watchdog`; si aparece otra, se registra aparte.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: Las tres alertas MUST NOT dispararse en un entorno sano.
- **FR-002**: MUST desactivarse solo la vigilancia de los tres componentes afectados; el resto de reglas se conserva.
- **FR-003**: La decisión (desactivar o exponer) MUST quedar documentada en `shoplab-infra`.
- **FR-004**: La corrección MUST aplicarse con `make up`, sin pasos manuales, y sobrevivir a `make down` + `make up`.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 alertas de los tres componentes tras 30 minutos.
- **SC-002**: En un entorno sano, con LAB-148 corregido, la única alerta disparada es `Watchdog`.

## Assumptions

- Se opta por **desactivar**, no exponer: en k3s no son procesos separados y exponerlos añade configuración sin valor
  para un laboratorio.
- La hipótesis sobre k3s se confirma antes de aplicar.
- Repositorio afectado: `shoplab-infra`.
- **Conflicto con LAB-148 y LAB-150**: misma configuración de monitorización y mismo clúster. Va después de LAB-148; la
  verificación de SC-002 depende de él.
- No hay endpoints HTTP, así que no habrá `requests.http`.
