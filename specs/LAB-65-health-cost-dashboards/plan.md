# Implementation Plan: Paneles de salud y coste (Prometheus + Grafana)

**Branch**: `feature/LAB-65-health-cost-dashboards` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-65-health-cost-dashboards/spec.md`

## Summary

LAB-102 dejó la base de Prometheus + Grafana con paneles por servicio (`http.json`, `jvm.json`, `pods.json`) y LAB-84 desplegó el gateway LiteLLM con precios de referencia, pero hoy:
1. No existe un dashboard agregado de **salud operativa** entre servicios (disponibilidad, latencia p95, errores). El criterio «lag de consumidores Kafka» queda **aplazado a F4** porque Kafka aún no existe en ningún repositorio.
2. Ningún servicio exporta métricas de **tokens ni coste** a Prometheus (`litellm` solo escribe logs JSON a stdout vía `shoplab_callbacks.py`).

Esta implementación cubre ambos puntos en dos repositorios (`shoplab-helpdesk` y `shoplab-infra`) sin modificar los dashboards base de LAB-102 (evitando colisión con LAB-134) y sin añadir alertas de SLO ni k6 (alcance de LAB-97):
- Habilitar el callback `prometheus` y `require_auth_for_metrics_endpoint: false` en `infra/litellm/config.yaml` (manteniendo `shoplab_callbacks.shoplab_logger` y privacidad de prompts).
- Recoger `litellm:4000/metrics` en `prometheus.yml` (local) y mediante `ServiceMonitor` en `shoplab-infra` (clúster).
- Añadir dos dashboards versionados en `infra/observability/dashboards/`: `health.json` (`ShopLab · Health`) y `llm-cost.json` (`ShopLab · LLM & Cost`), registrados en `infra/observability/kustomization.yaml`.

## Technical Context

**Language/Version**: YAML (LiteLLM, Prometheus, Kustomize, Kubernetes manifests), JSON (Grafana dashboards `schemaVersion: 41`), Bash (`check-dashboards.sh`).

**Primary Dependencies**:
- `ghcr.io/berriai/litellm:1.110.2` (compose) / `v1.109.1` (`shoplab-infra`) con callback `prometheus`.
- `kube-prometheus-stack` (clúster) y Prometheus + Grafana en perfil `observability` (compose).
- `kustomize`, `kubeconform`, `jq`/`python3` para validación estática en CI.

**Storage**: Series temporales en Prometheus (`prometheus_data` en compose; retención de 6 h en clúster `dev`). Sin cambios de base de datos.

**Testing**:
- `shoplab-helpdesk`: `bash infra/observability/check-dashboards.sh`, `kustomize build infra/observability`, `docker compose -f infra/docker-compose.yml --profile observability config`, tests unitarios existentes de `infra/litellm/tests/`.
- `shoplab-infra`: `make check` (`kustomize`, `policies`, `prom-rules`), `make up` (comprobación única de entorno).

**Target Platform**: Docker Compose local (`--profile observability`) y clúster k3s local (`dev` con Argo CD `shoplab-observability`).

**Project Type**: Observabilidad e infraestructura como código repartida entre `shoplab-helpdesk` (fuente única de dashboards y config de LiteLLM, ADR-0009) y `shoplab-infra` (manifiestos K8s y `ServiceMonitor`).

**Performance Goals**: Targets de Prometheus en `UP` en < 60 s; métricas de tokens y coste visibles en Grafana en < 2 min tras una petición.

**Constraints**:
- Sin Kafka activo hasta F4: el criterio de lag de consumidores Kafka queda aplazado a F4 y fuera del alcance de LAB-65.
- Retención de 6 h en clúster `dev`: los paneles diarios (`increase(...[24h])`) operan sobre la ventana disponible.
- No modificar `http.json`, `jvm.json`, `pods.json` (en paralelo LAB-134 toca el dashboard base de LAB-102).
- No añadir reglas SLO ni k6 (LAB-97).

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principio | Estado | Notas |
|---|---|---|
| I. Modular Monolith First, Extract Later | N/A (solo observabilidad/infra) | Respeta la arquitectura multi-servicio actual (ADR-0031/0035) y no introduce Kafka antes de F4. |
| II. Hexagonal Architecture and Domain Purity | PASS | No modifica código de dominio Java/Python; reutiliza el puerto/gateway existente (LiteLLM). |
| III. English Identifiers, Typed Errors | PASS | UIDs, nombres de ficheros y recursos K8s en inglés; textos de UI/docs en español. |
| IV. Test-First with Coverage Gate | PASS | Validación estática (`check-dashboards.sh`, `kustomize`, `make check`) antes de marcar completado; sin código Java nuevo. |
| V. Evaluation-Driven RAG | N/A | No cambia prompts, chunking, embeddings ni retrieval. |
| VI. Observability and Safe AI Handling | PASS | Expone tokens y coste sin prompts ni API keys; mantiene `turn_off_message_logging: true`. |
| VII. Simplicity and Documented Decisions | PASS | Reutiliza LiteLLM como fuente única (YAGNI), sigue ADR-0009 (una sola copia de dashboards en `shoplab-helpdesk`). |

## Ficheros de Dashboards y Alertas (Coordinación con LAB-134 y LAB-97)

### Ficheros que SE TOCAN en LAB-65

- `shoplab-helpdesk/infra/observability/dashboards/health.json` *(nuevo)* — Dashboard `ShopLab · Health` (disponibilidad, latencia p95 y errores por servicio).
- `shoplab-helpdesk/infra/observability/dashboards/llm-cost.json` *(nuevo)* — Dashboard `ShopLab · LLM & Cost` (tokens y coste por día, salud del gateway LiteLLM).
- `shoplab-helpdesk/infra/observability/kustomization.yaml` *(modificado)* — Añade `shoplab-dashboard-health` y `shoplab-dashboard-llm-cost`.
- `shoplab-helpdesk/infra/observability/prometheus/prometheus.yml` *(modificado)* — Añade job `litellm` (`litellm:4000/metrics`).
- `shoplab-helpdesk/infra/litellm/config.yaml` *(modificado)* — Habilita callback `prometheus` junto a `shoplab_callbacks.shoplab_logger`.
- `shoplab-infra/k8s/base/litellm/servicemonitor.yaml` *(nuevo)* — `ServiceMonitor` para `litellm` (`/metrics`).
- `shoplab-infra/k8s/base/litellm/kustomization.yaml` *(modificado)* — Incluye `servicemonitor.yaml`.
- `shoplab-infra/k8s/base/litellm/files/config.yaml` *(sincronizado)* — Copia sincronizada vía `scripts/sync-litellm-files.sh`.

### Ficheros que NO SE TOCAN en LAB-65

- `shoplab-helpdesk/infra/observability/dashboards/http.json` — Intacto (LAB-102 / paralelo con LAB-134).
- `shoplab-helpdesk/infra/observability/dashboards/jvm.json` — Intacto (LAB-102 / paralelo con LAB-134).
- `shoplab-helpdesk/infra/observability/dashboards/pods.json` — Intacto (LAB-102).
- `shoplab-infra/k8s/base/alerts/prometheusrule.yaml` — Intacto (alertas SLO reservadas para LAB-97).

## Project Structure

### Documentation (this feature)

```text
specs/LAB-65-health-cost-dashboards/
├── plan.md
├── research.md
├── data-model.md
├── quickstart.md
├── contracts/
│   └── dashboards-and-metrics.md
└── tasks.md
```

### Source Code (affected repositories)

```text
shoplab-helpdesk/
└── infra/
    ├── litellm/
    │   └── config.yaml
    └── observability/
        ├── kustomization.yaml
        ├── prometheus/
        │   └── prometheus.yml
        └── dashboards/
            ├── health.json          # nuevo
            └── llm-cost.json        # nuevo

shoplab-infra/
└── k8s/
    └── base/
        └── litellm/
            ├── kustomization.yaml
            ├── servicemonitor.yaml  # nuevo
            └── files/
                └── config.yaml      # sincronizado desde shoplab-helpdesk
```

**Structure Decision**: Se mantiene el patrón de fuente única de dashboards en `shoplab-helpdesk/infra/observability/` (ADR-0009), sincronizado automáticamente en el clúster por la Application `shoplab-observability`, y se añade únicamente el `ServiceMonitor` y la sincronización de `litellm/config.yaml` en `shoplab-infra`.

## Complexity Tracking

> Sin violaciones de la Constitución.
