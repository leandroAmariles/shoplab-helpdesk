"""Evaluates a candidate version on test and applies the promotion rule (LAB-119). Does not import mlflow."""

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from intent import constants
from intent.constants import ALIAS_CHALLENGER, ALIAS_CHAMPION, CANONICAL_LABELS
from intent.data import compute_dataset_sha256
from intent.errors import PromotionError
from intent.evaluate import run_evaluation
from intent.promotion.lock import promotion_lock
from intent.promotion.rule import (
    OUTCOME_REJECTED,
    PROMOTING_OUTCOMES,
    CandidateEvaluation,
    PromotionDecision,
    decide,
)
from intent.tracking.plots import write_confusion_matrix
from intent.tracking.port import ModelRegistry, VersionInfo

# (dataset_path, artifact_path) -> evaluation report of LAB-118
Evaluator = Callable[[Path, Path], dict]

_OVERLAP_WARNING = (
    "El champion (versión {version}) se reevaluó con un dataset distinto del de su entrenamiento: parte del test "
    "actual pudo estar en su entrenamiento y su F1 puede salir inflado."
)


@dataclass(frozen=True)
class PromotionResult:
    decision: PromotionDecision
    warnings: tuple[str, ...] = ()


def evaluate_artifact(dataset_path: Path, artifact_path: Path) -> dict:
    """Evaluate with the unchanged LAB-118 evaluation, without touching the versioned report."""
    with tempfile.TemporaryDirectory() as staging:
        report_path = Path(staging) / "eval_report.json"
        return run_evaluation(dataset_path=dataset_path, artifact_path=artifact_path, report_out_path=report_path)


def promote(
    registry: ModelRegistry,
    *,
    dataset_path: Path,
    version: int | None = None,
    reevaluate_champion: bool = False,
    bootstrap: bool = False,
    evaluate: Evaluator = evaluate_artifact,
    lock_path: Path | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> PromotionResult:
    """Decide whether a version becomes champion. Every decision is recorded; only first/promoted move the alias."""
    with promotion_lock(lock_path or constants.PROMOTION_LOCK_PATH):
        candidate_version = version if version is not None else registry.alias_version(ALIAS_CHALLENGER)
        if candidate_version is None:
            raise PromotionError(
                f"No hay ninguna versión con el alias {ALIAS_CHALLENGER}. Entrena primero o indica --version."
            )
        info = registry.version_info(candidate_version)
        dataset_sha256 = compute_dataset_sha256(dataset_path)
        champion_version = registry.alias_version(ALIAS_CHAMPION)

        if info.tags.get("shoplab.dataset_sha256") != dataset_sha256:
            decision = PromotionDecision(
                outcome=OUTCOME_REJECTED,
                reason=(
                    "La candidata se entrenó con otro dataset: evaluarla en este test no es válido. "
                    "Vuelve a entrenar con el dataset actual."
                ),
                candidate_version=candidate_version,
                candidate_f1=None,
                champion_version=champion_version,
                champion_f1=None,
                decided_at=now().astimezone(UTC).isoformat(timespec="seconds"),
            )
            registry.record_decision(decision)
            return PromotionResult(decision)

        def _measure(measured: VersionInfo) -> CandidateEvaluation:
            return _evaluate_version(registry, measured, dataset_path, evaluate)

        candidate = _stored_evaluation(info)
        if candidate.test_f1_macro is None or candidate.test_dataset_sha256 != dataset_sha256:
            candidate = _measure(info)

        warnings: list[str] = []
        champion = None
        if champion_version == candidate_version:
            champion = candidate
        elif champion_version is not None:
            champion_info = registry.version_info(champion_version)
            champion = _stored_evaluation(champion_info)
            if reevaluate_champion and champion.test_dataset_sha256 != dataset_sha256:
                champion = _measure(champion_info)
                warnings.append(_OVERLAP_WARNING.format(version=champion_version))

        decision = decide(
            candidate,
            champion,
            has_champion_history=registry.has_champion_history(),
            bootstrap=bootstrap,
            now=now(),
        )
        if decision.outcome in PROMOTING_OUTCOMES:
            registry.set_champion(candidate_version)
        registry.record_decision(decision)
        return PromotionResult(decision, tuple(warnings))


def _stored_evaluation(info: VersionInfo) -> CandidateEvaluation:
    try:
        f1 = float(info.tags["shoplab.test_f1_macro"])
    except (KeyError, ValueError):
        f1 = None
    return CandidateEvaluation(info.version, f1, info.tags.get("shoplab.test_dataset_sha256"))


def _evaluate_version(
    registry: ModelRegistry, info: VersionInfo, dataset_path: Path, evaluate: Evaluator
) -> CandidateEvaluation:
    with tempfile.TemporaryDirectory() as staging:
        artifact_path = registry.download_pipeline(info.version, Path(staging))
        report = evaluate(dataset_path, artifact_path)
        matrix = report["confusion_matrix"]["matrix"]
        plots = write_confusion_matrix(matrix, CANONICAL_LABELS, Path(staging), "test")
        registry.record_evaluation(info.version, report, plots)
    return CandidateEvaluation(info.version, report["test_f1_macro"], report["dataset_sha256"])
