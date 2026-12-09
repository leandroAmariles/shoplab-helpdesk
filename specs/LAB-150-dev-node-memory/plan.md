# Plan de implementación: Margen de memoria en el nodo de dev (LAB-150)

**Spec**: [spec.md](spec.md) · **Investigación**: [research.md](research.md) · **Guía**: [quickstart.md](quickstart.md)

## Resumen

Langfuse y Grafana pasan a ser opcionales en dev y se apagan por defecto. Terraform y Argo CD los instalan solo si se piden con
`make up OPTIONAL_COMPONENTS=...`; `make up` comprueba la memoria de Docker antes de crear nada; la decisión y las mediciones
quedan en `docs/capacidad-dev.md` de `shoplab-infra`.

## Contexto técnico

- Código: `shoplab-infra` (Terraform `modules/platform` y `envs/dev`, `k8s/`, `scripts/`, `docs/`).
- Pruebas: `terraform test` del módulo (`make tf-test`), `scripts/tests/optional-components.test.sh` (`make test-ci-scripts`) y
  `scripts/kustomize-build.sh` en la CI (valida también el componente opcional).
- Sin endpoints HTTP: no hay `requests.http`. Sin servicio nuevo.

## Comprobación de la constitución

- **IV. Test-first**: casos del módulo y del script escritos y vistos fallar antes.
- **VII. Simplicidad**: dos variables de Terraform y un componente de kustomize; sin operador ni script de reparto nuevo.
- **V. RAG guiado por evaluación**: no aplica.

## Cambios

1. `modules/platform`: `grafana_enabled` y `argocd_components` (con validación de ruta), y los casos de prueba.
2. `envs/dev`: `optional_components` (solo `langfuse` y `grafana`) conectada al módulo.
3. `k8s/`: Langfuse sale de la base y del overlay dev a `k8s/optional/langfuse`; componente `k8s/argocd-optional/langfuse`.
4. `scripts/`: `optional-components.sh`, `check-memory.sh`, y cambios en `up.sh`, `forward.sh`, `quality.sh` y `kustomize-build.sh`.
5. `docs/capacidad-dev.md`, y notas en `docs/observability.md` y el README.

## Riesgos

- **Migración de un entorno ya creado**: mientras se reparten los recursos de Langfuse entre `shoplab-dev` y `shoplab-langfuse`,
  Argo CD puede avisar de recursos compartidos; los datos se conservan por los PVC.
- **Langfuse activado** deja el nodo por encima de lo asignable: se avisa en `make up` y se documenta.
- **Los 12 GiB** del mínimo de Docker son una estimación.
