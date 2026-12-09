# Investigación: alertas críticas permanentes en k3s (LAB-149)

## Hipótesis confirmada (2026-12-09, dev)

- `kube-system` solo tiene pods de CoreDNS y metrics-server: **no hay pods** de kube-scheduler, kube-controller-manager ni
  kube-proxy. k3s los ejecuta dentro de su propio proceso.
- El chart `kube-prometheus-stack` crea igualmente un `Service` y un `ServiceMonitor` por cada uno (puertos 10259, 10257 y
  10249); los `Service` no tienen endpoints, así que sus jobs tienen 0 targets.
- Las alertas son `absent(up{job="..."})` durante 15 min, severidad `critical`: se disparan siempre. Antes del cambio estaban
  disparadas `KubeProxyDown`, `KubeControllerManagerDown` y `KubeSchedulerDown` (desde el arranque del entorno).
- El chart ata todo lo relacionado a `kubeX.enabled`: renderizado antes y después con `helm template`.

| Renderizado del chart | `enabled` por defecto | Los tres desactivados |
|---|---|---|
| Reglas de alerta de los tres (`*Down` e `*InstanceUnreachable`) | 6 | 0 |
| Reglas de alerta en total | 155 | 149 (las 6 de arriba) |
| ServiceMonitor y Service de los tres | 6 | 0 |
| Reglas de grabación (`kube-scheduler.rules`) y paneles (controller-manager, proxy, scheduler) | presentes | ausentes |

## Decisión

Desactivar los tres (`kubeControllerManager`, `kubeScheduler`, `kubeProxy`: `enabled = false`) en `monitoring.tf`, como dice
la spec. Alternativas descartadas:

- **Exponer sus métricas**: exige argumentos de k3s que genera Floci (o `kind`), fuera de este repositorio, y no aporta valor
  a un laboratorio.
- **Silenciar o apagar solo las alertas** (`defaultRules.disabled`): dejaría ServiceMonitor, Service y paneles vacíos.
- **Apagar todas las reglas del plano de control**: viola FR-002.

## Reglas y paneles hermanos (caso límite de la spec)

Todo lo que depende de los tres jobs lo gobierna el mismo interruptor del chart, así que desaparece junto: las 6 alertas, las
reglas de grabación del scheduler y los 3 paneles. No quedan reglas que referencien esos jobs.

## Modo `kind`

Se aplica igual y se documenta. En `kind` esos componentes sí son pods, pero por defecto escuchan en `127.0.0.1` (kubeadm), así
que Prometheus tampoco los alcanza sin reconfigurarlos. **No verificado** en un clúster `kind` (no hay uno en este entorno).

## Otras alertas permanentes

Tras LAB-148 y este cambio solo queda `Watchdog`, que por diseño siempre está disparada. No aparecieron otras. El `ServiceMonitor`
de etcd sigue creado sin targets, pero no genera alerta (sus reglas no tienen datos); no es de este bug.
