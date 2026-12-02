"""MLflow pyfunc wrapper of the intent pipeline (LAB-119): text in, intent and probabilities out.

Only this module and mlflow_adapter import mlflow. The model is self-describing: this file travels with it.
"""

import joblib
import mlflow
import pandas as pd
from mlflow.models import ModelSignature
from mlflow.types import ColSpec, Schema

from intent.constants import CANONICAL_LABELS
from intent.metrics import align_probabilities

INPUT_EXAMPLE: dict[str, list[str]] = {"text": ["donde esta mi pedido [ID]"]}


def build_signature() -> ModelSignature:
    """Input: ``text``. Output: ``intent`` plus one probability per label, in canonical order."""
    return ModelSignature(
        inputs=Schema([ColSpec("string", "text")]),
        outputs=Schema(
            [ColSpec("string", "intent"), *(ColSpec("double", f"proba_{label}") for label in CANONICAL_LABELS)]
        ),
    )


class IntentPyfuncModel(mlflow.pyfunc.PythonModel):
    """Loads the LAB-118 joblib pipeline stored as the ``pipeline`` artifact."""

    def load_context(self, context) -> None:
        self._pipeline = joblib.load(context.artifacts["pipeline"])

    # The DataFrame hint only silences MLflow's advice: inputs are validated by the explicit signature and below.
    def predict(self, context, model_input: pd.DataFrame, params=None) -> pd.DataFrame:
        texts = list(model_input["text"])
        invalid = [row for row, text in enumerate(texts) if not isinstance(text, str) or not text.strip()]
        if invalid:
            raise ValueError(f"La columna 'text' tiene valores vacíos o no textuales en las filas {invalid}.")
        classes = [str(label) for label in self._pipeline.classes_]
        probabilities = align_probabilities(self._pipeline.predict_proba(texts), classes, CANONICAL_LABELS)
        output = pd.DataFrame({"intent": [str(label) for label in self._pipeline.predict(texts)]})
        for column, label in enumerate(CANONICAL_LABELS):
            output[f"proba_{label}"] = probabilities[:, column]
        return output
