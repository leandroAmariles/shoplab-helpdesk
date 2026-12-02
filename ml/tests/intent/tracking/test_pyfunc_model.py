"""The registered model: signature, input example, predictions and portability (LAB-119)."""

import getpass
import json
import os
import subprocess
import sys
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
import pytest

from intent.constants import CANONICAL_LABELS, REPO_ROOT
from intent.metrics import align_probabilities
from intent.tracking.mlflow_adapter import MlflowExperimentTracker
from intent.tracking.pyfunc_model import INPUT_EXAMPLE, build_signature

TEXTS = ["¿Dónde está mi pedido [ID]?", "Qual é a política de devolução?"]
PROBABILITY_COLUMNS = [f"proba_{label}" for label in CANONICAL_LABELS]


@pytest.fixture
def registered(tracking_uri: str, make_record):
    record = make_record()
    tracker = MlflowExperimentTracker(tracking_uri)
    tracker.start(seed=record.seed, dataset_sha256=record.dataset_sha256, code_version=record.code_version)
    result = tracker.record(record)
    return record, result


def _load():
    return mlflow.pyfunc.load_model("models:/intent-classifier/1")


def test_signature_declares_text_in_and_intent_with_probabilities_out(registered) -> None:
    signature = _load().metadata.signature

    assert signature == build_signature()
    assert [(c.name, c.type.name, c.required) for c in signature.inputs.inputs] == [("text", "string", True)]
    assert [(c.name, c.type.name) for c in signature.outputs.inputs] == [
        ("intent", "string"),
        *((column, "double") for column in PROBABILITY_COLUMNS),
    ]


def test_input_example_is_stored_with_the_model(registered, tmp_path: Path) -> None:
    local = Path(mlflow.artifacts.download_artifacts("models:/intent-classifier/1", dst_path=str(tmp_path / "dl")))

    stored = json.loads((local / "input_example.json").read_text(encoding="utf-8"))
    assert INPUT_EXAMPLE == {"text": ["donde esta mi pedido [ID]"]}
    assert "donde esta mi pedido [ID]" in json.dumps(stored)


def test_predictions_match_the_local_artifact(registered) -> None:
    record, _ = registered
    pipeline = joblib.load(record.artifact_path)

    output = _load().predict(pd.DataFrame({"text": TEXTS}))

    assert list(output.columns) == ["intent", *PROBABILITY_COLUMNS]
    expected = align_probabilities(pipeline.predict_proba(TEXTS), [str(c) for c in pipeline.classes_])
    np.testing.assert_allclose(output[PROBABILITY_COLUMNS].to_numpy(), expected, atol=1e-9, rtol=0)
    np.testing.assert_allclose(output[PROBABILITY_COLUMNS].sum(axis=1), 1.0, atol=1e-9)
    assert list(output["intent"]) == [str(label) for label in pipeline.predict(TEXTS)]


@pytest.mark.parametrize(
    "frame",
    [
        pd.DataFrame({"text": [""]}),
        pd.DataFrame({"text": ["   "]}),
        pd.DataFrame({"text": ["hola", None]}),
        pd.DataFrame({"text": [3]}),
        pd.DataFrame({"texto": ["hola"]}),
    ],
    ids=["empty", "blank", "null", "number", "wrong-column"],
)
def test_invalid_inputs_are_rejected(registered, frame: pd.DataFrame) -> None:
    model = _load()

    with pytest.raises(Exception, match="text"):
        model.predict(frame)


def test_model_loads_and_predicts_without_the_repository(registered, tmp_path: Path) -> None:
    local = mlflow.artifacts.download_artifacts("models:/intent-classifier/1", dst_path=str(tmp_path / "dl"))
    clean_dir = tmp_path / "elsewhere"
    clean_dir.mkdir()
    script = (
        "import json, sys\n"
        "repo = sys.argv[2].lower()\n"
        # The project is installed in editable mode: drop its sources, keep the virtual environment.
        "sys.path = [p for p in sys.path if '.venv' in p.lower() or not p.lower().startswith(repo)]\n"
        "import mlflow, pandas\n"
        "model = mlflow.pyfunc.load_model(sys.argv[1])\n"
        f"output = model.predict(pandas.DataFrame({{'text': {TEXTS!r}}}))\n"
        "import intent\n"
        "print(json.dumps({'source': intent.__file__, 'intents': list(output['intent'])}))\n"
    )
    environment = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}

    completed = subprocess.run(
        [sys.executable, "-c", script, local, str(REPO_ROOT)],
        cwd=clean_dir,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )

    assert completed.returncode == 0, completed.stderr[-2000:]
    result = json.loads(completed.stdout.strip().splitlines()[-1])
    assert len(result["intents"]) == 2
    assert set(result["intents"]) <= set(CANONICAL_LABELS)
    assert Path(result["source"]).resolve().is_relative_to(tmp_path.resolve())


def test_model_files_do_not_leak_the_user_or_local_paths(registered, tmp_path: Path) -> None:
    local = Path(mlflow.artifacts.download_artifacts("models:/intent-classifier/1", dst_path=str(tmp_path / "dl")))
    forbidden = [getpass.getuser(), str(REPO_ROOT), REPO_ROOT.as_posix(), str(tmp_path), tmp_path.as_posix()]

    # MLmodel records where the store keeps the model. Here that is this test's temporary folder (on the server it is
    # `mlflow-artifacts:/…`), so only that store location is masked before looking for leaks.
    store = f"artifact_path: {(tmp_path / 'artifacts').as_uri()}"
    files = [path for path in local.rglob("*") if path.is_file() and "__pycache__" not in path.parts]
    assert any(path.name == "MLmodel" for path in files)
    for path in files:
        content = path.read_bytes().decode("utf-8", errors="ignore").replace(store, "artifact_path: <store>")
        assert not [value for value in forbidden if value in content], path.relative_to(local)
