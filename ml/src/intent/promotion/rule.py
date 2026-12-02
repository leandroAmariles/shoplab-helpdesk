"""The promotion rule (LAB-119): a pure function, with no registry, files or clock of its own."""

import math
from dataclasses import dataclass
from datetime import UTC, datetime

OUTCOME_FIRST: str = "first"
OUTCOME_PROMOTED: str = "promoted"
OUTCOME_NOT_PROMOTED: str = "not_promoted"
OUTCOME_NOT_COMPARABLE: str = "not_comparable"
OUTCOME_REJECTED: str = "rejected"
# Outcomes that move the champion alias.
PROMOTING_OUTCOMES: tuple[str, ...] = (OUTCOME_FIRST, OUTCOME_PROMOTED)

_DECIMALS = 6


@dataclass(frozen=True)
class CandidateEvaluation:
    """Test evaluation of one model version. Missing or invalid values make the rule reject it."""

    version: int
    test_f1_macro: float | None
    test_dataset_sha256: str | None


@dataclass(frozen=True)
class PromotionDecision:
    outcome: str
    reason: str
    candidate_version: int
    candidate_f1: float | None
    champion_version: int | None
    champion_f1: float | None
    decided_at: str


def valid_f1(value: float | None) -> float | None:
    """The value rounded to 6 decimals when it is finite and within [0, 1]; otherwise None."""
    if value is None or not math.isfinite(value) or not 0.0 <= value <= 1.0:
        return None
    return round(value, _DECIMALS)


def decide(
    candidate: CandidateEvaluation,
    champion: CandidateEvaluation | None,
    *,
    has_champion_history: bool,
    bootstrap: bool,
    now: datetime,
) -> PromotionDecision:
    """Apply the decision table of data-model.md: the first matching row wins."""
    candidate_f1 = valid_f1(candidate.test_f1_macro)
    champion_f1 = valid_f1(champion.test_f1_macro) if champion else None

    def _decision(outcome: str, reason: str) -> PromotionDecision:
        return PromotionDecision(
            outcome=outcome,
            reason=reason,
            candidate_version=candidate.version,
            candidate_f1=candidate_f1,
            champion_version=champion.version if champion else None,
            champion_f1=champion_f1,
            decided_at=now.astimezone(UTC).isoformat(timespec="seconds"),
        )

    if candidate_f1 is None or not candidate.test_dataset_sha256:
        return _decision(OUTCOME_REJECTED, "La candidata no tiene un F1 macro en test y un hash de dataset válidos.")
    if champion is None:
        if has_champion_history and not bootstrap:
            return _decision(
                OUTCOME_REJECTED,
                "Hubo un champion y ya no existe. Usa --bootstrap para designar uno nuevo de forma explícita.",
            )
        return _decision(OUTCOME_FIRST, "No hay champion: la candidata pasa a serlo.")
    if champion.version == candidate.version:
        return _decision(OUTCOME_NOT_PROMOTED, "La candidata ya es el champion.")
    if champion_f1 is None or not champion.test_dataset_sha256:
        return _decision(OUTCOME_REJECTED, "El champion no tiene un F1 macro en test y un hash de dataset válidos.")
    if candidate.test_dataset_sha256 != champion.test_dataset_sha256:
        return _decision(
            OUTCOME_NOT_COMPARABLE,
            "El champion se midió con otro dataset. Usa --reevaluate-champion para medirlo con el actual.",
        )
    if candidate_f1 > champion_f1:
        return _decision(OUTCOME_PROMOTED, f"F1 macro en test {candidate_f1:.6f} supera a {champion_f1:.6f}.")
    return _decision(OUTCOME_NOT_PROMOTED, f"F1 macro en test {candidate_f1:.6f} no supera a {champion_f1:.6f}.")
