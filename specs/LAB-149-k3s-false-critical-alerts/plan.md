# Plan de implementación: Un entorno sano sin alertas críticas falsas (LAB-149)

**Spec**: [spec.md](spec.md) · **Investigación**: [research.md](research.md) · **Guía**: [quickstart.md](quickstart.md)

## Resumen

Se desactiva en el chart la vigilancia de kube-controller-manager, kube-scheduler y kube-proxy, que k3s no expone, y se
documenta la decisión en `shoplab-infra`.

## Contexto técnico

- Código: `shoplab-infra`, `terraform/modules/platform/monitoring.tf` (release `kube-prometheus-stack` 92.13.1) y
  `docs/observability.md`.
- Pruebas: `terraform test` del módulo (`make tf-test`). Sin endpoints HTTP: no hay `requests.http`.
- Parte de LAB-148 (ya fusionado): comparte archivo y clúster; LAB-150 viene después.

## Comprobación de la constitución

- **IV. Test-first**: caso `does_not_watch_the_components_k3s_runs_inside_its_own_process`, escrito y visto fallar antes.
- **VII. Simplicidad**: tres valores del chart y un apartado de documentación.

## Cambios

1. `monitoring.tf`: `kubeControllerManager`, `kubeScheduler` y `kubeProxy` con `enabled = false`, comentando el porqué.
2. `platform.tftest.hcl`: el caso nuevo (los tres desactivados y kubelet, apiserver y coredns sin desactivar: FR-002).
3. `docs/observability.md`: apartado con el motivo, lo que desaparece y lo que se conserva, y el modo `kind` (FR-003).

## Riesgos

- Si en el futuro se usa otro tipo de clúster donde esos componentes sí son alcanzables, habrá que volver a activarlos; la
  documentación lo explica.
