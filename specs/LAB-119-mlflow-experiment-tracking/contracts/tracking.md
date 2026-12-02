# Contrato de lo registrado en MLflow

Experimento: `intent-classifier`. Modelo registrado: `intent-classifier`.

## Ejecución padre (`train-<variante>-seed<n>`)

**Parámetros**: `seed`, `cv_folds`, `selected_variant`, `train_count`, `val_count`, `test_count`, `selected.<hiperparámetro>`.

**Etiquetas**: `shoplab.git_commit`, `shoplab.git_dirty`, `shoplab.dataset_sha256`, `shoplab.run_kind=training`,
`shoplab.selection_reason`, `shoplab.registration_complete` | `shoplab.failure_reason`, `mlflow.user=developer`,
`mlflow.source.name=intent.train`.

**Métricas**: las de la variante ganadora (nombres de abajo). Las añade `promote`: `test_f1_macro`, `test_accuracy`,
`test_precision_<clase>`, `test_recall_<clase>`.

**Artefactos**: `train_metadata.json` (rutas relativas), `confusion_matrix_val.png` y `.json`; tras `promote`,
`eval_report.json` (rutas relativas) y `confusion_matrix_test.png` y `.json`.

## Ejecuciones hijas (una por variante, nombre = variante)

Mismas etiquetas de commit y hash, más `shoplab.run_kind=variant`, `shoplab.requires_external_service` y, para
embeddings, `shoplab.embedding_model_name`.

**Parámetros**: `variant`, `best.<hiperparámetro>`, `grid` (JSON de la rejilla evaluada).

**Métricas** (mismo conjunto en las cuatro): `cv_f1_macro_mean`, `cv_f1_macro_std`, `val_f1_macro`, `val_accuracy`,
`val_brier_score`, `val_log_loss`, `val_ece`, `val_latency_ms_per_msg`, `val_precision_<clase>`, `val_recall_<clase>`.

**Artefactos**: `confusion_matrix_val.png` y `.json`.

Las latencias dependen de la máquina; el resto es determinista para el mismo commit, dataset y semilla.

## Versión del modelo

- **Tipo**: `pyfunc`; artefacto `pipeline` = el `joblib` de LAB-118; código `intent` e `intent_dataset` incluido.
- **Entrada**: `text` (string, obligatorio).
- **Salida**: `intent` (string), `proba_politica`, `proba_producto`, `proba_pedido`, `proba_escalado`, `proba_charla`
  (double; suman 1).
- **Ejemplo de entrada**: `{"text": "donde esta mi pedido [ID]"}`.
- **Requisitos fijados**: versiones instaladas de `mlflow`, `scikit-learn`, `numpy`, `pandas`, `joblib`.
- **Etiquetas al crear**: `shoplab.dataset_sha256`, `shoplab.git_commit`, `shoplab.git_dirty`, `shoplab.artifact_sha256`.
- **Etiquetas de evaluación**: `shoplab.test_f1_macro`, `shoplab.test_dataset_sha256`.
- **Etiquetas de decisión** (la última): `shoplab.promotion.outcome`, `.reason`, `.champion_version`, `.champion_f1`,
  `.candidate_f1`, `.decided_at`. El historial completo se acumula en el artefacto `promotion_history.json` de la
  ejecución.

## Etiqueta del modelo registrado

`shoplab.champion_history=true`: alguna vez hubo `champion`. Se pone al asignar el alias.

## Alias

`challenger`: última versión registrada. `champion`: modelo en uso. Consumo:
`models:/intent-classifier@champion`.

Entradas rechazadas: texto vacío o nulo, tipo no textual, falta la columna `text`. Una columna sobrante se ignora con
aviso.
