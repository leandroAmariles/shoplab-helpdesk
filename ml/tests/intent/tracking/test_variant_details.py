"""Per-class detail of every compared variant, without changing the LAB-118 outputs (LAB-119)."""

from collections import Counter
from pathlib import Path

import pytest

from intent.constants import CANONICAL_LABELS, VARIANT_NAMES
from intent.embeddings import build_deterministic_embeddings_cache
from intent.models import compare_and_select_variants
from intent.train import run_training
from intent_dataset.dataset import dump_examples

ENTRY_KEYS = {
    "variant",
    "best_params",
    "cv_f1_macro_mean",
    "cv_f1_macro_std",
    "val_f1_macro",
    "val_accuracy",
    "val_brier_score",
    "val_log_loss",
    "val_ece",
    "val_latency_ms_per_msg",
    "requires_external_service",
}
METADATA_KEYS = {
    "schema_version",
    "seed",
    "dataset_path",
    "dataset_sha256",
    "split_counts",
    "selected_variant",
    "selection_reason",
    "artifact_path",
    "artifact_sha256",
    "cv_folds",
    "variants",
    "top_features_by_class",
    "environment",
}


_SELECTION: list = []


@pytest.fixture
def selection(synthetic_examples, tmp_path: Path):
    """Comparing the four variants takes a few seconds: done once and reused by the tests of this module."""
    if not _SELECTION:
        cache = tmp_path / "cache.npz"
        build_deterministic_embeddings_cache(synthetic_examples, cache, seed=118)
        _SELECTION.append(
            compare_and_select_variants(
                [ex for ex in synthetic_examples if ex.split == "train"],
                [ex for ex in synthetic_examples if ex.split == "val"],
                embeddings_cache_path=cache,
                cv_folds=2,
            )
        )
    return _SELECTION[0]


def test_every_variant_reports_precision_and_recall_per_class(selection) -> None:
    assert set(selection.val_details) == set(VARIANT_NAMES)
    for details in selection.val_details.values():
        assert set(details.per_class) == set(CANONICAL_LABELS)
        for values in details.per_class.values():
            assert set(values) == {"precision", "recall"}
            assert all(0.0 <= value <= 1.0 for value in values.values())


def test_confusion_matrix_rows_are_real_labels_in_canonical_order(selection, synthetic_examples) -> None:
    support = Counter(ex.label for ex in synthetic_examples if ex.split == "val")
    for details in selection.val_details.values():
        matrix = details.confusion_matrix
        assert len(matrix) == 5 and all(len(row) == 5 for row in matrix)
        assert [sum(row) for row in matrix] == [support[label] for label in CANONICAL_LABELS]


def test_evaluated_grid_is_exposed(selection) -> None:
    assert selection.val_details["dummy_majority"].param_grid == {}
    assert "clf__C" in selection.val_details["tfidf_logreg"].param_grid
    assert "clf__estimator__C" in selection.val_details["tfidf_linearsvc"].param_grid
    assert "clf__C" in selection.val_details["embedding_logreg"].param_grid


def test_comparison_entry_serialization_is_unchanged(selection) -> None:
    for entry in selection.variants:
        assert set(entry.to_dict()) == ENTRY_KEYS


def test_train_metadata_keys_are_unchanged(synthetic_examples, tmp_path: Path) -> None:
    dataset = tmp_path / "intents.jsonl"
    dump_examples(synthetic_examples, dataset)

    metadata = run_training(
        dataset_path=dataset,
        embeddings_cache_path=tmp_path / "cache.npz",
        artifact_path=tmp_path / "model.joblib",
        metadata_out_path=tmp_path / "meta.json",
        cv_folds=2,
    )

    assert set(metadata) == METADATA_KEYS
