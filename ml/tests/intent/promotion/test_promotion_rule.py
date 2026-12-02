"""The promotion rule, one case per row of the decision table (LAB-119)."""

import math
from datetime import UTC, datetime

import pytest

from intent.promotion.rule import CandidateEvaluation, decide

NOW = datetime(2026, 12, 2, 15, 30, tzinfo=UTC)
HASH = "d" * 64
INVALID = [None, math.nan, math.inf, -0.1, 1.1]


def _evaluation(version: int, f1: float | None, sha: str | None = HASH) -> CandidateEvaluation:
    return CandidateEvaluation(version=version, test_f1_macro=f1, test_dataset_sha256=sha)


def _decide(candidate, champion=None, *, has_champion_history=False, bootstrap=False):
    return decide(candidate, champion, has_champion_history=has_champion_history, bootstrap=bootstrap, now=NOW)


@pytest.mark.parametrize("f1", INVALID)
def test_row_1_invalid_candidate_metric_is_rejected(f1: float | None) -> None:
    assert _decide(_evaluation(2, f1), _evaluation(1, 0.5)).outcome == "rejected"


@pytest.mark.parametrize("sha", [None, ""])
def test_row_1_missing_candidate_dataset_hash_is_rejected(sha: str | None) -> None:
    assert _decide(_evaluation(2, 0.9, sha)).outcome == "rejected"


def test_row_2_lost_champion_requires_bootstrap() -> None:
    decision = _decide(_evaluation(2, 0.9), has_champion_history=True)

    assert decision.outcome == "rejected"
    assert "--bootstrap" in decision.reason


def test_row_2_bootstrap_designates_a_new_champion() -> None:
    assert _decide(_evaluation(2, 0.9), has_champion_history=True, bootstrap=True).outcome == "first"


def test_row_3_without_champion_the_candidate_is_the_first() -> None:
    decision = _decide(_evaluation(1, 0.2))

    assert decision.outcome == "first"
    assert (decision.candidate_version, decision.candidate_f1) == (1, 0.2)
    assert (decision.champion_version, decision.champion_f1) == (None, None)
    assert decision.decided_at == "2026-12-02T15:30:00+00:00"


def test_row_4_the_champion_is_not_promoted_over_itself() -> None:
    assert _decide(_evaluation(1, 0.9), _evaluation(1, 0.9)).outcome == "not_promoted"


@pytest.mark.parametrize("champion", [_evaluation(1, None), _evaluation(1, math.nan), _evaluation(1, 0.8, None)])
def test_row_5_champion_without_a_valid_evaluation_is_rejected(champion: CandidateEvaluation) -> None:
    assert _decide(_evaluation(2, 0.9), champion).outcome == "rejected"


def test_row_6_different_test_data_is_not_comparable() -> None:
    assert _decide(_evaluation(2, 0.99), _evaluation(1, 0.1, "e" * 64)).outcome == "not_comparable"


def test_row_7_a_strictly_better_candidate_is_promoted() -> None:
    decision = _decide(_evaluation(2, 0.900001), _evaluation(1, 0.9))

    assert decision.outcome == "promoted"
    assert (decision.champion_version, decision.champion_f1, decision.candidate_f1) == (1, 0.9, 0.900001)


@pytest.mark.parametrize("candidate_f1", [0.9, 0.9000001, 0.8999999, 0.5], ids=["tie", "above", "below", "worse"])
def test_row_8_ties_after_rounding_and_worse_candidates_are_not_promoted(candidate_f1: float) -> None:
    assert _decide(_evaluation(2, candidate_f1), _evaluation(1, 0.9)).outcome == "not_promoted"
