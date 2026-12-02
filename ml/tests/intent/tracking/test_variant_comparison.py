"""The four variants of a training can be compared column by column (LAB-119)."""

from mlflow import MlflowClient

from intent.constants import EXPERIMENT_NAME, VARIANT_NAMES
from intent.tracking.mlflow_adapter import MlflowExperimentTracker


def _runs(uri: str, query: str):
    client = MlflowClient(uri)
    experiment = client.get_experiment_by_name(EXPERIMENT_NAME)
    return client.search_runs([experiment.experiment_id], query, order_by=["metrics.val_f1_macro DESC"])


def test_children_share_metric_names_and_identity_and_can_be_ranked(tracking_uri: str, make_record) -> None:
    record = make_record()
    tracker = MlflowExperimentTracker(tracking_uri)
    tracker.start(seed=record.seed, dataset_sha256=record.dataset_sha256, code_version=record.code_version)
    tracker.record(record)

    [parent] = _runs(tracking_uri, "tags.`shoplab.run_kind` = 'training'")
    children = _runs(
        tracking_uri,
        f"tags.`shoplab.run_kind` = 'variant' and tags.`shoplab.dataset_sha256` = '{record.dataset_sha256}' "
        f"and tags.`shoplab.git_commit` = '{record.code_version.commit}'",
    )

    assert sorted(child.info.run_name for child in children) == sorted(VARIANT_NAMES)
    assert len({frozenset(child.data.metrics) for child in children}) == 1
    scores = [child.data.metrics["val_f1_macro"] for child in children]
    assert scores == sorted(scores, reverse=True)
    for child in children:
        assert child.data.tags["mlflow.parentRunId"] == parent.info.run_id
        for name in ("shoplab.git_commit", "shoplab.git_dirty", "shoplab.dataset_sha256"):
            assert child.data.tags[name] == parent.data.tags[name]
        external = child.info.run_name == "embedding_logreg"
        assert child.data.tags["shoplab.requires_external_service"] == str(external).lower()
        assert ("shoplab.embedding_model_name" in child.data.tags) == external
