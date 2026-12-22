# Tasks: Paneles de salud y coste (Prometheus + Grafana)

**Input**: Design documents from `specs/LAB-65-health-cost-dashboards/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/dashboards-and-metrics.md`, `quickstart.md`

**Convención de rutas**: toda ruta empieza por el nombre del repositorio.

**Orden de merge**: (1) `shoplab-gateway` y `shoplab-catalog-service`, con sus releases → (2) `shoplab-helpdesk` →
(3) `shoplab-infra` → (4) verificación en `dev`. Motivos en `plan.md`.

No se genera `requests.http`: no se añade ni cambia ningún endpoint de la API de la aplicación.

---

## Phase 1: `shoplab-gateway` (US1)

- [x] T001 [US1] En `shoplab-gateway/src/test/java/com/shoplab/gateway/ManagementEndpointsTest.java`, ampliar `metricsAreExposedByRoute` para exigir `spring_cloud_gateway_requests_seconds_bucket`, `http_server_requests_seconds_bucket` y `application="gateway"`; ejecutar y ver que falla.
- [x] T002 [US1] Añadir a `shoplab-gateway/src/main/resources/application.yml` la configuración de `contracts/dashboards-and-metrics.md` §5.
- [ ] T003 [US1] `mvn verify`, PR `feat(observability): [LAB-65] publish latency histograms and the application label`, fusionar, fusionar el PR de release y confirmar el tag, la imagen y el nuevo `newTag` en `shoplab-infra/apps/gateway/overlays/dev/kustomization.yaml`. **Pendiente**: PR gateway#15 abierto con CI en verde; faltan fusión, el PR de release y el `newTag` de `dev`.

## Phase 2: `shoplab-catalog-service` (US1)

- [x] T004 [P] [US1] En `shoplab-catalog-service/src/test/java/com/shoplab/catalog/CatalogApiIntegrationTest.java`, añadir un caso (con `management.prometheus.metrics.export.enabled=true`) que pida `/api/catalog/categories` y exija `http_server_requests_seconds_bucket` en `/actuator/prometheus`; ver que falla.
- [x] T005 [US1] Añadir a `shoplab-catalog-service/src/main/resources/application.yml` la configuración de `contracts` §5.
- [ ] T006 [US1] `mvn verify`, PR `feat(observability): [LAB-65] publish HTTP latency histograms`, fusionar, fusionar el PR de release y confirmar tag, imagen y `newTag` en `shoplab-infra/apps/catalog-service/overlays/dev/kustomization.yaml`. **Pendiente**: PR catalog#16 abierto con CI en verde; faltan fusión, el PR de release y el `newTag` de `dev`.

---

## Phase 3: `shoplab-helpdesk`, gateway de modelos (US2)

- [x] T007 [US2] Pruebas que fallan primero: en `shoplab-helpdesk/infra/litellm/tests/test_config_invariants.py`, que `callbacks` contenga `shoplab_callbacks.shoplab_logger` y `prometheus`, que `require_auth_for_metrics_endpoint` sea `false` y que `prometheus_exclude_labels` contenga las ocho etiquetas de FR-004; en `test_compose_isolation.py`, que el puerto de `litellm` tenga `host_ip` `127.0.0.1`.
- [x] T008 [US2] Aplicar `contracts` §3 en `shoplab-helpdesk/infra/litellm/config.yaml`.
- [x] T009 [US2] Publicar `litellm` en `127.0.0.1` en `shoplab-helpdesk/infra/docker-compose.yml` y decirlo en el comentario de `LITELLM_PORT` de `infra/.env.example`.
- [x] T010 [P] [US2] Añadir el job `litellm` (`contracts` §4) a `shoplab-helpdesk/infra/observability/prometheus/prometheus.yml`.

## Phase 4: `shoplab-helpdesk`, dashboards (US1 y US2)

- [x] T011 [P] [US1] Crear `shoplab-helpdesk/infra/observability/dashboards/health.json` con los paneles de `data-model.md` §1.
- [x] T012 [P] [US2] Crear `shoplab-helpdesk/infra/observability/dashboards/llm-cost.json` con los paneles y descripciones de `data-model.md` §2.
- [x] T013 [US1] [US2] Registrar ambos en `shoplab-helpdesk/infra/observability/kustomization.yaml`.
- [ ] T014 [US1] Subir en `shoplab-helpdesk/infra/docker-compose.yml` las versiones por defecto de `gateway` y `catalog-service` a las de T003 y T006, y `GATEWAY_IMAGE` en `infra/.env.example` (y en el `infra/.env` local si la fija); `make check-images` sin diferencias en esas dos. **Parcial**: compose y `.env.example` ya usan `gateway` v0.2.0 y `catalog-service` v0.2.0 (releases e imágenes en ghcr.io verificadas). `catalog-service` coincide con `dev`; `gateway` no, porque `shoplab-infra/apps/gateway/overlays/dev` sigue en `newTag: v0.1.0`. **Falta**: el `newTag` v0.2.0 en `shoplab-infra`; entonces `make check-images` queda sin diferencias en esas dos y se marca.

## Phase 5: `shoplab-helpdesk`, documentación y validación

- [x] T015 [P] Actualizar `shoplab-helpdesk/docs/observabilidad.md` (tabla de dashboards y límite de 6 h) y `docs/gateway-de-modelos.md` (`/metrics/`, etiquetas excluidas, puerto en loopback).
- [x] T016 [P] Escribir el ADR «Métricas de LiteLLM sin autenticación» en `shoplab-helpdesk/docs/adr/` (siguiente número libre) a partir de `research.md` D4 y añadirlo a `docs/adr/README.md`.
- [ ] T017 [US1] [US2] Validar: `bash infra/observability/check-dashboards.sh`, `kubectl kustomize infra/observability` (5 ConfigMaps), `docker compose -f infra/docker-compose.yml --profile observability config -q`, `cd infra/litellm && uv run pytest`, y la verificación local del `quickstart.md` §2 (SC-002 a SC-006). **Parcial**: hecho en local con LiteLLM `1.110.2` (Dependabot #226 sigue sin fusionar) todo salvo SC-005 y el target `gateway`. `gateway` e `ingest` salieron DOWN solo por el entorno de la prueba (el puerto 8080 del host respondía 404 desde un contenedor e `ingest` no estaba en el proyecto de prueba). **SC-005 comprobado** con `gateway` v0.2.0 y `catalog-service` v0.2.0 en un proyecto compose aparte: tras 90 s de tráfico a `/api/catalog/categories`, las consultas de `health.json` devuelven p95 para `application="gateway"`, `application="catalog-service"` y `routeId="catalog"`, y ambos targets están `UP`. **Falta**: repetir SC-002 con los siete targets a la vez y la configuración real de Prometheus (la prueba usó solo estos dos servicios); entonces se marca.

**Checkpoint**: PR `feat(observability): [LAB-65] health and LLM cost dashboards`; fusionar antes de `shoplab-infra`.

---

## Phase 6: `shoplab-infra` (US1 y US2)

- [ ] T018 [US2] Crear `shoplab-infra/k8s/base/litellm/servicemonitor.yaml` (`contracts` §4) y añadirlo a `k8s/base/litellm/kustomization.yaml`.
- [ ] T019 [US2] Admitir a Prometheus en `shoplab-infra/k8s/base/litellm/networkpolicy.yaml` (`contracts` §4).
- [ ] T020 [US2] Con `shoplab-helpdesk` en `main` actualizado, ejecutar `bash scripts/sync-litellm-files.sh` y confirmar que `k8s/base/litellm/files/SOURCE` apunta a ese commit, sin cambios sin confirmar.
- [ ] T021 [P] Actualizar `shoplab-infra/docs/observability.md` (5 `ConfigMap`, `ServiceMonitor` de `litellm`, `make up OPTIONAL_COMPONENTS=grafana`) y `docs/gateway-de-modelos.md` (Prometheus llega a `litellm`).
- [ ] T022 [US1] [US2] `make check`; `k8s/base/alerts/prometheusrule.yaml` sin cambios.
- [ ] T023 PR `feat(observability): [LAB-65] scrape LiteLLM metrics in dev` y fusionar.

---

## Phase 7: Verificación en `dev`

- [ ] T024 [US1] [US2] `make up OPTIONAL_COMPONENTS=grafana` y comprobar: el pod de Prometheus tiene la etiqueta `app.kubernetes.io/name: prometheus`; el target `litellm` está `UP`; los dos dashboards cargan; tras dos preguntas al chat separadas por más de 30 s, los paneles de tokens y coste muestran datos (SC-008).

---

## Dependencies & Execution Order

- T001 → T002 → T003 y T004 → T005 → T006; los dos bloques en paralelo.
- T007 → T008 y T009. T010, T011 y T012 en paralelo.
- T003 y T006 → T014 → T017.
- Merge de `shoplab-helpdesk` → T020 → T022 → T023 → T024.
