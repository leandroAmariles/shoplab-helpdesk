# Tareas: Margen de memoria en el nodo de dev (LAB-150)

- [x] T001 Medir el nodo: límite del contenedor, asignable y consumo por componente (`research.md`)
- [x] T002 Calcular qué configuración cumple FR-001 y confirmar que no hace falta ampliar el nodo (`research.md`)
- [x] T003 Pruebas del módulo que fallan: Grafana opcional y componentes de la raíz (`platform.tftest.hcl`)
- [x] T004 `grafana_enabled` y `argocd_components` en `modules/platform`; `optional_components` en `envs/dev`
- [x] T005 Langfuse a `k8s/optional/langfuse` y su Application como componente; comprobar render idéntico
- [x] T006 Pruebas de scripts que fallan: `optional-components.test.sh` (componentes y memoria de Docker)
- [x] T007 `optional-components.sh`, `check-memory.sh` y su integración en `up.sh` (esperas y `-var`), `forward.sh`, `quality.sh`
- [x] T008 `kustomize-build.sh` y `versions.env`: validar también el componente opcional en la CI
- [x] T009 `docs/capacidad-dev.md`, `docs/observability.md` y README (FR-004, US2)
- [x] T010 Caso límite: chat con `langfuse-web` inaccesible sigue respondiendo (probado en dev)
- [x] T011 `make fmt-check`, `tf-test`, `validate`, `pins` y `test-ci-scripts` en verde
- [ ] T012 En la CI: `make kustomize`, `make policies` y `make prom-rules` (en local faltan `kubeconform`, `yq` y `conftest`)
- [ ] T013 Tras fusionar: `make up` con el valor por defecto; memoria del nodo < 80 % a los 30 min (SC-001) y de nuevo tras horas
- [ ] T014 Tras fusionar: rollout de cada servicio, uno a uno, sin pods `Pending` ni expulsados ni reinicios por memoria (SC-002, SC-003)
- [ ] T015 Tras fusionar: `OPTIONAL_COMPONENTS=langfuse` y `=none` (alta y baja de Langfuse), y `make down` + `make up` conserva la elección
- [x] T016 `validation.md` con las medidas; pedir autorización para commits y PR
