# Tasks: Paneles de salud y coste (Prometheus + Grafana)

**Input**: Design documents from `specs/LAB-65-health-cost-dashboards/`

**Prerequisites**: `plan.md`, `spec.md`, `research.md`, `data-model.md`, `contracts/dashboards-and-metrics.md`, `quickstart.md`

**Convención de rutas**: Toda ruta empieza por el nombre del repositorio (`shoplab-helpdesk/...` o `shoplab-infra/...`).

**Orden de merge**:
1. **Primero `shoplab-helpdesk`**: `shoplab-observability` (Argo CD) sincroniza `infra/observability` desde `main` de `shoplab-helpdesk`, y `shoplab-infra/scripts/sync-litellm-files.sh` copia `infra/litellm/config.yaml` desde `shoplab-helpdesk`.
2. **Segundo `shoplab-infra`**: incorpora `k8s/base/litellm/servicemonitor.yaml` y la copia sincronizada de `config.yaml`.

---

## Repositorio 1: `shoplab-helpdesk` (Mergear primero)

### Phase 1: Setup & Verificación previa (LiteLLM `/metrics`)

- [ ] T001 [US2] Verificar en la imagen fijada (`ghcr.io/berriai/litellm:1.110.2`) los nombres exactos y etiquetas de las métricas Prometheus expuestas en `/metrics` al activar el callback `prometheus` en `shoplab-helpdesk/infra/litellm/config.yaml` y actualizar `specs/LAB-65-health-cost-dashboards/data-model.md` si difieren.

### Phase 2: US2 — Exposición de métricas de LiteLLM y scrape local

- [ ] T002 [US2] Habilitar el callback `prometheus` junto a `shoplab_callbacks.shoplab_logger` en `shoplab-helpdesk/infra/litellm/config.yaml` (manteniendo `turn_off_message_logging: true` y `store_prompts_in_spend_logs: false`).
- [ ] T003 [P] [US2] Añadir el job `litellm` (`targets: ["litellm:4000"]`, `metrics_path: /metrics`) en `shoplab-helpdesk/infra/observability/prometheus/prometheus.yml`.
- [ ] T004 [US2] Ejecutar los tests existentes de LiteLLM en `shoplab-helpdesk/infra/litellm/tests/` (`uv run pytest`) para confirmar que la renderización y el callback de logs no se rompen.

### Phase 3: US1 & US3 — Dashboard de Salud (`ShopLab · Health`)

- [ ] T005 [P] [US1] [US3] Crear `shoplab-helpdesk/infra/observability/dashboards/health.json` (`uid: shoplab-health`, `title: ShopLab · Health`) con paneles de disponibilidad (`up`), latencia p95 por servicio (`http_server_requests_seconds_bucket`, `spring_cloud_gateway_requests_seconds_bucket`, `ingest_duration_seconds_bucket`, `chat_response_seconds_bucket`), tasa/porcentaje de errores por servicio y el panel de lag de consumidores Kafka (`kafka_consumergroup_lag` preparado para F4), sin tocar `http.json`, `jvm.json` ni `pods.json`.

### Phase 4: US2 — Dashboard de Tokens y Coste (`ShopLab · LLM & Cost`)

- [ ] T006 [P] [US2] Crear `shoplab-helpdesk/infra/observability/dashboards/llm-cost.json` (`uid: shoplab-llm-cost`, `title: ShopLab · LLM & Cost`) con paneles de tokens por día (entrada, salida, total), coste de referencia por día (USD), desglose por modelo y consumidor, tasa de peticiones, latencia p95 y errores/fallbacks de LiteLLM.

### Phase 5: Registro Kustomize y Validación estática (`shoplab-helpdesk`)

- [ ] T007 [US1] [US2] Registrar `shoplab-dashboard-health` (`dashboards/health.json`) y `shoplab-dashboard-llm-cost` (`dashboards/llm-cost.json`) en `shoplab-helpdesk/infra/observability/kustomization.yaml`.
- [ ] T008 [US1] [US2] [US3] Validar en `shoplab-helpdesk`: ejecutar `bash shoplab-helpdesk/infra/observability/check-dashboards.sh`, `kustomize build shoplab-helpdesk/infra/observability` (5 ConfigMaps) y `docker compose -f shoplab-helpdesk/infra/docker-compose.yml --profile observability config -q`.

**Checkpoint `shoplab-helpdesk`**: Abrir PR en `shoplab-helpdesk` y mergear a `main` antes de avanzar con `shoplab-infra`.

---

## Repositorio 2: `shoplab-infra` (Mergear segundo)

### Phase 6: ServiceMonitor de LiteLLM y sincronización

- [ ] T009 [US2] Crear `shoplab-infra/k8s/base/litellm/servicemonitor.yaml` apuntando al puerto `http` y ruta `/metrics` cada `30s`.
- [ ] T010 [US2] Añadir `servicemonitor.yaml` a `shoplab-infra/k8s/base/litellm/kustomization.yaml`.
- [ ] T011 [US2] Ejecutar `bash shoplab-infra/scripts/sync-litellm-files.sh` para actualizar `shoplab-infra/k8s/base/litellm/files/config.yaml` desde `shoplab-helpdesk/infra/litellm/config.yaml`.
- [ ] T012 [US1] [US2] Ejecutar `make check` en `shoplab-infra/` (`kustomize`, `policies`, `prom-rules`) y confirmar que pasa sin errores ni alertas modificadas (`shoplab-infra/k8s/base/alerts/prometheusrule.yaml` intacto).

---

## Verificación de Entorno (Final)

- [ ] T013 [US1] [US2] [US3] Ejecutar `make up` (comprobación única de entorno con observabilidad) y verificar: (a) target `litellm` en `UP` en Prometheus, (b) dashboards `ShopLab · Health` y `ShopLab · LLM & Cost` cargados en Grafana, (c) tokens/coste visibles tras una petición al gateway y (d) panel de lag Kafka sin errores de PromQL.

---

## Dependencies & Execution Order

- **T001 → T002 → T006**: confirmar nombres de métricas de LiteLLM antes de cerrar las consultas PromQL de `llm-cost.json`.
- **T005 y T006** pueden ejecutarse en paralelo (`[P]`) entre sí y en paralelo con **T002/T003**.
- **T007 → T008**: registrar ambos dashboards antes de ejecutar `kustomize build` y `check-dashboards.sh`.
- **Merge `shoplab-helpdesk` → T011 → T012 → Merge `shoplab-infra` → T013**: `sync-litellm-files.sh` y Argo CD (`shoplab-observability`) dependen de que `shoplab-helpdesk` esté fusionado o accesible.
