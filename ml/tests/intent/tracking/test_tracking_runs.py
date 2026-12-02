"""What a training leaves in MLflow, on a temporary SQLite store (LAB-119)."""

import getpass
import json
import socket
from pathlib import Path

import pytest
from mlflow import MlflowClient

from intent.constants import CANONICAL_LABELS, EXPERIMENT_NAME, VARIANT_NAMES
from intent.errors import TrackingUnavailableError
from intent.tracking.mlflow_adapter import MlflowExperimentTracker
from intent.tracking.port import CodeVersion

VARIANT_METRICS = {
    "cv_f1_macro_mean",
    "cv_f1_macro_std",
    "val_f1_macro",
    "val_accuracy",
    "val_brier_score",
    "val_log_loss",
    "val_ece",
    "val_latency_ms_per_msg",
    *(f"val_precision_{label}" for label in CANONICAL_LABELS),
    *(f"val_recall_{label}" for label in CANONICAL_LABELS),
}


def _runs(uri: str, kind: str):
    client = MlflowClient(uri)
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    return client.search_runs([experiment.experiment_id], f"tags.`shoplab.run_kind` = '{kind}'")


def _track(uri: str, record):
    tracker = MlflowExperimentTracker(uri)
    tracker.start(seed=record.seed, dataset_sha256=record.dataset_sha256, code_version=record.code_version)
    return tracker.record(record)


def _artifact_names(uri: str, run_id: str) -> set[str]:
    return {item.path for item in MlflowClient(uri).list_artifacts(run_id)}


def test_parent_run_holds_params_tags_metrics_and_artifacts(tracking_uri: str, make_record) -> None:
    record = make_record()

    result = _track(tracking_uri, record)

    [parent] = _runs(tracking_uri, "training")
    assert result.run_id == parent.info.run_id
    assert parent.info.status == "FINISHED"
    assert parent.info.run_name == "train-tfidf_logreg-seed118"
    assert parent.data.params == {
        "seed": "118",
        "cv_folds": "2",
        "selected_variant": "tfidf_logreg",
        "train_count": "70",
        "val_count": "15",
        "test_count": "15",
        "selected.clf__C": "1.0",
    }
    expected_tags = {
        "shoplab.git_commit": "a" * 40,
        "shoplab.git_dirty": "false",
        "shoplab.dataset_sha256": "d" * 64,
        "shoplab.run_kind": "training",
        "shoplab.selection_reason": record.selection_reason,
        "shoplab.registration_complete": "true",
        "mlflow.user": "developer",
        "mlflow.source.name": "intent.train",
    }
    assert {key: parent.data.tags.get(key) for key in expected_tags} == expected_tags
    assert set(parent.data.metrics) == VARIANT_METRICS
    assert parent.data.metrics["val_f1_macro"] == pytest.approx(0.91)
    assert {"train_metadata.json", "confusion_matrix_val.png", "confusion_matrix_val.json"} <= _artifact_names(
        tracking_uri, parent.info.run_id
    )


def test_each_variant_gets_a_child_run(tracking_uri: str, make_record) -> None:
    _track(tracking_uri, make_record())

    [parent] = _runs(tracking_uri, "training")
    children = _runs(tracking_uri, "variant")
    assert sorted(child.info.run_name for child in children) == sorted(VARIANT_NAMES)
    for child in children:
        assert child.data.tags["mlflow.parentRunId"] == parent.info.run_id
        assert child.info.status == "FINISHED"
        assert child.data.params["variant"] == child.info.run_name
        assert json.loads(child.data.params["grid"]) == (
            {} if child.info.run_name == "dummy_majority" else {"clf__C": [0.5, 1.0]}
        )
        assert {"confusion_matrix_val.png", "confusion_matrix_val.json"} <= _artifact_names(
            tracking_uri, child.info.run_id
        )


def test_failed_training_is_marked_failed_with_a_clean_reason(
    tracking_uri: str, tmp_path: Path
) -> None:
    tracker = MlflowExperimentTracker(tracking_uri)
    tracker.start(seed=118, dataset_sha256="d" * 64, code_version=CodeVersion("a" * 40, "true"))

    tracker.fail(f"DataLeakageError: fuga en {tmp_path / 'intents.jsonl'}")

    [parent] = _runs(tracking_uri, "training")
    assert parent.info.status == "FAILED"
    assert parent.data.tags["shoplab.failure_reason"] == "DataLeakageError: fuga en intents.jsonl"
    assert "shoplab.registration_complete" not in parent.data.tags
    assert MlflowClient(tracking_uri).search_model_versions() == []


def test_failure_while_recording_leaves_the_run_incomplete(
    tracking_uri: str, make_record, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _broken(self, *args: object, **kwargs: object) -> None:
        raise OSError("sin espacio")

    monkeypatch.setattr(MlflowClient, "log_artifact", _broken)
    record = make_record()

    with pytest.raises(TrackingUnavailableError):
        _track(tracking_uri, record)

    [parent] = _runs(tracking_uri, "training")
    assert parent.info.status == "FAILED"
    assert "shoplab.registration_complete" not in parent.data.tags
    assert all(child.info.status != "RUNNING" for child in _runs(tracking_uri, "variant"))


def test_unreachable_store_raises_tracking_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "0")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    tracker = MlflowExperimentTracker(f"http://127.0.0.1:{port}")

    with pytest.raises(TrackingUnavailableError):
        tracker.start(seed=118, dataset_sha256="d" * 64, code_version=CodeVersion("unknown", "unknown"))


def test_nothing_recorded_contains_local_paths_or_the_system_user(
    tracking_uri: str, make_record, tmp_path: Path
) -> None:
    _track(tracking_uri, make_record())

    forbidden = [str(tmp_path), tmp_path.as_posix(), getpass.getuser()]
    client = MlflowClient(tracking_uri)
    for run in [*_runs(tracking_uri, "training"), *_runs(tracking_uri, "variant")]:
        texts = [*run.data.tags.values(), *run.data.params.values()]
        for item in client.list_artifacts(run.info.run_id):
            if item.is_dir:
                continue
            downloaded = Path(client.download_artifacts(run.info.run_id, item.path, str(tmp_path)))
            texts.append(downloaded.read_bytes().decode("utf-8", errors="ignore"))
        for text in texts:
            assert not [value for value in forbidden if value in text]
