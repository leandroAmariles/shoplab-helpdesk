"""Tracking behaviour of `train`: preflight, opt-out, failures and unchanged training (LAB-119)."""

import socket
from dataclasses import replace
from pathlib import Path

import joblib
import numpy as np
import pytest
from mlflow import MlflowClient

from intent.constants import EXPERIMENT_NAME
from intent.errors import TrackingUnavailableError
from intent.tracking.mlflow_adapter import MlflowExperimentTracker
from intent.tracking.port import NullTracker
from intent.train import main as train_main
from intent.train import run_training
from intent_dataset.dataset import Example, dump_examples


def _paths(tmp_path: Path, suffix: str = "") -> dict[str, Path]:
    return {
        "artifact": tmp_path / f"model{suffix}.joblib",
        "metadata": tmp_path / f"meta{suffix}.json",
        "cache": tmp_path / f"cache{suffix}.npz",
    }


def _args(dataset: Path, paths: dict[str, Path], *extra: str) -> list[str]:
    return [
        "--dataset",
        str(dataset),
        "--artifact",
        str(paths["artifact"]),
        "--metadata-out",
        str(paths["metadata"]),
        "--embeddings-cache",
        str(paths["cache"]),
        "--cv-folds",
        "2",
        "--variant",
        "tfidf_logreg",
        *extra,
    ]


def _parent_runs(uri: str):
    client = MlflowClient(uri)
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    return client.search_runs([experiment.experiment_id], "tags.`shoplab.run_kind` = 'training'")


def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_unreachable_server_fails_before_writing_anything(
    synthetic_dataset_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _paths(tmp_path)
    uri = f"http://127.0.0.1:{_closed_port()}"

    assert train_main(_args(synthetic_dataset_path, paths, "--tracking-uri", uri)) == 3

    assert not any(path.exists() for path in paths.values())
    error = capsys.readouterr().err
    assert "--profile mlops" in error
    assert "--no-tracking" in error


def test_no_tracking_trains_and_warns(
    synthetic_dataset_path: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    paths = _paths(tmp_path)

    assert train_main(_args(synthetic_dataset_path, paths, "--no-tracking")) == 0

    assert paths["artifact"].exists()
    assert "sin registrar" in capsys.readouterr().err


def test_tracked_training_leaves_a_finished_run(
    synthetic_dataset_path: Path, tmp_path: Path, tracking_uri: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert train_main(_args(synthetic_dataset_path, _paths(tmp_path))) == 0

    output = capsys.readouterr().out
    assert "versión 1" in output
    assert "python -m intent promote" in output
    [parent] = _parent_runs(tracking_uri)
    assert parent.info.status == "FINISHED"
    assert parent.data.tags["shoplab.registration_complete"] == "true"


def test_leakage_marks_the_run_failed_and_keeps_exit_code_1(
    synthetic_examples: list[Example], tmp_path: Path, tracking_uri: str
) -> None:
    leaked = list(synthetic_examples)
    train_group = next(ex.group_id for ex in leaked if ex.split == "train")
    test_index = next(i for i, ex in enumerate(leaked) if ex.split == "test")
    leaked[test_index] = replace(leaked[test_index], group_id=train_group, parent_id=None)
    dataset = tmp_path / "leaked.jsonl"
    dump_examples(leaked, dataset)

    assert train_main(_args(dataset, _paths(tmp_path))) == 1

    [parent] = _parent_runs(tracking_uri)
    assert parent.info.status == "FAILED"
    assert parent.data.tags["shoplab.failure_reason"].startswith("DataLeakageError")


def test_server_lost_after_training_keeps_the_local_artifact_and_exits_3(
    synthetic_dataset_path: Path, tmp_path: Path, tracking_uri: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _lost(self, record: object) -> None:
        raise TrackingUnavailableError("conexión perdida")

    monkeypatch.setattr(MlflowExperimentTracker, "record", _lost)
    paths = _paths(tmp_path)

    assert train_main(_args(synthetic_dataset_path, paths)) == 3

    assert paths["artifact"].exists()
    assert MlflowClient(tracking_uri).search_model_versions() == []


class _FailingTracker(NullTracker):
    def record(self, record: object) -> None:
        raise TrackingUnavailableError("conexión perdida")


def test_tracking_does_not_change_the_trained_model(
    synthetic_dataset_path: Path, tmp_path: Path, tracking_uri: str, synthetic_examples: list[Example]
) -> None:
    trackers = {"null": NullTracker(), "mlflow": MlflowExperimentTracker(tracking_uri), "broken": _FailingTracker()}
    texts = [ex.text for ex in synthetic_examples]
    probabilities = {}

    for name, tracker in trackers.items():
        paths = _paths(tmp_path, name)
        try:
            run_training(
                dataset_path=synthetic_dataset_path,
                embeddings_cache_path=paths["cache"],
                artifact_path=paths["artifact"],
                metadata_out_path=paths["metadata"],
                cv_folds=2,
                variant="tfidf_logreg",
                tracker=tracker,
            )
        except TrackingUnavailableError:
            assert name == "broken"
        probabilities[name] = joblib.load(paths["artifact"]).predict_proba(texts)

    np.testing.assert_allclose(probabilities["mlflow"], probabilities["null"], atol=1e-9, rtol=0)
    np.testing.assert_allclose(probabilities["broken"], probabilities["null"], atol=1e-9, rtol=0)
