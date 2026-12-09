# Feature Specification: Preparar el entorno deja funcionando la búsqueda de productos

**Feature Branch**: `fix/LAB-147-catalog-index-on-setup`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-147 (Error, prioridad media): "La búsqueda de productos queda vacía tras preparar el entorno: ningún
paso indexa el catálogo". Tras `make up` y `make seed`, la búsqueda devuelve `results: []` y la sincronización está
`IDLE`; `scripts/seed.sh` solo carga documentos. A mano, la sincronización termina `COMPLETED` (32.951 productos, unos
11 minutos con GPU).

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Un entorno nuevo encuentra productos (Priority: P1)

Quien prepara el entorno siguiendo solo la documentación obtiene resultados al buscar productos.

**Why this priority**: sin esto, la búsqueda de productos parece rota en cualquier entorno nuevo.

**Independent Test**: con la base de retrieval vacía, ejecutar la preparación documentada y buscar "perfume".

**Acceptance Scenarios**:

1. **Given** un entorno recién creado, **When** se ejecuta la preparación documentada, **Then** la búsqueda de
   productos devuelve resultados.
2. **Given** la sincronización en curso, **When** se espera, **Then** se ve el avance y el comando termina solo cuando
   la sincronización acaba.
3. **Given** una sincronización que no termina en `COMPLETED`, **When** el comando acaba, **Then** falla con un mensaje
   que explica qué pasó.

---

### User Story 2 - Repetir es barato y seguro (Priority: P2)

Volver a preparar el entorno no recalcula lo que no cambió.

**Why this priority**: la carga completa tarda minutos; repetirla entera desanima a usar el comando.

**Independent Test**: ejecutar dos veces seguidas y comparar duración y número de productos recalculados.

**Acceptance Scenarios**:

1. **Given** el catálogo ya indexado y sin cambios, **When** se repite, **Then** termina en éxito sin recalcular.

### Edge Cases

- **Catálogo vacío** en `catalog-service`: falla o avisa; no se da por bueno un índice vacío.
- **Sincronización ya en marcha**: espera a la existente en lugar de lanzar otra o fallar sin explicación.
- **Productos fallidos** en una ejecución `COMPLETED`: se informa el número y el comando no lo oculta.
- **Sin GPU**: el tiempo máximo de espera es configurable y suficiente.
- **Interrupción** del comando: se puede repetir sin dejar el índice inservible.
- **Servicio de búsqueda no disponible**: falla pronto con un mensaje claro.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: `make seed` (en `shoplab-infra`) MUST lanzar la sincronización del catálogo además de cargar los
  documentos.
- **FR-002**: MUST esperar el resultado, con un tiempo máximo configurable, y fallar si no es `COMPLETED`.
- **FR-003**: MUST ser idempotente: repetirlo no recalcula productos sin cambios.
- **FR-004**: La documentación de preparación del entorno MUST indicar el paso y su duración aproximada.
- **FR-005**: El entorno sin clúster (`make up-all`) MUST tener un paso documentado equivalente.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Un entorno nuevo preparado solo con la documentación devuelve al menos 1 resultado para "perfume".
- **SC-002**: La segunda ejecución sin cambios recalcula 0 productos.
- **SC-003**: El 100 % de las ejecuciones no completadas termina con código de error.

## Assumptions

- Se amplía `make seed` en lugar de crear un objetivo nuevo; `make up` no lanza la sincronización, para no alargarlo.
- La idempotencia la aporta la sincronización existente de `retrieval-service`; si no la cumple, se amplía el alcance.
- Repositorios afectados: `shoplab-infra` (script y documentación) y, por FR-005, documentación en
  `shoplab-helpdesk`.
- Independiente del resto: puede trabajarse en paralelo con cualquier otro bug.
- No hay endpoints nuevos ni cambiados, así que no habrá `requests.http`.
