"""Training records for the MLflow adapter tests (LAB-119). The store fixtures live in ../conftest.py."""

from pathlib import Path

import pytest

from intent.artifacts import save_pipeline_artifact
from intent.constants import CANONICAL_LABELS, VARIANT_NAMES
from intent.models import build_tfidf_logreg_pipeline
from intent.tracking.port import CodeVersion, TrainingRecord, VariantRecord


def _variant(name: str, *, val_f1: float) -> VariantRecord:
    return VariantRecord(
        variant=name,
        best_params={} if name == "dummy_majority" else {"clf__C": 1.0},
        cv_f1_macro_mean=val_f1,
        cv_f1_macro_std=0.01,
        val_f1_macro=val_f1,
        val_accuracy=val_f1,
        val_brier_score=0.1,
        val_log_loss=0.4,
        val_ece=0.05,
        val_latency_ms_per_msg=0.2,
        requires_external_service=name == "embedding_logreg",
        per_class_val={label: {"precision": 0.9, "recall": 0.8} for label in CANONICAL_LABELS},
        confusion_matrix_val=[[3 if row == col else 0 for col in range(5)] for row in range(5)],
        param_grid={} if name == "dummy_majority" else {"clf__C": [0.5, 1.0]},
        embedding_model_name="bge-m3-deterministic-projection" if name == "embedding_logreg" else None,
    )


@pytest.fixture
def make_record(tmp_path: Path, synthetic_examples):
    """Factory of TrainingRecord backed by a real, small fitted pipeline saved under tmp_path."""
    pipeline = build_tfidf_logreg_pipeline()
    pipeline.fit([ex.text for ex in synthetic_examples], [ex.label for ex in synthetic_examples])
    artifact_path = tmp_path / "local" / "intent_classifier.joblib"
    artifact_sha256 = save_pipeline_artifact(pipeline, artifact_path)

    def _make(*, selected_variant: str = "tfidf_logreg", seed: int = 118) -> TrainingRecord:
        scores = dict(zip(VARIANT_NAMES, (0.07, 0.91, 0.90, 0.89), strict=True))
        return TrainingRecord(
            seed=seed,
            cv_folds=2,
            dataset_sha256="d" * 64,
            code_version=CodeVersion(commit="a" * 40, dirty="false"),
            split_counts={"train": 70, "val": 15, "test": 15},
            selected_variant=selected_variant,
            selection_reason="Seleccionada por mejor F1 macro en validación.",
            variants=tuple(_variant(name, val_f1=scores[name]) for name in VARIANT_NAMES),
            artifact_path=artifact_path,
            artifact_sha256=artifact_sha256,
            metadata={
                "dataset_path": str(tmp_path / "intents.jsonl"),
                "artifact_path": str(artifact_path),
                "selected_variant": selected_variant,
            },
        )

    return _make
