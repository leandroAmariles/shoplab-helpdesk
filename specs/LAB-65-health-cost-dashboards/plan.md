# Implementation Plan: Paneles de salud y coste (Prometheus + Grafana)

**Branch**: `feature/LAB-65-health-cost-dashboards` | **Date**: 2026-12-13 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/LAB-65-health-cost-dashboards/spec.md`

## Summary

LAB-102 dejó Prometheus + Grafana con paneles por servicio y LAB-84 el gateway LiteLLM con precios de referencia, pero:

1. No hay un panel agregado de salud (disponibilidad, p95, errores), y `gateway` y `catalog-service` no publican los
   histogramas necesarios para el p95.
2. Ningún componente publica métricas de tokens ni coste en Prometheus.

El lag de consumidores Kafka queda aplazado a F4.

El trabajo se reparte en cuatro repositorios, sin tocar los dashboards base de LAB-102 ni añadir alertas o k6:

- `shoplab-gateway` y `shoplab-catalog-service`: histogramas de latencia (y etiqueta `application` en el gateway).
- `shoplab-helpdesk`: callback `prometheus` de LiteLLM sin autenticación en `/metrics/`, con etiquetas sensibles excluidas
  y puerto en loopback; job de Prometheus; dashboards `health.json` y `llm-cost.json`; documentación y ADR.
- `shoplab-infra`: `ServiceMonitor` y `NetworkPolicy` de `litellm` y copia de su configuración.

## Technical Context

**Language/Version**: YAML (LiteLLM, Prometheus, Compose, Kustomize, Spring), JSON (Grafana `schemaVersion: 41`), Python
(pruebas de `infra/litellm`), Java 21 (pruebas en gateway y catalog).

**Primary Dependencies**: `ghcr.io/berriai/litellm` `1.110.2` (compose) y `v1.109.1` (clúster); Spring Boot 4.1.2 con
Actuator y Micrometer en gateway y catalog; `prom/prometheus:v3.16.0` y Grafana (compose); `kube-prometheus-stack`
(clúster).

**Storage**: series de Prometheus (`prometheus_data` en compose, 15 días; `dev`, 6 h sin volumen). Sin cambios de base de
datos.

**Testing**:
- `shoplab-gateway` y `shoplab-catalog-service`: prueba que falla primero sobre `/actuator/prometheus`; `mvn verify`.
- `shoplab-helpdesk`: invariantes en `infra/litellm/tests/`, `check-dashboards.sh`, `kubectl kustomize`,
  `docker compose config` y la verificación local del `quickstart.md`.
- `shoplab-infra`: `make check` y la verificación en `dev`.

**Target Platform**: Docker Compose local (`--profile observability`) y clúster k3s local (`dev`).

**Project Type**: observabilidad e infraestructura como código.

**Performance Goals**: targets `UP` en menos de 60 s; tokens y coste visibles en menos de 2 minutos.

**Constraints**:
- Kafka fuera de alcance hasta F4.
- En `dev` se ven como mucho 6 h; no se cambia la retención ni se añade volumen.
- No modificar `http.json`, `jvm.json` ni `pods.json`; no añadir reglas SLO ni k6 (LAB-97).

## Constitution Check

| Principio | Estado | Notas |
|---|---|---|
| I. Modular Monolith First | N/A | Respeta los servicios actuales (ADR-0031/0035); no introduce Kafka. |
| II. Hexagonal Architecture | PASS | No toca dominio ni casos de uso: solo configuración. |
| III. English Identifiers, Typed Errors | PASS | Identificadores en inglés; textos en español. |
| IV. Test-First with Coverage Gate | PASS | Pruebas que fallan primero para los histogramas y los invariantes del gateway de modelos. |
| V. Evaluation-Driven RAG | N/A | No cambia prompts, chunking, embeddings ni recuperación. |
| VI. Observability and Safe AI Handling | PASS | Sin prompts, claves ni sus hashes en las métricas (`research.md` D4). |
| VII. Simplicity and Documented Decisions | PASS | LiteLLM como única fuente; ADR para `/metrics/` sin autenticación. |

## Ficheros

### Se tocan

| Repositorio | Fichero |
|---|---|
| `shoplab-gateway` | `src/main/resources/application.yml`, `src/test/java/com/shoplab/gateway/ManagementEndpointsTest.java` |
| `shoplab-catalog-service` | `src/main/resources/application.yml`, `src/test/java/com/shoplab/catalog/CatalogApiIntegrationTest.java` |
| `shoplab-helpdesk` | `infra/litellm/config.yaml`, `infra/litellm/tests/test_config_invariants.py`, `infra/litellm/tests/test_compose_isolation.py` |
| `shoplab-helpdesk` | `infra/docker-compose.yml`, `infra/.env.example` |
| `shoplab-helpdesk` | `infra/observability/dashboards/{health,llm-cost}.json` (nuevos), `kustomization.yaml`, `prometheus/prometheus.yml` |
| `shoplab-helpdesk` | `docs/observabilidad.md`, `docs/gateway-de-modelos.md`, `docs/adr/` (ADR nuevo e índice) |
| `shoplab-infra` | `k8s/base/litellm/{servicemonitor.yaml (nuevo), kustomization.yaml, networkpolicy.yaml, files/}` |
| `shoplab-infra` | `docs/observability.md`, `docs/gateway-de-modelos.md` |

El job de despliegue de `gateway` y `catalog-service` actualiza solo sus `overlays/dev` en `shoplab-infra`.

### No se tocan

`infra/observability/dashboards/{http,jvm,pods}.json`, `shoplab-infra/k8s/base/alerts/prometheusrule.yaml`.

## Pull requests y orden de merge

1. **`shoplab-gateway`** y **`shoplab-catalog-service`** (independientes entre sí). Al fusionar, fusionar su PR de
   release-please: publica la imagen y el despliegue actualiza `apps/<servicio>/overlays/dev` en `shoplab-infra`.
2. **`shoplab-helpdesk`**: después de las releases, porque sube las versiones de `gateway` y `catalog-service` en compose a
   las que declara `dev` (`make check-images`). Al fusionar, Argo CD ya publica los dashboards en `dev`.
3. **`shoplab-infra`**: después de helpdesk, porque copia `infra/litellm` desde su `main` actualizado. La
   `NetworkPolicy` y el `ServiceMonitor` van en el mismo PR.
4. **Verificación en `dev`**.

Entre los pasos 2 y 3 el dashboard de LLM aparece en `dev` sin datos.

## Riesgos

- **Versión de LiteLLM**: nombres y etiquetas comprobados en `1.110.2` y `v1.109.1`. Si Dependabot la sube antes (PR #226),
  repetir la verificación local.
- **`NetworkPolicy`**: no comprobada en un clúster; la etiqueta del pod de Prometheus se confirma en T024.
- **Rollout del gateway en `dev`**: con una réplica y `maxUnavailable: 1`, se corta unos segundos al desplegar.

## Complexity Tracking

> Sin violaciones de la Constitución.
