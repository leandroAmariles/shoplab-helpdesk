# Contrato de línea de comandos

Desde `ml/`.

## `uv run python -m intent.train` (ampliado)

Conserva las opciones de LAB-118. Nuevas:

| Opción | Defecto | Efecto |
|---|---|---|
| `--tracking-uri` | `MLFLOW_TRACKING_URI` o `http://localhost:5001` | servidor de seguimiento |
| `--no-tracking` | desactivado | entrena sin registrar y lo avisa por `stderr` |

| Código | Significado |
|---|---|
| 0 | entrenado y registrado (o `--no-tracking`) |
| 1 | integridad o fuga de datos (igual que LAB-118) |
| 2 | configuración o ejecución (igual que LAB-118) |
| 3 | seguimiento no disponible |

- Con seguimiento activo, el preflight ocurre **antes** de entrenar. Si falla: código 3 y cómo levantar el perfil.
- Si el servidor cae después de entrenar: el artefacto local ya está guardado, no se crea versión y sale con código 3.
- Si gana una variante no autocontenida: se registran las ejecuciones, no se crea versión y se avisa (código 0).
- `run_training(...)` (función) usa `NullTracker` por defecto; solo la línea de comandos activa MLflow.

## `uv run python -m intent promote` (nuevo)

| Opción | Defecto | Efecto |
|---|---|---|
| `--version N` | la del alias `challenger` | versión candidata |
| `--dataset` | `data/intents/intents.jsonl` | dataset cuyo `test` se evalúa |
| `--tracking-uri` | como en `train` | servidor |
| `--reevaluate-champion` | desactivado | si el `champion` se midió con otro dataset, lo reevalúa antes de decidir y advierte del posible solape con su entrenamiento |
| `--bootstrap` | desactivado | permite designar `champion` cuando hubo uno y ya no existe |

| Código | `outcome` |
|---|---|
| 0 | `first`, `promoted` |
| 1 | `not_promoted`, `not_comparable` |
| 2 | `rejected` o error de configuración (incluye bloqueo ocupado) |
| 3 | seguimiento no disponible |

Salida: la decisión con motivo, versiones y ambos F1 macro. Una versión ya evaluada sobre el mismo dataset no se vuelve a
evaluar.
