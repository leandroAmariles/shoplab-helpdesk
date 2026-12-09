# Plan de implementación: Métricas de contenedores disponibles en dev (LAB-148)

**Spec**: [spec.md](spec.md) · **Investigación**: [research.md](research.md) · **Guía**: [quickstart.md](quickstart.md)

## Resumen

Prometheus recibía 401 de kubelet y apiserver porque el chart usa un token legado que el apiserver de Floci no puede
verificar. Se pasa a autenticar con el token proyectado del pod mediante la scrape class del chart.

## Contexto técnico

- Repositorio de código: `shoplab-infra`, módulo `terraform/modules/platform/monitoring.tf` (release `kube-prometheus-stack`,
  chart 92.13.1, versión fijada).
- Pruebas: `terraform test` del módulo (`terraform/modules/platform/tests/platform.tftest.hcl`), que entra en
  `make tf-test` / `make check`.
- Sin endpoints HTTP propios: no hay `requests.http`. Sin servicio nuevo.

## Comprobación de la constitución

- **IV. Test-first**: se escribe primero la prueba del módulo y se ve fallar.
- **VII. Simplicidad**: dos valores del chart; sin script, sin parche, sin tocar Floci.
- **V. RAG guiado por evaluación**: no aplica.

## Cambios

1. `monitoring.tf`: `prometheus.controlPlaneScrapeClass.enabled = true` y `prometheus.serviceAccount.createTokenSecret = false`,
   con un comentario que explica el porqué.
2. `platform.tftest.hcl`: caso `scrapes_the_control_plane_with_the_projected_token`.

## Riesgos

- Otros lectores de los ServiceMonitor del chart que no soportan scrape classes necesitarían el Secret (el chart lo avisa);
  aquí solo los lee Prometheus.
- Un clúster ya creado se corrige con `make up` (Terraform actualiza el release); no hay que recrearlo.
