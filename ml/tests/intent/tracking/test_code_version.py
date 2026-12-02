"""Code version of a training: commit and dirty flag (LAB-119)."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from intent.tracking.code_version import read_code_version
from intent.tracking.port import CodeVersion

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def _git(repo: Path, *args: str) -> None:
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    subprocess.run(["git", *identity, *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    (root / "ml" / "artifacts" / "intent").mkdir(parents=True)
    (root / "code.py").write_text("x = 1\n", encoding="utf-8")
    (root / "ml" / "artifacts" / "intent" / "train_metadata.json").write_text("{}\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "initial")
    return root


def test_clean_repository_reports_the_commit(repo: Path) -> None:
    version = read_code_version(repo)

    assert re.fullmatch(r"[0-9a-f]{40}", version.commit)
    assert version.dirty == "false"


def test_modified_code_is_reported_as_dirty(repo: Path) -> None:
    (repo / "code.py").write_text("x = 2\n", encoding="utf-8")
    assert read_code_version(repo).dirty == "true"


def test_untracked_code_is_reported_as_dirty(repo: Path) -> None:
    (repo / "new.py").write_text("y = 1\n", encoding="utf-8")
    assert read_code_version(repo).dirty == "true"


def test_regenerated_intent_artifacts_do_not_count_as_dirty(repo: Path) -> None:
    (repo / "ml" / "artifacts" / "intent" / "train_metadata.json").write_text('{"a": 1}\n', encoding="utf-8")
    (repo / "ml" / "artifacts" / "intent" / "eval_report.json").write_text("{}\n", encoding="utf-8")
    assert read_code_version(repo).dirty == "false"


def test_outside_a_repository_both_are_unknown(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path))
    outside = tmp_path / "outside"
    outside.mkdir()
    assert read_code_version(outside) == CodeVersion(commit="unknown", dirty="unknown")


def test_without_git_both_are_unknown(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def _missing(*args: object, **kwargs: object) -> None:
        raise FileNotFoundError("git")

    monkeypatch.setattr(subprocess, "run", _missing)
    assert read_code_version(repo) == CodeVersion(commit="unknown", dirty="unknown")
