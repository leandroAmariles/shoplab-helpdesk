# Validación: LAB-147

Estado: implementado y verificado contra dev; falta el entorno nuevo completo (T012, SC-001) porque exige borrar la base
de dev.

## Qué cambia

`make seed` (en `shoplab-infra`) sincroniza el catálogo de productos después de cargar los documentos, con
`scripts/catalog-sync.sh`: espera el resultado mostrando el avance y falla con código ≠ 0 y un mensaje claro si no termina
en `COMPLETED`. Ver [research.md](./research.md) para la tabla de situaciones.

## Pruebas

- `scripts/tests/catalog-sync.test.sh` (corre en CI con `make test-ci-scripts`): 16 comprobaciones con un `curl` simulado,
  escritas antes del script; cubren cada fila de la tabla de `research.md`.
- `check-layout.sh` y `check-pins.sh`: correctos.

## Contra dev (servicio real)

| Caso | Resultado |
|---|---|
| Repetir con el índice cargado (SC-002, FR-003) | 86 s, `indexados 0`, `sin cambios 32951`, `fallidos 0`, código 0 |
| Ya había una sincronización en marcha (`409`) | espera a la existente y termina en `COMPLETED`, código 0 |
| API sin respuesta (`INGRESS_PORT=9`) | falla al instante: «la API no responde…», código 1 |

La prueba contra el servicio real encontró un fallo que las pruebas simuladas no ven: `lib.sh` fija `MSYS_NO_PATHCONV=1` y el
`curl` de Windows no entiende la ruta `/tmp/...` de un archivo temporal, así que el cuerpo llegaba vacío. El script ya no usa
archivos temporales.

## Pendiente

| Tarea | Qué comprobar |
|---|---|
| T012 | `make destroy && make up && make seed` en un entorno vacío: la sincronización completa (~11 min con GPU) y «perfume» devuelve resultados (SC-001) |

## Fuera de alcance

- `make up` no lanza la sincronización (alargaría el arranque ~11 min).
- No se tocó `retrieval-service`: la sincronización existente ya es idempotente.
