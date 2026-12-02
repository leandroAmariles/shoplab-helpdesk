"""Model versions created by a training (LAB-119)."""

import getpass

import pytest
from mlflow import MlflowClient
from mlflow.tracking.context.git_context import GitRunContext

from intent.constants import ALIAS_CHALLENGER, REGISTERED_MODEL_NAME, REPO_ROOT
from intent.tracking.mlflow_adapter import MlflowExperimentTracker
from intent.tracking.sanitize import neutral_tags


def _track(uri: str, record):
    tracker = MlflowExperimentTracker(uri)
    tracker.start(seed=record.seed, dataset_sha256=record.dataset_sha256, code_version=record.code_version)
    return tracker.record(record)


def _versions(uri: str):
    return sorted(MlflowClient(uri).search_model_versions(), key=lambda v: int(v.version))


def _alias(uri: str, alias: str) -> int:
    return int(MlflowClient(uri).get_registered_model(REGISTERED_MODEL_NAME).aliases[alias])


def test_the_winner_becomes_a_version_linked_to_the_training_run(tracking_uri: str, make_record) -> None:
    record = make_record()

    result = _track(tracking_uri, record)

    [version] = _versions(tracking_uri)
    assert result.version == int(version.version) == 1
    assert result.note == ""
    assert version.name == REGISTERED_MODEL_NAME
    assert version.run_id == result.run_id
    tags = MlflowClient(tracking_uri).get_model_version(REGISTERED_MODEL_NAME, "1").tags
    # MLflow also copies the neutral tags of the logged model.
    assert {key: value for key, value in tags.items() if key.startswith("mlflow.")} == neutral_tags()
    assert {key: value for key, value in tags.items() if not key.startswith("mlflow.")} == {
        "shoplab.dataset_sha256": "d" * 64,
        "shoplab.git_commit": "a" * 40,
        "shoplab.git_dirty": "false",
        "shoplab.artifact_sha256": record.artifact_sha256,
    }
    assert _alias(tracking_uri, ALIAS_CHALLENGER) == 1
    assert MlflowClient(tracking_uri).get_run(result.run_id).info.status == "FINISHED"


def test_a_second_training_creates_version_2_and_moves_challenger(tracking_uri: str, make_record) -> None:
    _track(tracking_uri, make_record())

    result = _track(tracking_uri, make_record(seed=7))

    assert result.version == 2
    assert [int(v.version) for v in _versions(tracking_uri)] == [1, 2]
    assert _alias(tracking_uri, ALIAS_CHALLENGER) == 2


def test_a_winner_needing_an_external_service_is_not_registered(tracking_uri: str, make_record) -> None:
    result = _track(tracking_uri, make_record(selected_variant="embedding_logreg"))

    assert result.version is None
    assert "embedding_logreg" in result.note
    assert "autocontenida" in result.note
    assert _versions(tracking_uri) == []
    run = MlflowClient(tracking_uri).get_run(result.run_id)
    assert run.info.status == "FINISHED"
    assert run.data.tags["shoplab.registration_complete"] == "true"


def test_a_failed_registration_leaves_the_run_incomplete(
    tracking_uri: str, make_record, monkeypatch: pytest.MonkeyPatch
) -> None:
    def _broken(**kwargs: object) -> None:
        raise OSError("almacén de objetos caído")

    monkeypatch.setattr("mlflow.pyfunc.log_model", _broken)

    with pytest.raises(Exception, match="almacén de objetos caído"):
        _track(tracking_uri, make_record())

    assert _versions(tracking_uri) == []
    client = MlflowClient(tracking_uri)
    experiment = client.get_experiment_by_name("intent-classifier")
    [parent] = client.search_runs([experiment.experiment_id], "tags.`shoplab.run_kind` = 'training'")
    assert parent.info.status == "FAILED"
    assert "shoplab.registration_complete" not in parent.data.tags


def test_registry_metadata_does_not_carry_the_user_or_local_paths(
    tracking_uri: str, make_record, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Run from the repository, MLflow adds git tags (the remote URL names the account). Under pytest it does not
    # detect git, so the context is forced here.
    git_tags = {
        "mlflow.source.git.commit": "b" * 40,
        "mlflow.source.git.branch": "feature/x",
        "mlflow.source.git.repoURL": "https://example.invalid/someone/repo.git",
    }
    monkeypatch.setattr(GitRunContext, "in_context", lambda self: True)
    monkeypatch.setattr(GitRunContext, "tags", lambda self: dict(git_tags))

    result = _track(tracking_uri, make_record())

    client = MlflowClient(tracking_uri)
    run = client.get_run(result.run_id)
    version = client.get_model_version(REGISTERED_MODEL_NAME, "1")
    logged_models = client.search_logged_models([run.info.experiment_id])
    values = [*run.data.tags.values(), *version.tags.values(), version.user_id or "", version.description or ""]
    for model in logged_models:
        values.extend(model.tags.values())
        assert not [key for key in model.tags if key.startswith("mlflow.source.git")]
    for value in values:
        assert not [leak for leak in (getpass.getuser(), str(REPO_ROOT), REPO_ROOT.as_posix()) if leak in value]
