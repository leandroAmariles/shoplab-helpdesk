# Feature Specification: Margen de memoria en el nodo de dev

**Feature Branch**: `fix/LAB-150-dev-node-memory`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-150 (Error, prioridad media): "El nodo de dev usa el 97 % de la memoria: no queda margen para
desplegar ni para un rollout". Nodo único de 8,8 GiB: uso 7253 Mi (97 %), memoria reservada 78 %, límites 155 %, CPU
reservada 86 %. Mayores consumidores: ClickHouse y web de Langfuse, LiteLLM, Grafana. Aún faltan `ml-service` y MLflow.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Actualizar un servicio sin quedarse sin sitio (Priority: P1)

Quien despliega una versión nueva ve terminar el rollout.

**Why this priority**: hoy cualquier despliegue puede dejar pods `Pending` o expulsados.

**Independent Test**: reiniciar cada servicio, uno a uno, y observar los pods.

**Acceptance Scenarios**:

1. **Given** el entorno en reposo, **When** se mide la memoria del nodo, **Then** está por debajo del 80 %.
2. **Given** el entorno en reposo, **When** se hace un rollout de cada servicio, **Then** termina sin pods `Pending` ni
   expulsados.

---

### User Story 2 - Saber qué cabe en dev (Priority: P2)

El responsable sabe qué tamaño tiene el nodo y qué componentes son opcionales.

**Why this priority**: los servicios pendientes volverán a llenar el nodo si no hay un criterio.

**Independent Test**: leer la documentación y activar o desactivar un componente opcional siguiéndola.

**Acceptance Scenarios**:

1. **Given** la decisión tomada, **When** se consulta la documentación, **Then** indica requisitos de memoria del equipo
   y componentes opcionales.

### Edge Cases

- **Después de horas de uso**: la medición en reposo se repite pasado un tiempo, porque algunos consumos crecen.
- **Límites demasiado bajos**: recortar reservas no puede provocar reinicios por falta de memoria.
- **Componente opcional apagado**: los servicios que lo usan siguen respondiendo (trazas, prompts, paneles).
- **Equipo sin memoria suficiente**: se informa al preparar el entorno, antes de dejarlo a medias.
- **CPU**: el cambio no puede empeorar la CPU reservada, que ya causó un rollout `Pending` (LAB-130).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: El uso de memoria del nodo en reposo MUST estar por debajo del 80 %.
- **FR-002**: Un rollout de cada servicio MUST terminar sin pods `Pending` ni expulsados.
- **FR-003**: El margen MUST conseguirse haciendo opcionales componentes de dev (candidatos: la pila de Langfuse y
  Grafana), sin ampliar el nodo (decisión del responsable, 2026-12-07). Si con eso no se llega al objetivo, se
  consulta antes de ampliar el nodo.
- **FR-004**: La decisión y las mediciones antes y después MUST quedar documentadas en `shoplab-infra`.
- **FR-005**: La configuración MUST aplicarse con `make up`, sin pasos manuales.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Memoria del nodo en reposo < 80 % a los 30 minutos de `make up`.
- **SC-002**: El 100 % de los rollouts probados termina con éxito.
- **SC-003**: 0 pods reiniciados por falta de memoria durante la verificación.

## Assumptions

- No se añaden nodos: dev sigue siendo de un solo nodo en un equipo local.
- No se reserva sitio exacto para LAB-123; basta con el margen del 20 %.
- Repositorio afectado: `shoplab-infra`.
- **Conflicto con LAB-148 y LAB-149**: misma configuración de monitorización. Va el último de los tres, y se beneficia
  de LAB-148 porque sin métricas de contenedor solo se puede medir con `kubectl top`.
- No hay endpoints HTTP, así que no habrá `requests.http`.
