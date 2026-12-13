# Validación: LAB-133

Evidencia de la prueba de concepto, obtenida el 2026-12-13.

## Qué se ejecutó

- Rama `chore/LAB-133-r2dbc-poc` de `shoplab-retrieval-service`, commit
  `0fe8c1603beb17688fab5b0e4964be24d712691c` (solo local, sin publicar).
- PostgreSQL 16.15 con pgvector 0.8.7 del compose, base `retrieval`: 143 fragmentos de conocimiento y 32 951 de
  catálogo, todos con `bge-m3`.
- 25 documentos indexados: los 24 de `data/kb` y `shipping-01-delivery-times` cargado además como PDF.
- 20 consultas del golden dataset (`shoplab-eval` `d49a162`): `G001`-`G004`, `G015`-`G018`, `G029`-`G032`,
  `G043`-`G046`, `G057`-`G060`.

## Pruebas del servicio

| Momento | Pruebas | Fallos | Omitidas |
| --- | --- | --- | --- |
| Antes de los cambios (T001) | 492 | 0 | 0 |
| Con las tres dependencias (T002) | 492 | 0 | 0 |
| Con la prueba de concepto (T016) | 505 | 0 | 1 (la paridad, que necesita el compose) |

`mvn checkstyle:check` pasa y `git diff origin/main -- src/main` está vacío.

## Paridad entre JDBC y R2DBC

| Vector | Plan | IGUAL | IGUAL_CON_EMPATE | DISTINTO |
| --- | --- | --- | --- | --- |
| códec | el que elige PostgreSQL | 40 | 0 | 0 |
| códec | HNSW forzado | 40 | 0 | 0 |
| texto | el que elige PostgreSQL | 40 | 0 | 0 |
| texto | HNSW forzado | 40 | 0 | 0 |

Comprobación de que la comparación detecta diferencias: pidiendo a la vía R2DBC un resultado menos, las 40 salen
`DISTINTO`; al revertirlo, las 40 vuelven a `IGUAL`.

### Uso del índice HNSW

Con los datos actuales PostgreSQL **no usa** el índice HNSW en la búsqueda de conocimiento: filtra por
`chunk_knowledge_type_idx` y ordena exacto. `enable_seqscan=off`, como preveía el diseño, no bastó; hubo que
desactivar también `enable_bitmapscan` y `enable_sort`. La prueba falla si el plan forzado no usa
`chunk_knowledge_embedding_hnsw_idx`.

Plan elegido por PostgreSQL:

```text
Limit  (cost=88.22..88.23 rows=5 width=423)
  ->  Sort  (cost=88.22..88.23 rows=5 width=423)
        ->  Nested Loop  (cost=67.07..88.16 rows=5 width=423)
              ->  Seq Scan on document d  (cost=0.00..1.31 rows=1 width=80)
              ->  Bitmap Heap Scan on chunk c  (cost=67.07..86.74 rows=5 width=545)
                          ->  Bitmap Index Scan on chunk_knowledge_type_idx  (cost=0.00..8.82 rows=136 width=0)
                          ->  Bitmap Index Scan on chunk_document_id_chunk_index_key  (cost=0.00..57.96 rows=1273 width=0)
```

Plan forzado:

```text
Limit  (cost=525.17..1076.75 rows=5 width=423)
  ->  Nested Loop  (cost=525.17..1076.75 rows=5 width=423)
        ->  Index Scan using chunk_knowledge_embedding_hnsw_idx on chunk c  (cost=525.02..1066.72 rows=136 width=545)
              ->  Index Scan using document_pkey on document d  (cost=0.14..0.25 rows=1 width=80)
```

Entre los dos planes, 0 de 40 comparaciones cambian en el primer fragmento o en su puntuación.

### Detalle por consulta

Primer fragmento, puntuación y candidatos de la ejecución con códec.

| Consulta | Modo | Resultados | Primer fragmento | Puntuación | Candidatos | codec | codec, HNSW | texto | texto, HNSW |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| G001 | VECTOR | 5/5 | payments-05-faq-payments.md #3 | 0.686259 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G001 | HYBRID | 5/5 | payments-03-boleto-and-vouchers.md #3 | 0.632181 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G002 | VECTOR | 5/5 | payments-05-faq-payments.md #2 | 0.707966 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G002 | HYBRID | 5/5 | payments-05-faq-payments.md #2 | 0.707966 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G003 | VECTOR | 5/5 | payments-05-faq-payments.md #4 | 0.675421 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G003 | HYBRID | 5/5 | returns-03-refunds.md #1 | 0.608952 | 20/14 vs 20/14 | IGUAL | IGUAL | IGUAL | IGUAL |
| G004 | VECTOR | 5/5 | payments-01-payment-methods.md #2 | 0.698432 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G004 | HYBRID | 5/5 | payments-04-payment-issues.md #1 | 0.607702 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G015 | VECTOR | 5/5 | privacy-05-faq-privacy.md #5 | 0.631482 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G015 | HYBRID | 5/5 | privacy-05-faq-privacy.md #5 | 0.631482 | 20/17 vs 20/17 | IGUAL | IGUAL | IGUAL | IGUAL |
| G016 | VECTOR | 5/5 | privacy-05-faq-privacy.md #4 | 0.707215 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G016 | HYBRID | 5/5 | privacy-05-faq-privacy.md #5 | 0.603765 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G017 | VECTOR | 5/5 | privacy-01-privacy-policy.md #1 | 0.592382 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G017 | HYBRID | 5/5 | shipping-01-delivery-times.md #0 | 0.520561 | 20/8 vs 20/8 | IGUAL | IGUAL | IGUAL | IGUAL |
| G018 | VECTOR | 5/5 | privacy-04-cookies.md #1 | 0.684081 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G018 | HYBRID | 5/5 | privacy-04-cookies.md #1 | 0.684081 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G029 | VECTOR | 5/5 | returns-05-faq-returns.md #2 | 0.725025 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G029 | HYBRID | 5/5 | returns-01-return-policy.md #1 | 0.707313 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G030 | VECTOR | 5/5 | returns-05-faq-returns.md #2 | 0.684444 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G030 | HYBRID | 5/5 | returns-05-faq-returns.md #1 | 0.660575 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G031 | VECTOR | 5/5 | returns-01-return-policy.md #1 | 0.553693 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G031 | HYBRID | 5/5 | returns-01-return-policy.md #1 | 0.553693 | 20/3 vs 20/3 | IGUAL | IGUAL | IGUAL | IGUAL |
| G032 | VECTOR | 5/5 | returns-05-faq-returns.md #1 | 0.661530 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G032 | HYBRID | 5/5 | returns-05-faq-returns.md #1 | 0.661530 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G043 | VECTOR | 5/5 | shipping-05-faq-shipping.md #1 | 0.696255 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G043 | HYBRID | 5/5 | shipping-01-delivery-times.pdf #2 | 0.655965 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G044 | VECTOR | 5/5 | shipping-01-delivery-times.md #2 | 0.567535 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G044 | HYBRID | 5/5 | shipping-01-delivery-times.md #2 | 0.567535 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G045 | VECTOR | 5/5 | shipping-04-delivery-issues.md #3 | 0.614377 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G045 | HYBRID | 5/5 | shipping-05-faq-shipping.md #1 | 0.601443 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G046 | VECTOR | 5/5 | shipping-05-faq-shipping.md #3 | 0.704066 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G046 | HYBRID | 5/5 | shipping-05-faq-shipping.md #3 | 0.704066 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G057 | VECTOR | 5/5 | warranty-01-legal-warranty.md #1 | 0.544162 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G057 | HYBRID | 5/5 | warranty-03-warranty-claims.md #1 | 0.517433 | 20/17 vs 20/17 | IGUAL | IGUAL | IGUAL | IGUAL |
| G058 | VECTOR | 5/5 | warranty-04-faq-warranty.md #3 | 0.628894 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G058 | HYBRID | 5/5 | warranty-01-legal-warranty.md #1 | 0.612809 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G059 | VECTOR | 5/5 | warranty-01-legal-warranty.md #1 | 0.673773 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G059 | HYBRID | 5/5 | warranty-01-legal-warranty.md #1 | 0.673773 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |
| G060 | VECTOR | 5/5 | warranty-04-faq-warranty.md #4 | 0.650463 | - | IGUAL | IGUAL | IGUAL | IGUAL |
| G060 | HYBRID | 5/5 | warranty-04-faq-warranty.md #4 | 0.650463 | 20/20 vs 20/20 | IGUAL | IGUAL | IGUAL | IGUAL |


## Comprobaciones aisladas

`R2dbcPgvectorChecksTests`, 12 pruebas sobre Testcontainers, sin fallos.

| Comprobación | Resultado |
| --- | --- |
| Escribir y leer 1024 valores con el códec del driver | Exacto, incluidos `-0.0` y un subnormal cercano al mínimo |
| Escribir como texto y leer | Mismos valores que con el códec |
| Vector nulo | Se enlaza con `bindNull(..., Vector.class)` |
| Vector de 1023 valores | La base lo rechaza |
| Conexión abierta antes de `CREATE EXTENSION` | Sin códec: `Cannot encode parameter`; una conexión nueva sí lo tiene |
| `SET LOCAL` de `ef_search` e `iterative_scan` | Activos dentro; por defecto tras éxito, error y cancelación |
| Cancelar la suscripción | La sentencia **sigue activa** en `pg_stat_activity` |
| Cancelar y además `cancelRequest()` | La sentencia se detiene |
| `SET LOCAL statement_timeout` | La base corta la sentencia |
| `ConnectionFactory` presente | Spring Boot no crea el `DataSource` JDBC |

Las pruebas corren con el BlockHound de la suite, sin hallazgos.

### `search_path`

Comprobado a mano sobre la base del compose:

```bash
docker exec shoplab-postgres-1 psql -U shoplab -d retrieval \
  -c "SET search_path = retrieval; SELECT '[1]'::public.vector <=> '[1]'::public.vector;"
# ERROR:  operator does not exist: public.vector <=> public.vector
```

El rol `retrieval` tiene `"$user", public`, que es lo que usó la paridad.

## Criterios de aceptación de LAB-133

| Criterio | Dónde se cumple |
| --- | --- |
| ADR que sustituye a ADR-0011 en la persistencia; índice "parcialmente sustituido" | [ADR-0041](../../docs/adr/0041-persistencia-reactiva-con-r2dbc.md), `docs/adr/README.md` y la línea de estado de ADR-0011 |
| Driver, pool, Spring Data R2DBC, Flyway, transacciones y "ningún acceso JDBC fuera de Flyway" | ADR-0041, "Librerías y uso" y "Flyway y JDBC" |
| Prueba de concepto con los mismos resultados en 20 consultas | "Paridad entre JDBC y R2DBC" de este documento |
| Cómo viaja `vector` y cómo se fijan `ef_search` e `iterative_scan` | ADR-0041, "pgvector"; "Comprobaciones aisladas" |
| Impacto en el outbox de LAB-112 | ADR-0041, "Outbox": regla de diseño, porque no existe ninguna tabla `outbox` |
| Orden de migración y vuelta atrás | ADR-0041, "Orden de migración y vuelta atrás" |

No cambia ningún contrato HTTP, esquema de datos ni código de producción.

## Contraste con LAB-134 a LAB-142

Leídas en Jira el 2026-12-13. No se ha editado ninguna.

| Historia | Qué hay que tener en cuenta |
| --- | --- |
| LAB-134 | El `search_path` de la conexión debe incluir `public`. Flyway debe ejecutarse antes de que el pool abra conexiones, también con `pool.initial-size`. Su `DataSource` no es bean, pero `ModuleSchemaMigrator` (`eval`, `chat`, `retrieval`) lo recibe hoy como bean |
| LAB-136 | Contradicción: pide conservar el adaptador JDBC y a la vez "sin `BlockingCalls`" con la regla de arquitectura activa. El ADR lo resuelve dejando `BlockingCalls` solo en ese adaptador |
| LAB-136 y LAB-142 | LAB-136 pone `r2dbc` por defecto y LAB-142 activa cada servicio con un commit en `shoplab-infra`. El ADR lo concilia fijando `jdbc` en `dev` antes de la release |
| LAB-137, LAB-139 | Cancelar la consulta necesita `cancelRequest()`; falta probar que no alcance a otra sentencia de la misma conexión |
| LAB-138 | La escritura de vectores por lotes no se ha probado |
| LAB-139 | Con los datos actuales la búsqueda de conocimiento no usa HNSW; su prueba con `EXPLAIN` necesita más datos o forzar el plan |

## Cómo repetirlo

Ver [quickstart.md](quickstart.md). Las órdenes de paridad y de comprobaciones se ejecutaron sobre el commit indicado.
La carga del corpus en un volumen vacío **no** se probó, porque los documentos ya estaban indexados, y la repetición la
hizo el mismo autor, no una segunda persona (SC-004).
