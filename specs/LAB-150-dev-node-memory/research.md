# Investigación: memoria del nodo de dev (LAB-150)

## El nodo (2026-12-09)

- El nodo es un contenedor k3s que crea Floci con **límite de memoria de 9,45 GB (8,8 GiB)** y 2 CPU
  (`docker inspect`: `HostConfig.Memory`), aunque Docker tenga 15,5 GiB. Al pasarlo, Docker mata el contenedor y con él el clúster.
- Memoria asignable: 7436 Mi; el kubelet expulsa pods con `memory.available` < 6643 Mi (≈ 8,9 GiB usados). CPU asignable ~1940 m.
- No hay ajuste del tamaño en el repositorio (`terraform/modules/eks` no define tipo de instancia): lo decide Floci.

## Medición antes del cambio (dev con todo encendido, reposo)

| Medida | Valor |
|---|---|
| Memoria usada del nodo (`kubectl top node`) | 8325 Mi (111 % de lo asignable; el bug informó 97 % y 7253 Mi: ha seguido creciendo) |
| Memoria reservada / en límites | 5878 Mi (79 %) / 11 562 Mi (155 %) |
| CPU reservada | 1690 m (87 %) |
| Pods | 34 |

Memoria real por componente (Mi): Langfuse 2360 (ClickHouse 1024, web 772, worker 388, MinIO 106, Postgres 56, Redis 14),
LiteLLM 681, Grafana 600, Prometheus 458, retrieval-service 370, ingress-nginx 291, chat-service 271, Argo CD ~350, servicios
de la tienda ~200 cada uno. Los pods suman 6605 Mi; el resto (k3s, containerd, caché) ~1,7 GiB.

## Qué hace falta quitar

Objetivo: < 80 % de 7436 Mi = 5949 Mi, es decir, recortar ≥ 2376 Mi (calculado sobre 8325 Mi).

| Configuración | Memoria (calculada) | % | ¿< 80 %? |
|---|---|---|---|
| Todo | 8325 | 111 % | no |
| Sin Grafana | 7725 | 104 % | no |
| Sin Langfuse | 5965 | 80,2 % | no, por poco |
| Sin Langfuse ni Grafana | 5365 | 72 % | sí |

Con las dos opciones de la spec solo «ninguno» cumple FR-001; con una sola, ninguna. No hace falta ampliar el nodo (FR-003),
pero **Langfuse activado no cabe con margen**: queda en ~104 % y se documenta y avisa.

## Decisiones

1. **Ambos opcionales, apagados por defecto** (`optional_components`, vacío por defecto). Es la única combinación que da < 80 % con
   `make up` a secas (SC-001).
2. **Grafana**: `grafana.enabled` del chart desde una variable del módulo `platform` (`grafana_enabled`, por defecto `true` en el
   módulo; el ambiente dev la fija según `optional_components`).
3. **Langfuse**: sale de la base y del overlay `dev` a `k8s/optional/langfuse` con su propia Application
   (`k8s/argocd-optional/langfuse`, un `Component` de kustomize). Terraform lo añade a `spec.source.kustomize.components` de la
   Application raíz solo si se pide. Así el reparto sigue siendo GitOps y no hay pasos manuales (FR-005). Se comprobó que los
   manifiestos de Langfuse y el resto de `dev` rinden **idénticos** a los de antes.
4. **Elección persistente**: `make up OPTIONAL_COMPONENTS="..."` la guarda en `terraform/envs/dev/.optional-components`; un
   `make up` a secas la conserva (si no, apagaría Langfuse sin avisar). `make destroy` no la borra.
5. **Aviso de memoria antes de crear nada**: `scripts/check-memory.sh` falla si Docker tiene menos de 12 GiB (8,8 GiB del nodo
   + PostgreSQL, Ollama y el resto), con `MIN_DOCKER_MEMORY_MIB` y `ALLOW_LOW_MEMORY=1`. Los 12 GiB son una estimación.
6. **Scripts**: `up.sh` solo espera a `langfuse-web` si se pidió; `forward.sh` omite sin error los túneles apagados;
   `quality.sh` dice cómo pedir Langfuse.

Alternativas descartadas: ampliar el nodo (decidido que no); bajar los límites o requests de Langfuse (el consumo real, no el
reservado, es lo que llena el nodo: ClickHouse y la web ya usan 1,8 GiB); escalar a 0 a mano (Argo CD con `selfHeal` lo revierte en
segundos, comprobado); reservar sitio exacto para LAB-123 (fuera de alcance por la spec).

## Servicios con Langfuse apagado (caso límite de la spec)

Probado en dev con una NetworkPolicy temporal que dejaba sin respuesta las conexiones a `langfuse-web` (peor que un servicio
ausente): tres preguntas nuevas al chat dieron 200 con la respuesta completa en 0,7–1,2 s y sin eventos de error, y
`chat-service` registró «A batch of chat traces could not be delivered to Langfuse… the chat is not affected». Los prompts
versionados caen a los de respaldo del classpath (`PromptDefaults`); no se ejerció en esta prueba. La política temporal se eliminó.
`make quality` sí necesita Langfuse. Sin Grafana no hay visor; Prometheus y Alertmanager no dependen de ella.
