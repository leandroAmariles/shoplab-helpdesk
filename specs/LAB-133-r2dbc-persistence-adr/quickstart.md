# Quickstart: repetir la prueba de concepto

La rama de la prueba trae las pruebas, las 20 consultas y sus vectores.

## Requisitos

- Docker, Java 21, Maven con acceso al paquete `shoplab-contracts`.
- `shoplab-helpdesk` y `shoplab-retrieval-service` (rama `chore/LAB-133-r2dbc-poc`) como carpetas hermanas;
  `shoplab-eval` solo hace falta para regenerar los vectores.
- Sin `make forward` activo: usa los mismos puertos que el compose.

## 1. Levantar el entorno y cargar el corpus

En `shoplab-helpdesk`:

```bash
make up-all
curl -s localhost:8082/api/documents
```

Si la lista está vacía:

```bash
for f in data/kb/*-[0-9][0-9]-*.md; do curl -s -F "file=@$f" localhost:8082/api/documents; echo; done
```

Esperado: al menos los 24 documentos de `data/kb` en estado `INDEXED`.

## 2. Vectores de consulta

Solo si hay que regenerarlos; la rama los trae calculados. Cada pregunta de la lista (research D-9) se envía a
`POST http://localhost:4000/v1/embeddings` con el modelo `embeddings` y la clave virtual local de retrieval.

## 3. Paridad (contra el compose)

En `shoplab-retrieval-service`, con la contraseña de `RETRIEVAL_DB_PASSWORD` de `infra/.env` en la variable de entorno
`SHOPLAB_POC_DB_PASSWORD`:

```bash
mvn test -Dtest=R2dbcSearchParityTests -Dshoplab.poc.db=localhost:5432/retrieval
```

Sin `shoplab.poc.db` la prueba se omite, así que CI no la ejecuta.

Esperado: 40 comparaciones `IGUAL` o `IGUAL_CON_EMPATE` (ver [data-model.md](data-model.md)) y una tabla en
`target/r2dbc-parity-<codec|text>[-forced].md`, con el `EXPLAIN` de la consulta vectorial. Se repite añadiendo
`-Dshoplab.poc.force-index=true`, y las dos ejecuciones otra vez con `-Dshoplab.poc.vector-binding=text` (por defecto
`codec`).

## 4. Comprobaciones aisladas (Testcontainers)

```bash
mvn test -Dtest=R2dbcPgvectorChecksTests
```

Esperado:

- Un vector escrito se lee igual, con códec y con texto.
- `ef_search` e `iterative_scan` no quedan en la conexión tras éxito, error ni cancelación.
- Queda registrado si la sentencia sigue activa en `pg_stat_activity` tras cancelar, con y sin `cancelRequest()`, y que
  `statement_timeout` la corta.
- Con un `ConnectionFactory` presente no hay `DataSource` autoconfigurado.

## 5. Cierre

Copiar la tabla, los resultados de las comprobaciones y el commit de la rama a `validation.md`.
