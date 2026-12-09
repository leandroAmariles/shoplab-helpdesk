# Guía de validación: LAB-149

Requisitos: dev en marcha (`make up`) y LAB-148 aplicado.

1. **Alertas**: Alertmanager (`kubectl -n monitoring port-forward svc/kube-prometheus-stack-alertmanager 9093:9093`) o la
   consulta `ALERTS{alertstate="firing"}` en Prometheus: solo `Watchdog`.
2. **Reglas**: `curl` a `/api/v1/rules?type=alert` de Prometheus: ninguna regla con `KubeControllerManager`, `KubeScheduler` o
   `KubeProxy` en el nombre; sí `ServiceDown`, `KubeletDown` y `KubeAPIDown`.
3. **Recursos**: `kubectl -n monitoring get servicemonitor` sin los de controller-manager, scheduler y proxy.
4. **`ServiceDown` sigue funcionando**: `make prom-rules` (necesita `promtool`) o la CI; la regla vive en `k8s/base/alerts/`.
5. **Ciclo diario** (SC-001): `make down`, `make up`, esperar 30 min y repetir 1.
