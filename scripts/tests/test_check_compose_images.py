"""Run with: python -m unittest discover -s scripts/tests"""

import contextlib
import io
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

import check_compose_images as check

COMPOSE = """services:
  chat-service:
    image: ${CHAT_IMAGE:-ghcr.io/leandroamariles/chat-service:v0.4.1}
  frontend:
    # image: ghcr.io/leandroamariles/frontend:v0.0.1
    image: ${FRONTEND_IMAGE:-ghcr.io/leandroamariles/frontend:v0.26.0}
  postgres:
    image: pgvector/pgvector:0.8.7-pg16
"""
ENV_EXAMPLE = "FRONTEND_IMAGE=ghcr.io/leandroamariles/frontend:v0.26.0\n"
OVERLAY = """images:
- name: ghcr.io/leandroamariles/{name}
  newName: ghcr.io/leandroamariles/{name}
  newTag: {tag}
"""


class CheckComposeImagesTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = pathlib.Path(directory.name, "helpdesk")
        self.infra = pathlib.Path(directory.name, "shoplab-infra")
        self.write(self.root / "infra/docker-compose.yml", COMPOSE)
        self.write(self.root / "infra/.env.example", ENV_EXAMPLE)
        self.deploy("apps/chat-service/overlays/dev", "chat-service", "v0.4.1")
        self.deploy("k8s/overlays/dev", "frontend", "v0.26.0")

    @staticmethod
    def write(path, text):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def deploy(self, folder, name, tag):
        self.write(self.infra / folder / "kustomization.yaml", OVERLAY.format(name=name, tag=tag))

    def run_check(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = check.main(["--root", str(self.root), "--infra", str(self.infra)])
        return code, out.getvalue() + err.getvalue()

    def test_same_versions_pass(self):
        code, output = self.run_check()
        self.assertEqual(check.MATCH, code, output)
        self.assertIn("2 imágenes", output)

    def test_a_different_version_names_the_service_and_both_versions(self):
        self.deploy("apps/chat-service/overlays/dev", "chat-service", "v0.5.0")
        code, output = self.run_check()
        self.assertEqual(check.DRIFT, code)
        self.assertIn("chat-service: infra/docker-compose.yml usa v0.4.1, dev declara v0.5.0", output)

    def test_an_outdated_value_in_the_env_example_is_a_difference(self):
        self.write(self.root / "infra/.env.example", ENV_EXAMPLE.replace("v0.26.0", "v0.25.0"))
        code, output = self.run_check()
        self.assertEqual(check.DRIFT, code)
        self.assertIn("infra/.env.example usa v0.25.0", output)

    def test_an_image_that_dev_does_not_declare_fails_unless_it_has_a_reason(self):
        (self.infra / "apps/chat-service/overlays/dev/kustomization.yaml").unlink()
        self.assertEqual(check.DRIFT, self.run_check()[0])
        with mock.patch.dict(check.NOT_DEPLOYED_IN_DEV, {"chat-service": "solo local"}):
            code, output = self.run_check()
        self.assertEqual(check.MATCH, code, output)
        self.assertIn("Omitida chat-service: solo local", output)

    def test_a_missing_infrastructure_checkout_is_not_a_match(self):
        self.infra = self.infra.with_name("missing")
        code, output = self.run_check()
        self.assertEqual(check.UNREADABLE, code)
        self.assertIn("No se pudo comparar", output)

    def test_two_versions_of_one_image_in_dev_are_not_a_match(self):
        self.deploy("k8s/overlays/dev", "chat-service", "v0.9.0")
        self.assertEqual(check.UNREADABLE, self.run_check()[0])


if __name__ == "__main__":
    unittest.main()
