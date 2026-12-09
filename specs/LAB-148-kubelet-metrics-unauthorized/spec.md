# Feature Specification: Métricas de contenedores disponibles en dev

**Feature Branch**: `fix/LAB-148-kubelet-metrics-unauthorized`

**Created**: 2026-12-07

**Status**: Draft

**Input**: Bug LAB-148 (Error, prioridad alta): "Prometheus recibe 401 de kubelet y apiserver: no hay métricas de CPU
ni memoria de contenedores". Cuatro targets caídos (`apiserver` y tres de `kubelet`),
`count(container_memory_working_set_bytes)` vacío y alertas `KubeletDown`, `KubeletInstanceUnreachable`,
`KubeAPIInstanceUnreachable` y `TargetDown` (x2). `kubectl top` sí funciona. Causa no determinada.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ver CPU y memoria por pod (Priority: P1)

Quien opera dev ve el consumo de cada pod de `shoplab-dev` en los paneles.

**Why this priority**: sin esas métricas no se puede diagnosticar memoria ni dimensionar el nodo.

**Independent Test**: consultar la métrica de memoria de contenedores del namespace y abrir los paneles de pods.

**Acceptance Scenarios**:

1. **Given** el clúster en marcha, **When** se revisan los targets, **Then** los 4 de `kubelet` y `apiserver` están
   `up`.
2. **Given** los pods de `shoplab-dev`, **When** se consulta
   `count(container_memory_working_set_bytes{namespace="shoplab-dev"})`, **Then** el valor es mayor que 0.

---

### User Story 2 - La corrección sobrevive a apagar y encender (Priority: P1)

Tras `make down` y `make up` las métricas siguen llegando.

**Why this priority**: es el ciclo diario del entorno; un arreglo manual se perdería.

**Independent Test**: repetir las consultas después de un ciclo completo.

**Acceptance Scenarios**:

1. **Given** el arreglo aplicado, **When** se ejecuta `make down` y `make up`, **Then** los targets siguen `up` y las
   alertas siguen resueltas.
2. **Given** un clúster creado desde cero, **When** termina la preparación, **Then** ocurre lo mismo sin pasos
   manuales.

### Edge Cases

- **Solo al reanudar**: hay que comprobar si el 401 aparece al crear el clúster o solo al reanudarlo.
- **Cambio de IP del nodo** al recrear el contenedor: la recogida no puede depender de una IP fija.
- **Credenciales o certificados regenerados** al reanudar: deben quedar coherentes sin intervención.
- **Aplicaciones**: las métricas de `shoplab-dev` que hoy se recogen no deben dejar de recogerse.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: La causa del 401 MUST determinarse y documentarse antes de corregir.
- **FR-002**: Los targets de `kubelet` y `apiserver` MUST estar `up`.
- **FR-003**: Las alertas citadas MUST resolverse sin silenciarlas ni desactivar la recogida.
- **FR-004**: La corrección MUST quedar en `shoplab-infra` y aplicarse con `make up`, sin pasos manuales.
- **FR-005**: La corrección MUST NOT desactivar la autenticación de `kubelet` ni dar permisos más amplios que la lectura
  de métricas.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: 0 targets caídos de `kubelet` y `apiserver`.
- **SC-002**: Métricas de memoria presentes para el 100 % de los pods en ejecución de `shoplab-dev`.
- **SC-003**: Las 5 alertas citadas siguen resueltas 30 minutos después de `make down` + `make up`.

## Assumptions

- Si la causa resulta ser un defecto de Floci que no se puede corregir desde el repositorio, se informa antes de
  adoptar un rodeo.
- Repositorio afectado: `shoplab-infra`.
- **Conflicto con LAB-149 y LAB-150**: los tres tocan la configuración de la pila de monitorización y comparten el mismo
  clúster para verificar. En serie: LAB-148, LAB-149, LAB-150.
- No hay endpoints HTTP propios, así que no habrá `requests.http`.
