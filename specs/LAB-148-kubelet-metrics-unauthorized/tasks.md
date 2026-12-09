# Tareas: Métricas de contenedores disponibles en dev (LAB-148)

- [x] T001 Reproducir: 4 targets caídos con 401 y `count(container_memory_working_set_bytes)` vacío (`research.md`)
- [x] T002 Determinar la causa con tokens de distinto origen contra el apiserver (FR-001, `research.md`)
- [x] T003 Prueba que falla: `scrapes_the_control_plane_with_the_projected_token` en `platform.tftest.hcl`
- [x] T004 Activar `controlPlaneScrapeClass` y quitar el Secret legado en `monitoring.tf`
- [x] T005 `terraform test`, `terraform fmt -check`, `make validate` y `make pins` en verde
- [x] T006 Renderizar el chart: 0 Secrets legados y 7 ServiceMonitor con la scrape class
- [x] T007 Aplicar en dev (los dos valores) y comprobar: 0 targets caídos, memoria en 15 de 15 pods, alertas citadas resueltas
- [ ] T008 Tras fusionar: `make down` + `make up` con la rama principal; targets `up` y alertas resueltas 30 min después (SC-003, US2)
- [ ] T009 Tras fusionar: clúster nuevo desde cero (`make destroy` + `make up`) sin pasos manuales (US2, escenario 2)
- [x] T010 `validation.md` con las medidas; pedir autorización para commits y PR
