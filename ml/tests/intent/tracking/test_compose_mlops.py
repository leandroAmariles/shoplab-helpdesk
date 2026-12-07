"""The `mlops` compose profile is optional and only exposes the UI on loopback (LAB-119). Skipped without docker."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

COMPOSE_FILE = Path(__file__).resolve().parents[4] / "infra" / "docker-compose.yml"
MLFLOW_SERVICES = {"mlflow-db-init", "mlflow-minio", "mlflow"}

pytestmark = pytest.mark.skipif(shutil.which("docker") is None, reason="docker compose is not installed")


def _services(tmp_path: Path, *profiles: str) -> dict:
    # An empty env file keeps a developer's infra/.env out of the assertions.
    env_file = tmp_path / "empty.env"
    env_file.write_text("", encoding="utf-8")
    command = ["docker", "compose", "--env-file", str(env_file), "-f", str(COMPOSE_FILE)]
    for profile in profiles:
        command += ["--profile", profile]
    command += ["config", "--format", "json"]
    result = subprocess.run(command, capture_output=True, text=True, check=False, encoding="utf-8")
    if result.returncode != 0:
        pytest.skip(f"docker compose config is not available: {result.stderr.strip()[:120]}")
    return json.loads(result.stdout)["services"]


def test_default_startup_has_no_tracking_services(tmp_path: Path) -> None:
    assert not [name for name in _services(tmp_path) if name.startswith("mlflow")]


def test_mlops_profile_adds_the_three_tracking_services(tmp_path: Path) -> None:
    assert MLFLOW_SERVICES <= set(_services(tmp_path, "mlops"))


def test_object_storage_publishes_no_port(tmp_path: Path) -> None:
    assert "ports" not in _services(tmp_path, "mlops")["mlflow-minio"]


def test_tracking_ui_is_published_only_on_loopback(tmp_path: Path) -> None:
    ports = _services(tmp_path, "mlops")["mlflow"]["ports"]
    assert [(p.get("host_ip"), str(p["published"]), p["target"]) for p in ports] == [("127.0.0.1", "5001", 5000)]


def test_tracking_services_stay_out_of_the_models_network(tmp_path: Path) -> None:
    services = _services(tmp_path, "mlops")
    for name in MLFLOW_SERVICES:
        assert "models" not in (services[name].get("networks") or {}), name


def test_database_init_runs_once_and_server_waits_for_it(tmp_path: Path) -> None:
    services = _services(tmp_path, "mlops")
    assert services["mlflow-db-init"]["restart"] == "no"
    depends = services["mlflow"]["depends_on"]
    assert depends["mlflow-db-init"]["condition"] == "service_completed_successfully"
    assert depends["mlflow-minio"]["condition"] == "service_healthy"


def test_inference_service_is_optional_too(tmp_path: Path) -> None:
    assert "ml-service" not in _services(tmp_path)


def test_inference_service_is_published_on_loopback_next_to_the_registry(tmp_path: Path) -> None:
    service = _services(tmp_path, "mlops")["ml-service"]

    ports = [(p.get("host_ip"), str(p["published"]), p["target"]) for p in service["ports"]]
    assert ports == [("127.0.0.1", "8086", 8000)]
    assert service["environment"]["MLFLOW_TRACKING_URI"] == "http://mlflow:5000"
    assert service["depends_on"]["mlflow"]["condition"] == "service_healthy"
    assert "models" not in (service.get("networks") or {})
    # Liveness, not readiness: without a champion the container is healthy and keeps retrying.
    assert "/health/live" in " ".join(service["healthcheck"]["test"])
