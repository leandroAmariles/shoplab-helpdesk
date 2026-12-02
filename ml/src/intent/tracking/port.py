"""Ports and records for experiment tracking (LAB-119). This module never imports MLflow."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

if TYPE_CHECKING:
    from intent.promotion.rule import PromotionDecision


@dataclass(frozen=True)
class CodeVersion:
    """Version of the code used to train: 40 hex characters or ``unknown``; dirty is ``true``/``false``/``unknown``."""

    commit: str
    dirty: str


@dataclass(frozen=True)
class VariantRecord:
    """Everything recorded for one compared variant. Confusion matrix rows are real labels, canonical order."""

    variant: str
    best_params: dict[str, Any]
    cv_f1_macro_mean: float
    cv_f1_macro_std: float
    val_f1_macro: float
    val_accuracy: float
    val_brier_score: float
    val_log_loss: float
    val_ece: float
    val_latency_ms_per_msg: float
    requires_external_service: bool
    per_class_val: dict[str, dict[str, float]]
    confusion_matrix_val: list[list[int]]
    param_grid: dict[str, list[Any]]
    embedding_model_name: str | None = None


@dataclass(frozen=True)
class TrainingRecord:
    """Outcome of a successful training, handed to the tracker."""

    seed: int
    cv_folds: int
    dataset_sha256: str
    code_version: CodeVersion
    split_counts: dict[str, int]
    selected_variant: str
    selection_reason: str
    variants: tuple[VariantRecord, ...]
    artifact_path: Path
    artifact_sha256: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class RegistrationResult:
    """What the tracker created. ``version`` is None when no model version was registered; ``note`` says why."""

    run_id: str
    version: int | None
    note: str


@dataclass(frozen=True)
class VersionInfo:
    """A registered model version: its training run and its tags."""

    version: int
    run_id: str
    tags: dict[str, str]


class ModelRegistry(Protocol):
    """What promotion needs from the registry. Failures raise TrackingUnavailableError."""

    def alias_version(self, alias: str) -> int | None: ...

    def version_info(self, version: int) -> VersionInfo:
        """Raise PromotionError when the version does not exist."""
        ...

    def download_pipeline(self, version: int, destination: Path) -> Path: ...

    def record_evaluation(self, version: int, report: dict[str, Any], plot_paths: list[Path]) -> None: ...

    def set_champion(self, version: int) -> None: ...

    def has_champion_history(self) -> bool: ...

    def record_decision(self, decision: "PromotionDecision") -> None: ...


class ExperimentTracker(Protocol):
    """Records one training. Failures raise TrackingUnavailableError."""

    def start(self, *, seed: int, dataset_sha256: str, code_version: CodeVersion) -> None: ...

    def record(self, record: TrainingRecord) -> RegistrationResult: ...

    def fail(self, reason: str) -> None: ...


class NullTracker:
    """Tracker used when tracking is disabled."""

    def start(self, *, seed: int, dataset_sha256: str, code_version: CodeVersion) -> None:
        return None

    def record(self, record: TrainingRecord) -> RegistrationResult:
        return RegistrationResult(run_id="", version=None, note="sin registro")

    def fail(self, reason: str) -> None:
        return None
