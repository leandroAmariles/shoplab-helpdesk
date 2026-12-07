"""What ml-service (shoplab-ml-service) expects of every registered version.

specs/LAB-120-intent-inference-service/contracts/model-package.md. A failure here means that the change breaks the
inference service.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import mlflow
import pytest

from intent.constants import CANONICAL_LABELS
from intent.tracking.mlflow_adapter import MlflowExperimentTracker

_PROBE = """
import json, sys
import mlflow, pandas as pd

model = mlflow.pyfunc.load_model(sys.argv[1])
from intent_dataset import masking

def project_modules():
    return {name for name in sys.modules if name.split(".")[0] in ("intent", "intent_dataset")}

raw = "escribe a persona@example.com"
before = project_modules()
output = model.predict(pd.DataFrame({"text": [masking.mask_text(raw)]}))
print(json.dumps({
    "masking_file": masking.__file__,
    "masked": masking.mask_text(raw),
    "masked_twice": masking.mask_text(masking.mask_text(raw)),
    "columns": list(output.columns),
    "lazy_imports": sorted(project_modules() - before),
}))
"""


@pytest.fixture
def model_directory(tracking_uri: str, make_record, tmp_path: Path) -> Path:
    record = make_record()
    tracker = MlflowExperimentTracker(tracking_uri)
    tracker.start(seed=record.seed, dataset_sha256=record.dataset_sha256, code_version=record.code_version)
    tracker.record(record)
    return Path(mlflow.artifacts.download_artifacts("models:/intent-classifier/1", dst_path=str(tmp_path / "dl")))


def test_the_version_carries_what_the_inference_service_needs(model_directory: Path, tmp_path: Path) -> None:
    result = subprocess.run(
        [sys.executable, "-c", _PROBE, str(model_directory)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=tmp_path,
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "MLFLOW_DISABLE_AGENT_HINT": "1"},
        check=False,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    probe = json.loads(result.stdout.strip().splitlines()[-1])

    # The masking that runs is the one packaged with this version, not the one of the repository.
    assert Path(probe["masking_file"]).resolve().is_relative_to(model_directory.resolve())
    assert probe["masked"] == probe["masked_twice"] == "escribe a [EMAIL]"
    assert probe["columns"] == ["intent", *(f"proba_{label}" for label in CANONICAL_LABELS)]
    # A reload swaps the packaged modules: predicting must not import any of them on demand.
    assert probe["lazy_imports"] == []


def test_the_version_declares_its_signature_and_an_input_example(model_directory: Path) -> None:
    model = mlflow.pyfunc.load_model(str(model_directory))

    assert [column.name for column in model.metadata.signature.inputs.inputs] == ["text"]
    assert [column.name for column in model.metadata.signature.outputs.inputs] == [
        "intent",
        *(f"proba_{label}" for label in CANONICAL_LABELS),
    ]
    assert (model_directory / "input_example.json").is_file()
    assert (model_directory / "code" / "intent_dataset" / "masking.py").is_file()
