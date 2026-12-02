"""Promotion service with an in-memory registry and a fake evaluator (LAB-119)."""

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from intent.constants import ALIAS_CHALLENGER, ALIAS_CHAMPION, CANONICAL_LABELS
from intent.data import compute_dataset_sha256
from intent.errors import PromotionError
from intent.promotion.service import promote
from intent.tracking.port import VersionInfo


@dataclass
class FakeRegistry:
    versions: dict[int, dict[str, str]] = field(default_factory=dict)
    aliases: dict[str, int] = field(default_factory=dict)
    champion_history: bool = False
    decisions: list = field(default_factory=list)
    evaluations: list[int] = field(default_factory=list)

    def add(self, version: int, dataset_sha256: str, **tags: str) -> None:
        self.versions[version] = {"shoplab.dataset_sha256": dataset_sha256, **tags}
        self.aliases[ALIAS_CHALLENGER] = version

    def alias_version(self, alias: str) -> int | None:
        return self.aliases.get(alias)

    def version_info(self, version: int) -> VersionInfo:
        if version not in self.versions:
            raise PromotionError(f"No existe la versión {version}.")
        return VersionInfo(version=version, run_id=f"run-{version}", tags=dict(self.versions[version]))

    def download_pipeline(self, version: int, destination: Path) -> Path:
        path = destination / "model.joblib"
        path.write_text(str(version), encoding="utf-8")
        return path

    def record_evaluation(self, version: int, report: dict, plot_paths: list[Path]) -> None:
        assert all(path.exists() for path in plot_paths)
        self.evaluations.append(version)
        self.versions[version]["shoplab.test_f1_macro"] = str(report["test_f1_macro"])
        self.versions[version]["shoplab.test_dataset_sha256"] = report["dataset_sha256"]

    def set_champion(self, version: int) -> None:
        self.aliases[ALIAS_CHAMPION] = version
        self.champion_history = True

    def has_champion_history(self) -> bool:
        return self.champion_history

    def record_decision(self, decision) -> None:
        self.decisions.append(decision)


class FakeEvaluator:
    """F1 by version; remembers what it was asked to evaluate."""

    def __init__(self, scores: dict[int, float]) -> None:
        self.scores = scores
        self.calls: list[int] = []

    def __call__(self, dataset_path: Path, artifact_path: Path) -> dict:
        version = int(artifact_path.read_text(encoding="utf-8"))
        self.calls.append(version)
        return {
            "test_f1_macro": self.scores[version],
            "dataset_sha256": compute_dataset_sha256(dataset_path),
            "confusion_matrix": {"labels": list(CANONICAL_LABELS), "matrix": [[1] * 5 for _ in range(5)]},
        }


@pytest.fixture
def dataset(tmp_path: Path) -> Path:
    path = tmp_path / "intents.jsonl"
    path.write_text('{"id": "I1"}\n', encoding="utf-8")
    return path


@pytest.fixture
def run(tmp_path: Path, dataset: Path):
    def _run(registry: FakeRegistry, evaluator: FakeEvaluator, **options):
        return promote(
            registry, dataset_path=dataset, evaluate=evaluator, lock_path=tmp_path / ".lock", **options
        )

    return _run


@pytest.fixture
def sha(dataset: Path) -> str:
    return compute_dataset_sha256(dataset)


def test_first_and_better_versions_move_the_champion(run, sha: str) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({1: 0.8, 2: 0.9})
    registry.add(1, sha)
    assert run(registry, evaluator).decision.outcome == "first"
    assert registry.aliases[ALIAS_CHAMPION] == 1

    registry.add(2, sha)
    assert run(registry, evaluator).decision.outcome == "promoted"
    assert registry.aliases[ALIAS_CHAMPION] == 2
    assert [d.outcome for d in registry.decisions] == ["first", "promoted"]


def test_a_worse_version_is_annotated_and_leaves_the_champion(run, sha: str) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({1: 0.9, 2: 0.7})
    registry.add(1, sha)
    run(registry, evaluator)
    registry.add(2, sha)

    assert run(registry, evaluator).decision.outcome == "not_promoted"
    assert registry.aliases[ALIAS_CHAMPION] == 1
    assert registry.decisions[-1].candidate_version == 2


def test_a_version_is_evaluated_only_once_per_dataset(run, sha: str) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({1: 0.9, 2: 0.7})
    registry.add(1, sha)
    run(registry, evaluator)
    registry.add(2, sha)
    run(registry, evaluator)
    run(registry, evaluator)

    assert evaluator.calls == [1, 2]
    assert registry.evaluations == [1, 2]
    assert len(registry.decisions) == 3


def test_candidate_trained_on_other_data_is_rejected_without_reading_test(run) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({1: 0.9})
    registry.add(1, "e" * 64)

    decision = run(registry, evaluator).decision

    assert decision.outcome == "rejected"
    assert evaluator.calls == []
    assert ALIAS_CHAMPION not in registry.aliases
    assert registry.decisions == [decision]


def _champion_measured_on_old_data(sha: str) -> FakeRegistry:
    registry = FakeRegistry(champion_history=True)
    old = {"shoplab.test_f1_macro": "0.99", "shoplab.test_dataset_sha256": "e" * 64}
    registry.add(1, "e" * 64, **old)
    registry.aliases[ALIAS_CHAMPION] = 1
    registry.add(2, sha)
    return registry


def test_champion_measured_on_other_data_is_not_comparable(run, sha: str) -> None:
    registry, evaluator = _champion_measured_on_old_data(sha), FakeEvaluator({1: 0.5, 2: 0.9})

    result = run(registry, evaluator)

    assert result.decision.outcome == "not_comparable"
    assert evaluator.calls == [2]
    assert registry.aliases[ALIAS_CHAMPION] == 1


def test_reevaluating_the_champion_warns_about_possible_overlap(run, sha: str) -> None:
    registry, evaluator = _champion_measured_on_old_data(sha), FakeEvaluator({1: 0.5, 2: 0.9})

    result = run(registry, evaluator, reevaluate_champion=True)

    assert result.decision.outcome == "promoted"
    assert sorted(evaluator.calls) == [1, 2]
    assert any("entrenamiento" in warning for warning in result.warnings)
    assert registry.aliases[ALIAS_CHAMPION] == 2


def test_a_lost_champion_needs_bootstrap(run, sha: str) -> None:
    registry, evaluator = FakeRegistry(champion_history=True), FakeEvaluator({3: 0.9})
    registry.add(3, sha)

    assert run(registry, evaluator).decision.outcome == "rejected"
    assert ALIAS_CHAMPION not in registry.aliases
    assert run(registry, evaluator, bootstrap=True).decision.outcome == "first"
    assert registry.aliases[ALIAS_CHAMPION] == 3


def test_an_explicit_version_is_used_instead_of_challenger(run, sha: str) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({1: 0.9, 2: 0.7})
    registry.add(1, sha)
    registry.add(2, sha)

    assert run(registry, evaluator, version=1).decision.candidate_version == 1


def test_without_challenger_or_version_the_error_is_clear(run) -> None:
    with pytest.raises(PromotionError, match="challenger"):
        run(FakeRegistry(), FakeEvaluator({}))


def test_the_lock_is_released_after_an_error(run, sha: str, tmp_path: Path) -> None:
    registry, evaluator = FakeRegistry(), FakeEvaluator({})
    registry.add(1, sha)

    with pytest.raises(PromotionError):
        run(registry, evaluator, version=9)

    assert not (tmp_path / ".lock").exists()
