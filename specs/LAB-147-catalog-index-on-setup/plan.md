# Implementation Plan: Preparar el entorno deja funcionando la búsqueda de productos (LAB-147)

**Branch**: `fix/LAB-147-catalog-index-on-setup` | **Date**: 2026-12-09 | **Spec**: [spec.md](./spec.md)

**Input**: Feature specification from `/specs/LAB-147-catalog-index-on-setup/spec.md`

## Summary

`make seed` solo carga los documentos; nada indexa el catálogo de productos, así que la búsqueda de productos queda
vacía en un entorno nuevo. La sincronización ya existe y es idempotente (medido en dev: repetirla tarda 84 s y no
recalcula nada, [research.md](./research.md)). El arreglo es un script `scripts/catalog-sync.sh` en `shoplab-infra`
que la lanza, espera con avance y falla con un mensaje claro si no termina en `COMPLETED`, llamado desde `make seed`, y
la documentación del paso (con clúster y sin clúster).

## Technical Context

**Language/Version**: Bash (Git Bash en Windows, Linux, macOS); solo `curl` y utilidades POSIX, como `seed.sh`

**Primary Dependencies**: `curl`; API de `retrieval-service` vía ingress o gateway

**Storage**: N/A

**Testing**: pruebas de scripts de `shoplab-infra` (`scripts/tests/*.test.sh`, `make test-ci-scripts`, en CI) con un
`curl` simulado

**Target Platform**: máquina del desarrollador con `make up` (clúster local) o `make up-all` (Compose)

**Project Type**: scripts de infraestructura y documentación

**Performance Goals**: primera carga ~11 min con GPU; repetirla ~1,5 min

**Constraints**: sin dependencias nuevas (no `jq`); código de salida ≠ 0 en cualquier ejecución no completada

**Scale/Scope**: 1 script nuevo, 1 modificado, 1 prueba nueva, 2 documentos; ningún cambio en servicios ni contratos

## Constitution Check

| Principio | Estado |
|---|---|
| I–III. Arquitectura, identificadores, errores tipados | N/A: no hay código de servicio; los mensajes del script van en español como el resto de `scripts/` |
| IV. Pruebas primero | Cumple: la prueba del script, con un `curl` simulado, se escribe antes; corre en CI con `make test-ci-scripts` |
| V. RAG guiado por evaluación | N/A: no cambia ningún texto ni parámetro de respuesta |
| VI. Observabilidad y manejo seguro | Cumple: el script no imprime secretos; el avance muestra solo contadores |
| VII. Simplicidad | Cumple: se amplía `make seed` (sin objetivo nuevo) y se reutiliza la sincronización existente |

Sin violaciones.

## Project Structure

### Documentation (this feature)

```text
specs/LAB-147-catalog-index-on-setup/
├── plan.md
├── research.md      # causa, medición de idempotencia y decisiones
├── data-model.md
├── quickstart.md
└── tasks.md         # /speckit-tasks
```

Sin `contracts/` ni `requests.http`: no hay endpoints nuevos ni cambiados.

### Source Code

```text
shoplab-infra/
├── scripts/catalog-sync.sh                  # NUEVO: lanza, espera y valida la sincronización
├── scripts/seed.sh                          # llama a catalog-sync.sh tras cargar los documentos
├── scripts/tests/catalog-sync.test.sh       # NUEVO: pruebas con curl simulado
├── Makefile                                 # comentario de `seed`
└── README.md                                # paso de preparación y duración
shoplab-helpdesk/
└── README.md                                # `make seed` tras `make up`; equivalente para `make up-all`
```

**Structure Decision**: el script es independiente de `seed.sh` para poder probarlo y reutilizarlo sin clúster.

## Validación

| Criterio | Cómo se mide |
|---|---|
| FR-001, SC-001 | Entorno nuevo (`make destroy && make up && make seed`): la búsqueda de «perfume» devuelve resultados |
| FR-002, SC-003 | Pruebas del script: `FAILED`, `IDLE`, catálogo vacío, tiempo agotado y servicio caído terminan con código ≠ 0 |
| FR-003, SC-002 | Medido en dev (84 s, 0 indexados); repetir `make seed` en la validación |
| FR-004, FR-005 | Revisión de `README.md` de infra y de helpdesk |
| Casos límite | Una prueba por fila de la tabla de `research.md` |

**Orden**: independiente del resto; el PR de infra y el de helpdesk (docs) no dependen entre sí.
