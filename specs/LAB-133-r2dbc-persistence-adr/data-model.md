# Data Model: LAB-133

La historia no cambia el esquema de ninguna base. Estas son las entidades de la comparación; viven como archivos en la
rama de la prueba.

## ComparisonQuery

| Campo | Descripción | Regla |
| --- | --- | --- |
| `id` | Id del caso golden | Uno de los 20 de research D-9 |
| `question` | Texto de la pregunta | Copiado sin cambios de `golden.jsonl` |
| `embeddingModel` | Modelo real del vector | `bge-m3`, igual al de los fragmentos guardados |
| `vector` | Vector de la pregunta | 1024 valores; se calcula una sola vez |

## ComparisonResult

Uno por consulta y modo (`VECTOR`, `HYBRID`): 40 en total.

| Campo | Descripción |
| --- | --- |
| `queryId`, `mode` | Qué se ejecutó |
| `jdbcHits`, `r2dbcHits` | Lista ordenada de `chunkId` y `score`; en `HYBRID` además `vectorRank`, `lexicalRank`, `fusedScore` |
| `vectorCandidates`, `lexicalCandidates` | Candidatos de cada rama, solo en `HYBRID` |
| `verdict` | `IGUAL`, `IGUAL_CON_EMPATE` o `DISTINTO` |

## Reglas de igualdad

- Mismos `chunkId`, en el mismo orden, con `score` y `fusedScore` que difieren como máximo en 0,000001.
- En `HYBRID`, además: mismos rangos por rama y mismos totales de candidatos.
- `IGUAL_CON_EMPATE`: solo cambia el orden entre fragmentos con la misma puntuación; cuenta como igual y se anota.
- Un empate justo en el límite puede cambiar qué fragmento entra: es `DISTINTO` hasta que se explique.
- Un resultado degradado o vacío en las dos vías es `DISTINTO`: no demuestra nada.

## Estado del ADR

- `propuesto` mientras haya algún `DISTINTO` sin explicar.
- `aceptado` cuando las 40 comparaciones son iguales, o cada diferencia tiene causa y solución escritas. Solo entonces
  se cambia la línea de estado de ADR-0011.
