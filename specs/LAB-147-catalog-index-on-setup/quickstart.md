# Quickstart: validar LAB-147

## Pruebas del script (sin Docker ni red)

```bash
bash scripts/tests/catalog-sync.test.sh        # en shoplab-infra
make test-ci-scripts                           # las ejecuta todas, como la CI
```

## Entorno nuevo (SC-001, FR-001, FR-002)

Requisitos: `shoplab-infra` y `shoplab-helpdesk` clonados uno junto al otro.

```bash
make destroy && make up        # entorno vacío
make seed                      # documentos + catálogo; la primera vez tarda ~11 min con GPU
curl -s "http://shoplab.localtest.me:8080/api/knowledge/products/search?query=perfume" | head -c 300
```

Esperado: `make seed` muestra el avance de la sincronización y termina con el resumen; la búsqueda devuelve resultados.

## Repetir (SC-002, FR-003)

```bash
make seed
```

Esperado: termina en ~1,5 min con `indexados 0` y `sin cambios` igual al número de productos.

## Fallos (SC-003, FR-002)

| Cómo provocarlo | Esperado |
|---|---|
| `CATALOG_SYNC_TIMEOUT=5 make seed` con el índice vacío | código distinto de 0 y mensaje de que la sincronización sigue en el servidor |
| Parar `retrieval-service` y `make seed` | falla pronto indicando que la API no responde |
| Ctrl+C durante la sincronización y repetir `make seed` | dice que ya hay una en marcha y espera a que acabe |

## Sin clúster (FR-005)

Con `make up-all` en `shoplab-helpdesk`:

```bash
INGRESS_PORT=8080 bash ../shoplab-infra/scripts/catalog-sync.sh
```
