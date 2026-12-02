"""Real train -> promote cycle on a temporary MLflow store (LAB-119)."""

import socket
import subprocess
import sys
from pathlib import Path

import mlflow
import pandas as pd
import pytest
from mlflow import MlflowClient

from intent.__main__ import main as intent_main
from intent.constants import ALIAS_CHALLENGER, ALIAS_CHAMPION, CANONICAL_LABELS, ML_ROOT, REGISTERED_MODEL_NAME
from intent.train import main as train_main


@pytest.fixture(autouse=True)
def _lock_outside_the_repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("intent.constants.PROMOTION_LOCK_PATH", tmp_path / ".promotion.lock")


def _train(dataset: Path, tmp_path: Path) -> None:
    arguments = [
        "--dataset",
        str(dataset),
        "--artifact",
        str(tmp_path / "model.joblib"),
        "--metadata-out",
        str(tmp_path / "meta.json"),
        "--embeddings-cache",
        str(tmp_path / "cache.npz"),
        "--cv-folds",
        "2",
        "--variant",
        "tfidf_logreg",
    ]
    assert train_main(arguments) == 0


def _aliases(uri: str) -> dict[str, int]:
    return {k: int(v) for k, v in MlflowClient(uri).get_registered_model(REGISTERED_MODEL_NAME).aliases.items()}


def test_promotion_cycle(
    synthetic_dataset_path: Path, tmp_path: Path, tracking_uri: str, capsys: pytest.CaptureFixture[str]
) -> None:
    client = MlflowClient(tracking_uri)
    promote = ["promote", "--dataset", str(synthetic_dataset_path)]

    _train(synthetic_dataset_path, tmp_path)
    capsys.readouterr()
    assert intent_main(promote) == 0
    assert "first" in capsys.readouterr().out
    assert _aliases(tracking_uri)[ALIAS_CHAMPION] == 1

    version = client.get_model_version(REGISTERED_MODEL_NAME, "1")
    assert version.tags["shoplab.promotion.outcome"] == "first"
    assert 0.0 <= float(version.tags["shoplab.test_f1_macro"]) <= 1.0
    run = client.get_run(version.run_id)
    assert {"test_f1_macro", "test_accuracy"} <= set(run.data.metrics)
    assert {f"test_recall_{label}" for label in CANONICAL_LABELS} <= set(run.data.metrics)
    artifacts = {item.path for item in client.list_artifacts(version.run_id)}
    assert {"eval_report.json", "confusion_matrix_test.png", "promotion_history.json"} <= artifacts
    assert client.get_registered_model(REGISTERED_MODEL_NAME).tags["shoplab.champion_history"] == "true"

    champion = mlflow.pyfunc.load_model(f"models:/{REGISTERED_MODEL_NAME}@{ALIAS_CHAMPION}")
    assert champion.predict(pd.DataFrame({"text": ["hola"]}))["intent"][0] in CANONICAL_LABELS

    # Same data and seed: the same model, which is not strictly better.
    _train(synthetic_dataset_path, tmp_path)
    assert intent_main(promote) == 1
    assert _aliases(tracking_uri) == {ALIAS_CHAMPION: 1, ALIAS_CHALLENGER: 2}
    assert client.get_model_version(REGISTERED_MODEL_NAME, "2").tags["shoplab.promotion.outcome"] == "not_promoted"

    client.delete_model_version(REGISTERED_MODEL_NAME, "1")
    assert intent_main(promote) == 2
    assert ALIAS_CHAMPION not in _aliases(tracking_uri)
    assert intent_main([*promote, "--bootstrap"]) == 0
    assert _aliases(tracking_uri)[ALIAS_CHAMPION] == 2


def test_empty_registry_is_a_configuration_error(
    synthetic_dataset_path: Path, tracking_uri: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert intent_main(["promote", "--dataset", str(synthetic_dataset_path)]) == 2
    assert "challenger" in capsys.readouterr().err


def _closed_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_command_imports_when_run_from_the_ml_folder() -> None:
    """From ml/, `intent` resolves to the wrappers of ml/intent/, unlike in the rest of the tests."""
    completed = subprocess.run(
        [sys.executable, "-m", "intent", "promote", "--tracking-uri", f"http://127.0.0.1:{_closed_port()}"],
        cwd=ML_ROOT,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
        timeout=180,
    )

    assert completed.returncode == 3, completed.stderr[-2000:]


def test_unreachable_server_exits_3(synthetic_dataset_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    port = _closed_port()

    arguments = ["promote", "--dataset", str(synthetic_dataset_path), "--tracking-uri", f"http://127.0.0.1:{port}"]

    assert intent_main(arguments) == 3
    assert "--profile mlops" in capsys.readouterr().err
