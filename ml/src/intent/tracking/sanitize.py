"""Removes local paths and the system user from what is sent to MLflow (LAB-119)."""

import re
from pathlib import Path
from typing import Any

# A drive path or a POSIX path with at least two segments, up to a quote, a colon, the next drive path or the line end.
# Spaces are allowed because user and folder names may contain them.
_ABSOLUTE_PATH = re.compile(
    r"(?:(?<![A-Za-z])[A-Za-z]:[\\/]|(?<![\w.:/\\-])/(?=[^/\s'\"]+/))"
    r"(?:(?![A-Za-z]:[\\/])[^\n\r'\"<>|*?:])*"
)


def to_repo_relative(value: str, repo_root: Path) -> str:
    """Absolute paths inside the repository become relative; any other absolute path keeps only its file name."""
    root = repo_root.as_posix().rstrip("/") + "/"

    def _shorten(match: re.Match[str]) -> str:
        path = match.group(0).replace("\\", "/")
        if path.lower().startswith(root.lower()):
            return path[len(root) :]
        return path.rstrip("/").rsplit("/", 1)[-1]

    return _ABSOLUTE_PATH.sub(_shorten, value)


def sanitize_payload(payload: Any, repo_root: Path) -> Any:
    """Apply to_repo_relative to every string of a JSON-like structure."""
    if isinstance(payload, str):
        return to_repo_relative(payload, repo_root)
    if isinstance(payload, dict):
        return {key: sanitize_payload(value, repo_root) for key, value in payload.items()}
    if isinstance(payload, list | tuple):
        return [sanitize_payload(value, repo_root) for value in payload]
    return payload


def neutral_tags() -> dict[str, str]:
    """Override the tags MLflow would otherwise fill with the system user and the script path."""
    return {"mlflow.user": "developer", "mlflow.source.name": "intent.train"}
