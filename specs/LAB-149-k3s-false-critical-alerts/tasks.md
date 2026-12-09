# Tareas: Un entorno sano sin alertas críticas falsas (LAB-149)

- [x] T001 Confirmar la hipótesis: sin pods ni endpoints de los tres componentes en k3s (`research.md`)
- [x] T002 Renderizar el chart con y sin los tres: reglas, ServiceMonitor, reglas de grabación y paneles (`research.md`)
- [x] T003 Prueba que falla: `does_not_watch_the_components_k3s_runs_inside_its_own_process` en `platform.tftest.hcl`
- [x] T004 Desactivar los tres en `monitoring.tf`
- [x] T005 `terraform test` (20 casos), `make fmt-check`, `make validate`, `make pins` en verde
- [x] T006 Documentar la decisión en `docs/observability.md` (FR-003, US2)
- [x] T007 Aplicar en dev y medir: solo `Watchdog` disparada, 18 de 18 targets `up`, `ServiceDown` y `KubeletDown` cargadas
- [ ] T008 `make prom-rules` (promtool, prueba de `ServiceDown`) en la CI: en local falta `kubeconform`
- [ ] T009 Tras fusionar: `make down` + `make up`; 30 min después solo `Watchdog` (SC-001, FR-004)
- [x] T010 `validation.md` con las medidas; pedir autorización para commits y PR
