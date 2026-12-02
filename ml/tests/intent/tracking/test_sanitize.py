"""Nothing sent to MLflow carries absolute paths or the system user (LAB-119)."""

from pathlib import Path

import pytest

from intent.tracking.sanitize import neutral_tags, sanitize_payload, to_repo_relative

REPO = Path("C:/Users/someone/projects/repo")


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("C:/Users/someone/projects/repo/ml/data/intents.jsonl", "ml/data/intents.jsonl"),
        ("C:\\Users\\someone\\projects\\repo\\ml\\artifacts\\model.joblib", "ml/artifacts/model.joblib"),
        ("C:\\Users\\someone\\AppData\\Temp\\x\\model.joblib", "model.joblib"),
        ("/home/someone/other/data.jsonl", "data.jsonl"),
        ("ml/data/intents.jsonl", "ml/data/intents.jsonl"),
        ("http://localhost:5001/api", "http://localhost:5001/api"),
        ("precisión es/pt", "precisión es/pt"),
    ],
)
def test_to_repo_relative(value: str, expected: str) -> None:
    assert to_repo_relative(value, REPO) == expected


@pytest.mark.parametrize(
    "message",
    [
        "No se encontró el archivo: C:\\Users\\John Doe\\secret dir\\data.jsonl",
        "Copiar C:\\Users\\someone\\a\\one.txt a D:\\Users\\someone\\b\\two.txt",
        "error en '/home/someone/work/file.py' al leer",
        "falta C:/Users/someone/projects/repo/ml/x.npz",
    ],
)
def test_paths_embedded_in_a_message_lose_their_directories(message: str) -> None:
    cleaned = to_repo_relative(message, REPO)

    for leaked in ("someone", "John Doe", "Users", "/home/"):
        assert leaked not in cleaned


def test_sanitize_payload_walks_nested_structures_without_touching_other_types() -> None:
    payload = {"a": {"path": "C:/Users/someone/projects/repo/ml/a.json"}, "b": ["/home/someone/b.txt", 3, None, 0.5]}

    assert sanitize_payload(payload, REPO) == {"a": {"path": "ml/a.json"}, "b": ["b.txt", 3, None, 0.5]}


def test_neutral_tags_replace_user_and_source() -> None:
    assert neutral_tags() == {"mlflow.user": "developer", "mlflow.source.name": "intent.train"}
