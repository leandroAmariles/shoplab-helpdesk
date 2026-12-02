# Data Model: LAB-119

No hay tablas propias: las crea y migra MLflow en el esquema `mlflow`. Aquí se fija **cómo usa el proyecto** sus
entidades y los tipos de dominio nuevos. Los nombres exactos de métricas y etiquetas están en
[contracts/tracking.md](contracts/tracking.md).

## Entidades en MLflow

| Entidad | Identidad | Contenido | Relaciones |
|---|---|---|---|
| Experimento | nombre `intent-classifier` | agrupa ejecuciones | 1 → N ejecuciones |
| Ejecución de entrenamiento (padre) | `run_id` | semilla, variante ganadora, commit, hash, particiones, métricas de la ganadora, artefactos | 1 → 4 hijas; 0..1 versión |
| Ejecución de variante (hija) | `run_id` + `parent` | hiperparámetros y métricas de una variante | pertenece a un padre |
| Modelo registrado | `intent-classifier` | versiones y alias | 1 → N versiones |
| Versión de modelo | número creciente | `pyfunc`, firma, ejemplo, etiquetas de evaluación y decisión | 1 ejecución padre de origen |
| Alias | `challenger`, `champion` | puntero a una versión | como máximo una versión por alias |

## Tipos de dominio (`intent`)

### `CodeVersion`

| Campo | Tipo | Regla |
|---|---|---|
| `commit` | str | 40 caracteres hexadecimales o `unknown` |
| `dirty` | str | `true`, `false` o `unknown`; ignora `ml/artifacts/intent/*.json` |

### `TrainingRecord`

Lo que `train` entrega al `ExperimentTracker`: `seed`, `cv_folds`, `dataset_sha256`, `code_version`, `split_counts`,
`selected_variant`, `selection_reason`, `variants` (lista de `VariantRecord`), `artifact_path`, `artifact_sha256`.

`VariantRecord`: los campos de `VariantComparisonEntry` más `per_class_val` (precisión y recall), `confusion_matrix_val`
(5×5, orden canónico), `param_grid` y, solo para embeddings, `embedding_model_name`.

### `CandidateEvaluation`

| Campo | Tipo | Regla |
|---|---|---|
| `version` | int | versión del registro |
| `test_f1_macro` | float \| None | finito y en [0, 1]; redondeado a 6 decimales |
| `test_dataset_sha256` | str \| None | hash normalizado del dataset evaluado |

### `PromotionDecision`

| Campo | Tipo |
|---|---|
| `outcome` | `first`, `promoted`, `not_promoted`, `not_comparable`, `rejected` |
| `reason` | texto en español |
| `candidate_version`, `candidate_f1` | int, float \| None |
| `champion_version`, `champion_f1` | int \| None, float \| None |
| `decided_at` | ISO-8601 UTC |

## Regla de promoción (`decide`, función pura)

Se evalúa en este orden; gana la primera fila que se cumple.

| # | Condición | `outcome` | ¿Mueve `champion`? |
|---|---|---|---|
| 1 | métrica o hash del candidato ausente o inválido | `rejected` | No |
| 2 | no hay `champion`, hubo uno antes y no se pidió `--bootstrap` | `rejected` | No |
| 3 | no hay `champion` | `first` | Sí |
| 4 | el candidato ya es el `champion` | `not_promoted` | No |
| 5 | métrica o hash del `champion` ausente o inválido | `rejected` | No |
| 6 | `test_dataset_sha256` distinto | `not_comparable` | No |
| 7 | `candidate_f1 > champion_f1` | `promoted` | Sí |
| 8 | resto (empate o peor) | `not_promoted` | No |

Antes de evaluar, el servicio exige que el hash de entrenamiento de la candidata coincida con el del dataset actual; si
no, devuelve `rejected` (evaluar en un `test` que pudo ver al entrenar no es válido).

## Estados

**Ejecución padre**: `RUNNING` → `FINISHED` (con etiqueta `shoplab.registration_complete=true`, puesta al final) o
`FAILED` (con `shoplab.failure_reason`). Una ejecución sin esa etiqueta está incompleta, aunque quedara `RUNNING` porque
el servidor cayó.

**Versión**: creada → alias `challenger` → evaluada (`test_f1_macro`) → decidida (`first`/`promoted` reciben `champion`;
el resto conserva `challenger`). Una versión nueva se lleva `challenger`; el `champion` anterior pierde su alias al
moverse y conserva su historial de etiquetas.
