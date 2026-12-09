# Guía de validación: LAB-148

Requisitos: clúster de dev en marcha (`make up`), `kubectl` con el kubeconfig de dev.

1. **Targets**: en Prometheus, `up{job=~"apiserver|kubelet"}` debe dar 4 series con valor 1 (o la página *Targets*: todos `up`).
2. **Memoria por pod**: `count(count by (pod) (container_memory_working_set_bytes{namespace="shoplab-dev",container!=""}))`
   debe igualar el número de pods `Running` de `shoplab-dev` (`kubectl get pods -n shoplab-dev`).
3. **Alertas**: `KubeletDown`, `KubeletInstanceUnreachable`, `KubeAPIInstanceUnreachable` y `TargetDown` no deben estar
   disparadas (`KubeProxyDown`, `KubeControllerManagerDown` y `KubeSchedulerDown` son de LAB-150).
4. **Sin token legado**: `kubectl -n monitoring get secret kube-prometheus-stack-prometheus-token` debe responder `NotFound`.
5. **Ciclo diario** (SC-003): `make down`, `make up`, esperar 30 min y repetir 1 a 3.
6. **Clúster nuevo** (solo con permiso: borra la base de dev): `make destroy`, `make up` y repetir 1 a 3 sin pasos manuales.
