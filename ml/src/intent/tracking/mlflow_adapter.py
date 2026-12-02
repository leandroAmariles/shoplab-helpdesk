"""MLflow implementation of the tracking ports (LAB-119). Only this module and pyfunc_model import mlflow."""

import http.client
import importlib.metadata
import json
import os
import shutil
import sys
import tempfile
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit, urlunsplit

# Before importing mlflow: no telemetry, no hints, no run URLs (their emoji break a cp1252 console), no GitPython
# warning, and a bounded wait when the server disappears.
os.environ.setdefault("MLFLOW_DISABLE_TELEMETRY", "true")
os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
os.environ.setdefault("MLFLOW_SUPPRESS_PRINTING_URL_TO_STDOUT", "true")
os.environ.setdefault("GIT_PYTHON_REFRESH", "quiet")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_MAX_RETRIES", "2")
os.environ.setdefault("MLFLOW_HTTP_REQUEST_TIMEOUT", "30")

import mlflow
import pandas as pd
from mlflow import MlflowClient
from mlflow.entities import Metric, Param, RunTag

from intent.constants import (
    ALIAS_CHALLENGER,
    ALIAS_CHAMPION,
    CANONICAL_LABELS,
    EXPERIMENT_NAME,
    PREFLIGHT_TIMEOUT_SECONDS,
    REGISTERED_MODEL_NAME,
    REPO_ROOT,
)
from intent.errors import PromotionError, TrackingUnavailableError
from intent.promotion.rule import PromotionDecision
from intent.tracking.plots import write_confusion_matrix
from intent.tracking.port import CodeVersion, RegistrationResult, TrainingRecord, VariantRecord, VersionInfo
from intent.tracking.pyfunc_model import INPUT_EXAMPLE, IntentPyfuncModel, build_signature
from intent.tracking.sanitize import neutral_tags, sanitize_payload, to_repo_relative

_PARENT_RUN_TAG = "mlflow.parentRunId"
_MAX_TAG_LENGTH = 5000
_PIPELINE_FILE = "intent_classifier.joblib"
_CODE_PACKAGES = ("intent", "intent_dataset")
_REQUIREMENTS = ("mlflow", "scikit-learn", "numpy", "pandas", "joblib")
_VARIANT_METRICS = (
    "cv_f1_macro_mean",
    "cv_f1_macro_std",
    "val_f1_macro",
    "val_accuracy",
    "val_brier_score",
    "val_log_loss",
    "val_ece",
    "val_latency_ms_per_msg",
)
_CHAMPION_HISTORY_TAG = "shoplab.champion_history"
_HISTORY_FILE = "promotion_history.json"
_HOW_TO_START = (
    "Levanta el servidor con `docker compose -f infra/docker-compose.yml --profile mlops up -d --wait mlflow` "
    "(o `make mlops`)."
)


def _without_credentials(uri: str) -> str:
    parts = urlsplit(uri)
    return urlunsplit(parts._replace(netloc=parts.netloc.rsplit("@", 1)[-1]))


def preflight(tracking_uri: str) -> None:
    """Fail fast when an HTTP server does not answer, without MLflow's long retries. Other stores are not probed."""
    if urlsplit(tracking_uri).scheme not in ("http", "https"):
        return
    try:
        with urllib.request.urlopen(f"{tracking_uri.rstrip('/')}/health", timeout=PREFLIGHT_TIMEOUT_SECONDS):
            return
    except (OSError, ValueError, http.client.HTTPException) as exc:
        raise TrackingUnavailableError(
            f"No se pudo conectar con MLflow en {_without_credentials(tracking_uri)} ({type(exc).__name__}). "
            f"{_HOW_TO_START}"
        ) from exc


@contextmanager
def _tracking_errors(action: str) -> Iterator[None]:
    """Translate any MLflow, storage or network failure into TrackingUnavailableError."""
    try:
        yield
    except (TrackingUnavailableError, PromotionError):
        raise
    except Exception as exc:
        raise TrackingUnavailableError(f"No se pudo {action} en MLflow: {type(exc).__name__}: {exc}") from exc


@contextmanager
def _using_tracking_uri(tracking_uri: str) -> Iterator[None]:
    """Point MLflow's global API (needed to log and download models) at one server, then restore it."""
    previous = mlflow.get_tracking_uri()
    mlflow.set_tracking_uri(tracking_uri)
    try:
        yield
    finally:
        mlflow.set_tracking_uri(previous)


def _metrics_of(variant: VariantRecord) -> dict[str, float]:
    metrics = {name: float(getattr(variant, name)) for name in _VARIANT_METRICS}
    for label in CANONICAL_LABELS:
        metrics[f"val_precision_{label}"] = float(variant.per_class_val[label]["precision"])
        metrics[f"val_recall_{label}"] = float(variant.per_class_val[label]["recall"])
    return metrics


class MlflowExperimentTracker:
    """One parent run per training plus one child run per compared variant."""

    def __init__(self, tracking_uri: str) -> None:
        self._tracking_uri = tracking_uri
        self._client: MlflowClient | None = None
        self._experiment_id = ""
        self._run_id: str | None = None

    @property
    def client(self) -> MlflowClient:
        if self._client is None:
            self._client = MlflowClient(self._tracking_uri)
        return self._client

    def start(self, *, seed: int, dataset_sha256: str, code_version: CodeVersion) -> None:
        with _tracking_errors("abrir la ejecución"):
            experiment = self.client.get_experiment_by_name(EXPERIMENT_NAME)
            self._experiment_id = (
                experiment.experiment_id if experiment else self.client.create_experiment(EXPERIMENT_NAME)
            )
            run = self.client.create_run(
                self._experiment_id,
                run_name=f"train-seed{seed}",
                tags=self._common_tags(dataset_sha256, code_version, "training"),
            )
            self._run_id = run.info.run_id

    def record(self, record: TrainingRecord) -> RegistrationResult:
        if self._run_id is None:
            raise TrackingUnavailableError("No hay una ejecución abierta: llama a start antes de record.")
        try:
            with _tracking_errors("registrar el entrenamiento"):
                return self._record(self._run_id, record)
        except TrackingUnavailableError:
            self._terminate_quietly(self._run_id, "FAILED")
            raise

    def fail(self, reason: str) -> None:
        """Mark the open run as failed. Never raises: the original error must reach the caller."""
        if self._run_id is None:
            return
        try:
            clean = to_repo_relative(reason, REPO_ROOT)[:_MAX_TAG_LENGTH]
            self.client.set_tag(self._run_id, "shoplab.failure_reason", clean)
            self.client.set_terminated(self._run_id, "FAILED")
        except Exception as exc:
            print(f"Aviso: no se pudo marcar la ejecución como fallida ({type(exc).__name__}).", file=sys.stderr)

    def _record(self, run_id: str, record: TrainingRecord) -> RegistrationResult:
        winner = next(v for v in record.variants if v.variant == record.selected_variant)
        params: dict[str, Any] = {
            "seed": record.seed,
            "cv_folds": record.cv_folds,
            "selected_variant": record.selected_variant,
            "train_count": record.split_counts["train"],
            "val_count": record.split_counts["val"],
            "test_count": record.split_counts["test"],
            **{f"selected.{name}": value for name, value in winner.best_params.items()},
        }
        self._log(
            run_id,
            params=params,
            metrics=_metrics_of(winner),
            tags={
                "mlflow.runName": f"train-{record.selected_variant}-seed{record.seed}",
                "shoplab.selection_reason": to_repo_relative(record.selection_reason, REPO_ROOT)[:_MAX_TAG_LENGTH],
            },
        )
        for variant in record.variants:
            self._record_variant(run_id, record, variant)

        with tempfile.TemporaryDirectory() as staging:
            metadata_path = Path(staging) / "train_metadata.json"
            clean = sanitize_payload(record.metadata, REPO_ROOT)
            metadata_path.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            plots = write_confusion_matrix(winner.confusion_matrix_val, CANONICAL_LABELS, Path(staging), "val")
            for path in [metadata_path, *plots]:
                self.client.log_artifact(run_id, str(path))

        version, note = self._register_model(run_id, record, winner)

        self.client.set_tag(run_id, "shoplab.registration_complete", "true")
        self.client.set_terminated(run_id, "FINISHED")
        return RegistrationResult(run_id=run_id, version=version, note=note)

    def _register_model(self, run_id: str, record: TrainingRecord, winner: VariantRecord) -> tuple[int | None, str]:
        if winner.requires_external_service:
            return None, (
                f"No se registró una versión del modelo: la variante ganadora ({winner.variant}) no es "
                "autocontenida (depende de un servicio de embeddings)."
            )
        version = self._log_pyfunc(run_id, record.artifact_path)
        tags = {
            "shoplab.dataset_sha256": record.dataset_sha256,
            "shoplab.git_commit": record.code_version.commit,
            "shoplab.git_dirty": record.code_version.dirty,
            "shoplab.artifact_sha256": record.artifact_sha256,
        }
        for name, value in tags.items():
            self.client.set_model_version_tag(REGISTERED_MODEL_NAME, str(version), name, value)
        self.client.set_registered_model_alias(REGISTERED_MODEL_NAME, ALIAS_CHALLENGER, str(version))
        return version, ""

    def _log_pyfunc(self, run_id: str, artifact_path: Path) -> int:
        """Log and register the pipeline from a staging directory, so that MLmodel only holds relative paths."""
        # Located from this file: ml/intent/ only holds wrappers, so intent.__file__ is not the source tree.
        sources = Path(__file__).resolve().parents[2]
        with tempfile.TemporaryDirectory() as staging:
            shutil.copy(artifact_path, Path(staging) / _PIPELINE_FILE)
            for package in _CODE_PACKAGES:
                shutil.copytree(sources / package, Path(staging) / package, ignore=shutil.ignore_patterns("__pycache__"))

            previous_directory = os.getcwd()
            try:
                os.chdir(staging)
                with _using_tracking_uri(self._tracking_uri), mlflow.start_run(run_id=run_id):
                    info = mlflow.pyfunc.log_model(
                        name="model",
                        python_model=IntentPyfuncModel(),
                        artifacts={"pipeline": _PIPELINE_FILE},
                        code_paths=list(_CODE_PACKAGES),
                        signature=build_signature(),
                        input_example=pd.DataFrame(INPUT_EXAMPLE),
                        registered_model_name=REGISTERED_MODEL_NAME,
                        pip_requirements=[f"{name}=={importlib.metadata.version(name)}" for name in _REQUIREMENTS],
                        tags=neutral_tags(),
                    )
            finally:
                os.chdir(previous_directory)
        self._drop_git_tags(info.model_id)
        return int(info.registered_model_version)

    def _drop_git_tags(self, model_id: str) -> None:
        """MLflow tags the logged model with the git remote URL, which names the account. The commit stays in ours."""
        for key in self.client.get_logged_model(model_id).tags:
            if key.startswith("mlflow.source.git."):
                self.client.delete_logged_model_tag(model_id, key)

    def _record_variant(self, parent_id: str, record: TrainingRecord, variant: VariantRecord) -> None:
        tags = self._common_tags(record.dataset_sha256, record.code_version, "variant")
        tags[_PARENT_RUN_TAG] = parent_id
        tags["shoplab.requires_external_service"] = str(variant.requires_external_service).lower()
        if variant.embedding_model_name:
            tags["shoplab.embedding_model_name"] = variant.embedding_model_name
        child = self.client.create_run(self._experiment_id, run_name=variant.variant, tags=tags)
        child_id = child.info.run_id
        try:
            params: dict[str, Any] = {
                "variant": variant.variant,
                "grid": json.dumps(variant.param_grid),
                **{f"best.{name}": value for name, value in variant.best_params.items()},
            }
            self._log(child_id, params=params, metrics=_metrics_of(variant), tags={})
            with tempfile.TemporaryDirectory() as staging:
                matrix = variant.confusion_matrix_val
                for path in write_confusion_matrix(matrix, CANONICAL_LABELS, Path(staging), "val"):
                    self.client.log_artifact(child_id, str(path))
        except Exception:
            self._terminate_quietly(child_id, "FAILED")
            raise
        self.client.set_terminated(child_id, "FINISHED")

    def _log(self, run_id: str, *, params: dict[str, Any], metrics: dict[str, float], tags: dict[str, str]) -> None:
        now = int(time.time() * 1000)
        self.client.log_batch(
            run_id,
            params=[Param(name, str(value)) for name, value in params.items()],
            metrics=[Metric(name, value, now, 0) for name, value in metrics.items()],
            tags=[RunTag(name, value) for name, value in tags.items()],
        )

    def _terminate_quietly(self, run_id: str, status: str) -> None:
        try:
            self.client.set_terminated(run_id, status)
        except Exception as exc:
            print(f"Aviso: no se pudo cerrar la ejecución ({type(exc).__name__}).", file=sys.stderr)

    @staticmethod
    def _common_tags(dataset_sha256: str, code_version: CodeVersion, kind: str) -> dict[str, str]:
        return {
            **neutral_tags(),
            "shoplab.git_commit": code_version.commit,
            "shoplab.git_dirty": code_version.dirty,
            "shoplab.dataset_sha256": dataset_sha256,
            "shoplab.run_kind": kind,
        }


class MlflowModelRegistry:
    """The registry operations promotion needs, on the `intent-classifier` registered model."""

    def __init__(self, tracking_uri: str) -> None:
        self._tracking_uri = tracking_uri
        self._client: MlflowClient | None = None

    @property
    def client(self) -> MlflowClient:
        if self._client is None:
            self._client = MlflowClient(self._tracking_uri)
        return self._client

    def alias_version(self, alias: str) -> int | None:
        with _tracking_errors("leer los alias"):
            model = self._registered_model()
            version = model.aliases.get(alias) if model else None
        return int(version) if version is not None else None

    def version_info(self, version: int) -> VersionInfo:
        with _tracking_errors("leer la versión del modelo"):
            # Searched first, so that a missing version is not told apart by the text of an MLflow exception.
            existing = self.client.search_model_versions(f"name='{REGISTERED_MODEL_NAME}'")
            if str(version) not in {str(found.version) for found in existing}:
                raise PromotionError(f"No existe la versión {version} del modelo {REGISTERED_MODEL_NAME}.")
            found = self.client.get_model_version(REGISTERED_MODEL_NAME, str(version))
        return VersionInfo(version=version, run_id=found.run_id, tags=dict(found.tags))

    def download_pipeline(self, version: int, destination: Path) -> Path:
        with _tracking_errors("descargar el modelo"), _using_tracking_uri(self._tracking_uri):
            local = mlflow.artifacts.download_artifacts(
                artifact_uri=f"models:/{REGISTERED_MODEL_NAME}/{version}", dst_path=str(destination)
            )
            return Path(local) / "artifacts" / _PIPELINE_FILE

    def record_evaluation(self, version: int, report: dict[str, Any], plot_paths: list[Path]) -> None:
        run_id = self.version_info(version).run_id
        metrics = {name: float(report[name]) for name in ("test_f1_macro", "test_accuracy")}
        for label, values in report["per_class"].items():
            metrics[f"test_precision_{label}"] = float(values["precision"])
            metrics[f"test_recall_{label}"] = float(values["recall"])
        with _tracking_errors("registrar la evaluación"):
            now = int(time.time() * 1000)
            self.client.log_batch(run_id, metrics=[Metric(name, value, now, 0) for name, value in metrics.items()])
            with tempfile.TemporaryDirectory() as staging:
                report_path = Path(staging) / "eval_report.json"
                clean = sanitize_payload(report, REPO_ROOT)
                # The artifact was evaluated from a temporary download: only its name means something.
                clean["artifact_path"] = _PIPELINE_FILE
                report_path.write_text(json.dumps(clean, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
                for path in [report_path, *plot_paths]:
                    self.client.log_artifact(run_id, str(path))
            self._tag_version(
                version,
                {
                    "shoplab.test_f1_macro": f"{report['test_f1_macro']:.6f}",
                    "shoplab.test_dataset_sha256": report["dataset_sha256"],
                },
            )

    def set_champion(self, version: int) -> None:
        with _tracking_errors("asignar el alias champion"):
            self.client.set_registered_model_alias(REGISTERED_MODEL_NAME, ALIAS_CHAMPION, str(version))
            # On the model and not on the version: version tags disappear when the version is deleted.
            self.client.set_registered_model_tag(REGISTERED_MODEL_NAME, _CHAMPION_HISTORY_TAG, "true")

    def has_champion_history(self) -> bool:
        with _tracking_errors("leer el modelo registrado"):
            model = self._registered_model()
        return bool(model) and model.tags.get(_CHAMPION_HISTORY_TAG) == "true"

    def record_decision(self, decision: PromotionDecision) -> None:
        run_id = self.version_info(decision.candidate_version).run_id
        values = asdict(decision)
        with _tracking_errors("anotar la decisión"):
            self._tag_version(
                decision.candidate_version,
                {
                    f"shoplab.promotion.{name}": "" if values[name] is None else str(values[name])[:_MAX_TAG_LENGTH]
                    for name in ("outcome", "reason", "champion_version", "champion_f1", "candidate_f1", "decided_at")
                },
            )
            with tempfile.TemporaryDirectory() as staging:
                history: list[dict[str, Any]] = []
                if any(item.path == _HISTORY_FILE for item in self.client.list_artifacts(run_id)):
                    previous = self.client.download_artifacts(run_id, _HISTORY_FILE, staging)
                    history = json.loads(Path(previous).read_text(encoding="utf-8"))
                history_path = Path(staging) / _HISTORY_FILE
                history_path.write_text(
                    json.dumps([*history, values], indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
                )
                self.client.log_artifact(run_id, str(history_path))

    def _registered_model(self):
        found = self.client.search_registered_models(f"name='{REGISTERED_MODEL_NAME}'")
        return self.client.get_registered_model(REGISTERED_MODEL_NAME) if found else None

    def _tag_version(self, version: int, tags: dict[str, str]) -> None:
        for name, value in tags.items():
            self.client.set_model_version_tag(REGISTERED_MODEL_NAME, str(version), name, value)
