"""Commit and dirty flag of the code used to train (LAB-119)."""

import subprocess
from pathlib import Path

from intent.tracking.port import CodeVersion

UNKNOWN: str = "unknown"
# Training regenerates these tracked reports; on their own they do not make the code dirty.
_IGNORED_FOR_DIRTY: str = ":(exclude)ml/artifacts/intent/*.json"


def _git(repo_root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=repo_root, check=True, capture_output=True, text=True, encoding="utf-8", timeout=30
    ).stdout


def read_code_version(repo_root: Path) -> CodeVersion:
    """Never raises: anything that cannot be read is reported as ``unknown``."""
    try:
        commit = _git(repo_root, "rev-parse", "HEAD").strip()
        status = _git(repo_root, "status", "--porcelain", "--untracked-files=all", "--", ".", _IGNORED_FOR_DIRTY)
    except (OSError, subprocess.SubprocessError):
        return CodeVersion(commit=UNKNOWN, dirty=UNKNOWN)
    return CodeVersion(commit=commit, dirty="true" if status.strip() else "false")
