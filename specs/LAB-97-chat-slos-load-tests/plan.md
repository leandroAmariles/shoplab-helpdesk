# Implementation Plan: SLOs y pruebas de carga del chat

**Branch**: `feature/LAB-97-chat-slos-load-tests` | **Date**: 2026-12-29 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-97-chat-slos-load-tests/spec.md`

## Summary

LAB-65 dejó expuestas las métricas de salud y coste de LiteLLM (ADR-0042) y los histogramas HTTP en Prometheus + Grafana, pero el chat carece de:

1. Definición formal de sus cuatro SLOs (TTFT p95, latencia p95 por turno, tasa de error y coste de referencia por conversación) y un dashboard dedicado para seguirlos.
2. Alertas automáticas cuando se rompe un SLO.
3. Pruebas de carga reproducibles con k6 contra el clúster local con guardado de resultados por ejecución y protección frente a alteración de datos reales o agotamiento de Ollama.
4. Un documento con la capacidad medida en el hardware local y el análisis de qué cambiaría con GPU dedicada o con un modelo cloud.

Siguiendo las decisiones del coordinador, el trabajo se reparte en **dos repositorios** (`shoplab-helpdesk` y `shoplab-infra`), sin tocar `shoplab-chat-service`, sin duplicar métricas de LAB-65, sin modificar los 5 dashboards existentes y sin solaparse con LAB-141 (comparativa JDBC/R2DBC):

- **`shoplab-helpdesk`**: dashboard nuevo `ShopLab · Chat SLOs` (`infra/observability/dashboards/chat-slos.json`), suite k6 bajo `load-tests/` con target `make load-test` y resultados por ejecución (`load-tests/results/runs/` y `reference/`), validación estática en CI, y documentación (`docs/capacidad-chat.md`, `docs/observabilidad.md`, `README.md`).
- **`shoplab-infra`**: `PrometheusRule/chat-slos` (`k8s/base/alerts/chat-slos-prometheusrule.yaml`), soporte multi-regla en `scripts/prom-rules.sh`, pruebas `promtool` (`rules-tests/chat-slos.test.yaml`) y actualización de `docs/observability.md`.

## Technical Context

**Language/Version**: JavaScript ES6 para k6 (`grafana/k6:1.1.0`), Bash (envoltorios y limpieza de resultados), JSON (dashboard Grafana `schemaVersion: 41`, corpus `prompts.json`, `summary.json`), YAML (Kustomize, `PrometheusRule`, `promtool` tests), Markdown (documentación de capacidad y reportes).

**Primary Dependencies**: `grafana/k6:1.1.0` (imagen Docker línea 1.x con versión fija o binario local k6), `kube-prometheus-stack` (Prometheus + Alertmanager + Grafana opcional en `dev`), `promtool` `3.15.0` y `yq` `4.53.6` (fijados en `shoplab-infra/versions.env`), `kubectl` / `kustomize`, `python3` / `jq` para agregación de resultados, PostgreSQL (`psql` en contenedor o host para limpieza acotada de `multi-turn`).

**Storage**: archivos por ejecución en disco (`load-tests/results/runs/<run-id>/`, ignorado en git) y corridas de referencia curadas en git (`load-tests/results/reference/<fecha>-<perfil>/`); series existentes en Prometheus (`6h` sin PVC en `dev`, `15d` en compose). Sin cambios de esquema de base de datos ni nuevos volúmenes.

**Testing**:
- `shoplab-helpdesk`: `bash infra/observability/check-dashboards.sh`, `kubectl kustomize infra/observability` (6 ConfigMaps), validación estática de `load-tests/k6/prompts.json` y `bash -n load-tests/scripts/*.sh`, más pruebas en vivo con `make load-test` contra `make up OPTIONAL_COMPONENTS=grafana`.
- `shoplab-infra`: `make check` (`kustomize`, `kubeconform`, `policies`, `prom-rules` ejecutando `promtool check rules` y `promtool test rules` sobre `service-down.test.yaml` y `chat-slos.test.yaml`).

**Target Platform**: clúster k3s local de `dev` (`make up`, observabilidad con `OPTIONAL_COMPONENTS=grafana`, ingreso en `http://shoplab.localtest.me:8080`) y, de forma opcional, Docker Compose (`make up-all` + `--profile observability` para Prometheus; sin alertas `PrometheusRule` en compose).

**Project Type**: observabilidad, alertas como código, pruebas de carga y documentación de capacidad.

**Performance Goals**: objetivos iniciales de SLO propuestos (los dependientes del hardware marcados **`A comprobar`** y recalibrables tras la primera medición real): TTFT p95 `<= 4.0 s`, latencia p95 por turno `<= 20.0 s`, tasa de error `<= 2 %`, coste de referencia por conversación (`N = 3` turnos) `<= $0.005 USD`.

**Constraints**:
- Reutilizar exclusivamente métricas existentes tras LAB-65 (ADR-0042); no tocar `shoplab-chat-service` ni ningún otro servicio de aplicación.
- No modificar `http.json`, `jvm.json`, `pods.json`, `health.json`, `llm-cost.json` ni `ServiceDown` (`k8s/base/alerts/prometheusrule.yaml`).
- Sin reglas Grafana-managed aparte: alertas únicamente como `PrometheusRule` en `shoplab-infra`.
- No ejecutar k6 en CI; no alterar datos reales ni agotar Ollama o el presupuesto diario de LiteLLM (`$5.00 USD / 1d`).
- No solaparse con LAB-141 (comparativa JDBC vs R2DBC).

**Scale/Scope**: medición de capacidad en máquina local de desarrollo (nodo Floci 8,8 GiB / 2 CPU + Ollama en Docker del host con `llama3.2:3b` y `bge-m3`), perfiles de 1 a 6 VUs (configurable, techo `A comprobar`) y extrapolación analítica a GPU dedicada y modelo cloud.

## Constitution Check

*Evaluación pre-diseño y post-diseño contra `.specify/memory/constitution.md` (v1.2.0):*

| Principio | Estado | Notas |
|---|---|---|
| I. Modular Monolith First, Extract Later | N/A | No crea ni modifica microservicios ni añade Kafka; opera sobre la topología extraída vigente (ADR-0031/0035). |
| II. Hexagonal Architecture and Domain Purity | N/A | No modifica código Java de dominio ni adaptadores. |
| III. English Identifiers, Typed Errors | PASS | Identificadores de métricas, alertas (`Chat*SLOBreach`), claves JSON, scripts y archivos en inglés; documentación, specs y etiquetas legibles en español. |
| IV. Test-First with Coverage Gate | PASS | Reglas Prometheus probadas de forma determinista con `promtool test rules` (`rules-tests/chat-slos.test.yaml`) antes/junto con el manifiesto; validación estática de dashboard, scripts y JSON; sin llamadas a LLM en CI. |
| V. Evaluation-Driven RAG | N/A | No cambia prompts, chunking, embeddings ni recuperación. |
| VI. Observability and Safe AI Handling | PASS | Reutiliza métricas seguras de LAB-65 / ADR-0042 (sin `conversation_id`, prompts ni claves en Prometheus); prompts sintéticos públicos sin PII; limpieza automática de `conversation_turn` en `multi-turn`. |
| VII. Simplicity and Documented Decisions | PASS | Reutiliza `PrometheusRule`, `prom-rules.sh`, ADR-0009 y `grafana/k6` estándar sin `xk6-sse`, sin reglas duplicadas en Grafana y sin cambios de código en servicios. |

*Post-design re-check*: sin violaciones ni desviaciones; no se requiere un ADR nuevo porque sigue exactamente ADR-0009 (fuente única de dashboards y `PrometheusRule` en `shoplab-infra`) y ADR-0042 (sin `conversation_id` ni autenticación en `/metrics/` de LiteLLM).

## Project Structure

### Documentation (this feature)

```text
specs/LAB-97-chat-slos-load-tests/
├── spec.md                              # Especificación funcional y decisiones del coordinador
├── checklists/
│   └── requirements.md                  # Checklist de calidad de la spec
├── plan.md                              # Este plan de implementación
├── research.md                          # Hallazgos en código, decisiones D1–D9 y lista A comprobar
├── data-model.md                        # Catálogo de SLOs, paneles, métricas k6 y esquemas JSON
├── contracts/
│   └── slos-alerts-and-k6.md            # Contratos exactos de dashboard, PrometheusRule, k6 y docs
├── quickstart.md                        # Guía de validación estática y en vivo
└── tasks.md                             # Desglose de tareas por repositorio y orden de merge
```

### Ficheros afectados (implementación)

#### Se crean o modifican

| Repositorio | Fichero | Cambio |
|---|---|---|
| `shoplab-helpdesk` | `infra/observability/dashboards/chat-slos.json` | Nuevo: dashboard `ShopLab · Chat SLOs` (`uid: shoplab-chat-slos`) |
| `shoplab-helpdesk` | `infra/observability/kustomization.yaml` | Registrar `shoplab-dashboard-chat-slos` (6 `ConfigMap`) |
| `shoplab-helpdesk` | `load-tests/k6/chat-load.js`, `load-tests/k6/lib/sse.js`, `load-tests/k6/prompts.json` | Nuevo: suite k6 con perfiles `smoke`, `baseline`, `ramp`, `multi-turn` y parser SSE |
| `shoplab-helpdesk` | `load-tests/scripts/run-chat-load.sh`, `load-tests/scripts/cleanup-load-turns.sh` | Nuevo: envoltorio pre-flight/ejecución/coste y limpieza segura de `conversation_turn` |
| `shoplab-helpdesk` | `load-tests/README.md`, `load-tests/results/{.gitkeep,runs/.gitkeep,reference/.gitkeep}` | Nuevo: guía rápida y estructura de resultados por ejecución y de referencia |
| `shoplab-helpdesk` | `load-tests/results/reference/<fecha>-<perfil>/{summary.json,k6-raw-summary.json,report.md}` | Nuevo (tras medición real en `dev`): corrida de referencia archivada |
| `shoplab-helpdesk` | `Makefile`, `.gitignore`, `.github/workflows/ci.yml` | Target `load-test`; ignorar `load-tests/results/runs/*`; validación estática ligera de `load-tests/` en CI |
| `shoplab-helpdesk` | `docs/capacidad-chat.md` | Nuevo: definición de SLOs, capacidad medida local, calibración, análisis GPU/cloud y frontera LAB-141 |
| `shoplab-helpdesk` | `docs/observabilidad.md`, `README.md` | Actualizar tabla de 6 dashboards, enlace a alertas SLO, `make load-test` y `docs/capacidad-chat.md` |
| `shoplab-infra` | `k8s/base/alerts/chat-slos-prometheusrule.yaml` | Nuevo: `PrometheusRule/chat-slos` con las 4 alertas de SLO |
| `shoplab-infra` | `k8s/base/alerts/kustomization.yaml` | Registrar `chat-slos-prometheusrule.yaml` |
| `shoplab-infra` | `scripts/prom-rules.sh` | Fusionar `.spec.groups` de todas las `PrometheusRule` del overlay `dev` con `yq` `4.53.6` |
| `shoplab-infra` | `rules-tests/chat-slos.test.yaml` | Nuevo: pruebas unitarias `promtool test rules` para los 4 SLOs, bajo tráfico y aislamiento de `retrieval-*` |
| `shoplab-infra` | `docs/observability.md` | Actualizar conteo a 6 `ConfigMap` y documentar `PrometheusRule/chat-slos` y cómo probarlas |

#### No se tocan

- `shoplab-helpdesk/infra/observability/dashboards/{http,jvm,pods,health,llm-cost}.json`
- `shoplab-infra/k8s/base/alerts/prometheusrule.yaml` (`ServiceDown`) y `shoplab-infra/rules-tests/service-down.test.yaml`
- `shoplab-chat-service`, `shoplab-retrieval-service`, `shoplab-gateway`, `shoplab-catalog-service`, `shoplab-eval-service` y `shoplab-infra/terraform/modules/platform/monitoring.tf`

**Structure Decision**: mantener los scripts k6, resultados y documentación de capacidad en el repositorio paraguas `shoplab-helpdesk` (junto al dashboard versionado según ADR-0009) y las alertas `PrometheusRule` con sus pruebas `promtool` en `shoplab-infra` (junto a `ServiceDown`).

## Pull requests y orden de merge

1. **PR 1 — `shoplab-helpdesk` (implementación inicial: dashboard, suite k6 verificada con `smoke` local y plantilla/análisis de capacidad)**:
   - Antes de abrir/fusionar el PR 1, ejecutar un `make load-test LOAD_PROFILE=smoke` real contra `make up` (no depende de `shoplab-infra`) para validar de punta a punta k6, SSE, espera de scrape y `summary.json`.
   - Al fusionar en `main`, Argo CD (`shoplab-observability`) sincroniza `ShopLab · Chat SLOs` automáticamente al clúster `dev` y `make load-test` queda disponible para las pruebas completas.
2. **PR 2 — `shoplab-infra` (alertas `PrometheusRule/chat-slos`, `prom-rules.sh` multi-regla y `rules-tests/chat-slos.test.yaml`)**:
   - Se fusiona después de PR 1 para que el dashboard `ShopLab · Chat SLOs` citado en las anotaciones de alerta ya exista en Grafana (técnicamente las métricas ya están en `dev` desde LAB-65).
3. **Verificación en `dev` (`make up OPTIONAL_COMPONENTS=grafana`) y cierre de capacidad**:
   - Ejecutar `make load-test` (`smoke`, `baseline`, `ramp`, `multi-turn`) contra el clúster local, verificar alertas SLO en Prometheus/Alertmanager/Grafana Alerting y completar las cifras medidas (`A comprobar` → resultados reales + recalibración de umbrales si procede) en `docs/capacidad-chat.md` y `load-tests/results/reference/`.
   - Si la calibración modifica algún umbral numérico de alerta, abrir un commit/PR acotado de ajuste en `shoplab-infra` (`chat-slos-prometheusrule.yaml` + `rules-tests/chat-slos.test.yaml`) y reflejarlo en `shoplab-helpdesk` (`chat-slos.json` + `docs/capacidad-chat.md` + `load-tests/results/reference/`).

## Riesgos

- **Calibración dependiente del hardware (`A comprobar`) y techo de 30 s en Micrometer**: en máquinas solo con CPU, `llama3.2:3b` puede superar `4 s` de TTFT o `20 s` por turno con 2+ VUs; en equipos con GPU NVIDIA los tiempos serán mucho menores. Mitigación: los umbrales nacen marcados como `A comprobar`, la fase de verificación prevé su calibración documentada y se respeta el techo de `30 s` de los histogramas por defecto de Micrometer (paneles/alertas `<= 28 s`, mientras k6 mide sin tope en cliente).
- **Saturación de Ollama o memoria del nodo Floci (`8,8 GiB`, LAB-150)**: con `OPTIONAL_COMPONENTS=grafana` el nodo en reposo ronda el ~80 % de memoria asignable. Mitigación: no activar Langfuse a la vez durante la prueba de carga, acotar `MAX_VUS=6`, aplicar `abortOnFail` en k6 y asegurar la limpieza en `trap` incluso tras aborto.
- **Resolución de `shoplab.localtest.me` desde Docker en Windows/macOS vs Linux**: `localtest.me` y `localhost` apuntan a `127.0.0.1` dentro del contenedor. Mitigación: `--add-host=shoplab.localtest.me:host-gateway` para Docker Desktop (Windows/macOS, **A comprobar** en `quickstart.md` §4), `http://host.docker.internal:8080` en `compose`, y `--network host` o `K6_RUNNER=local` en Linux nativo (donde `kubectl port-forward` escucha en `127.0.0.1`).
- **Argo CD `selfHeal: true` y verificación de alertas**: editar `PrometheusRule/chat-slos` o apagar pods se revierte solo. Mitigación: `promtool test rules` cubre las 4 reglas reales y la verificación en vivo en `dev` usa una `PrometheusRule` temporal independiente (`chat-slos-smoke-test`) no gestionada por Argo CD.
- **Drift de `prom-rules.sh` con múltiples `PrometheusRule`**: mitigado con la fusión explícita `ireduce ({}; . *+ $item)` sobre `yq` `4.53.6` verificada por `make check` en `shoplab-infra`.

## Complexity Tracking

> Sin violaciones de la Constitución.
