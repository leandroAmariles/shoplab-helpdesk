# Plan: Dependabot solo vigila lo que existe (LAB-156)

## Causas

- `helpdesk` declaraba carpetas que se movieron a otros repositorios, e `infra/` no tiene Dockerfile.
- En `frontend`, además, las actualizaciones fallan con `ERESOLVE`: la agrupación de `@angular/*` no se llevó allí.

## Cambios y equivalencias (SC-002)

| Entrada retirada de `helpdesk` | Equivalente |
|---|---|
| `npm` `/frontend`, con agrupación de Angular | `frontend`: ya vigilaba `npm`; se añade la agrupación |
| `docker` `/frontend` | `frontend`: se añade, sin saltos de versión mayor de `node` |
| `pip` `/ingest` | `ingest`: ya existía |
| `docker` `/ingest` | `ingest`: se añade, sin saltos de versión mayor o menor de `python` |
| `pip` `/eval` | `eval`: ya existía; no tiene Dockerfile |
| `docker` `/infra` | Sin equivalente: no hay Dockerfile; las imágenes están en compose, que sigue vigilado |
| Registro npm privado | No se traslada: `frontend` excluye `shoplab-contracts`, que se actualiza a mano |

## Fuera de alcance

- Proyectos Python de `helpdesk` (FR-003).
- Los PR de Dependabot abiertos en `frontend`, `ingest` y `eval` con CI en rojo, anteriores a LAB-153 y LAB-154.
