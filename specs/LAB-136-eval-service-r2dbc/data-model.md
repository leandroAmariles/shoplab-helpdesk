# Data Model: LAB-136

La historia no añade entidades de negocio ni cambia ningún esquema ni migración. Las tres tablas son las de LAB-31
(`shoplab-eval-service/src/main/resources/db/migration/eval/V2__evaluation_history.sql`) y las posee solo `eval-service`.

## Tablas y cómo las trata cada adaptador

| Tabla | Qué es | Escribe | Lee |
| --- | --- | --- | --- |
| `eval.eval_run` | Una ejecución: tipo, fechas, origen, modelos, `prompts`, `judge`, `evaluator` y `retrieval_config` (`jsonb`) | `INSERT … RETURNING id` | cabecera, listado, comparación |
| `eval.eval_case` | Una revisión de un caso del dataset, única por (`case_id`, `content_hash`) | `INSERT … ON CONFLICT … RETURNING id, (xmax = 0) AS inserted` | detalle (pregunta, referencia, documentos esperados) |
| `eval.eval_result` | Lo que dio un caso en una ejecución: `case_kind`, `scores` (`jsonb`), `retrieved_documents` (`text[]`), `abstained`, `trace_id` | un `INSERT` por resultado | detalle, resumen y medias |

## Tipos que cruzan el límite del driver

| Columna | Tipo PostgreSQL | Tipo Java del dominio | Nulo permitido |
| --- | --- | --- | --- |
| `eval_run.id`, `eval_case.id`, `eval_result.run_ref/case_ref` | `bigint` | `long` | no |
| `started_at`, `finished_at`, `recorded_at` | `timestamptz` | `Instant` (vía `OffsetDateTime` UTC) | no |
| `prompts`, `retrieval_config` | `jsonb` | listas y mapas del dominio | no |
| `judge`, `evaluator` | `jsonb` | `JudgeInfo`, `EvaluatorInfo` | sí (solo `QUALITY` los tiene) |
| `commit_sha`, `assistant_model` | `text` | `String` | sí |
| `cases_measured`, `cases_excluded` | `integer` | `int` | no |
| `expected_documents`, `retrieved_documents` | `text[]` | `List<String>` | no |
| `scores` | `jsonb` | `Map<String, Double>` (valores `null` posibles) | no |
| `abstained` | `boolean` | `Boolean` | sí |
| `trace_id` | `text` | `String` | sí |
| media de una métrica (`avg(...)`) | `numeric` | `MetricStat.mean` (`Double`) | sí (sin valores) |
| conteo de una métrica | `bigint` | `int` | no |

## Reglas de equivalencia

- Los valores que lee R2DBC son iguales a los que lee JDBC en las mismas filas (misma ejecución, mismos números, mismas
  listas y mismo orden).
- Una fila escrita por un adaptador la lee el otro sin diferencias.
- Una ejecución se escribe entera o no se escribe: ninguna tabla conserva filas de una ejecución fallida ni revisiones de
  caso creadas por ella.
- No se guarda el texto de una respuesta del asistente ni de un fragmento (LAB-31): esta historia no lo cambia.

## Estado

No hay estados nuevos. El modo de persistencia (`jdbc` o `r2dbc`) es configuración, no dato.
