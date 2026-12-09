# Guía de validación: LAB-150

Requisitos: `shoplab-infra` con este cambio fusionado, Docker con ≥ 12 GiB.

1. **Entorno por defecto**: `make up`. El log dice `componentes opcionales: ninguno` y `memoria de Docker: N GiB`.
2. **Memoria (SC-001)**: a los 30 minutos y de nuevo tras unas horas, `kubectl --kubeconfig terraform/envs/dev/kubeconfig.yaml top node`:
   MEMORY% < 80. Y `kubectl describe node`: memoria y CPU reservadas por debajo de lo medido antes (79 % y 87 %).
3. **Rollouts (SC-002, SC-003)**: `kubectl -n shoplab-dev rollout restart deploy/<servicio>` para `gateway`, `chat-service`,
   `retrieval-service`, `eval-service`, `catalog-service`, `litellm` e `ingest`, de uno en uno, esperando
   `rollout status`. Sin pods `Pending`, `Evicted` ni `OOMKilled` (`kubectl get pods -A`).
4. **Langfuse opcional**: `make up OPTIONAL_COMPONENTS=langfuse` (aparece el AVISO de memoria; `shoplab-langfuse` en Argo CD,
   `langfuse-web` disponible, túnel en 3001). Después `make up` a secas conserva la elección, y `OPTIONAL_COMPONENTS=none` la quita.
5. **Grafana opcional**: `make up OPTIONAL_COMPONENTS=grafana` instala Grafana (túnel en 3000); sin ella el túnel sale `off`.
6. **Servicios sin Langfuse**: con Langfuse apagado, `POST /api/chat` responde 200 completo.
7. **Memoria insuficiente**: `MIN_DOCKER_MEMORY_MIB=99999 make up` falla antes de crear nada y explica cómo seguir.
