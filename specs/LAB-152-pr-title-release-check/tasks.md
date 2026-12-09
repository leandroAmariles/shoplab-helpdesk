# Tareas: Un título de PR mal formado no puede dejar un cambio sin versión (LAB-152)

- [x] T001 Reproducir y determinar la causa: PR #7 con título correcto, `main` con el mensaje del commit (`research.md`)
- [x] T002 Estado de los cinco repos: checks, rulesets, ajustes de fusión y patrón del PR de release (`research.md`)
- [x] T003 Simular la regla del título sobre los casos de la spec (`validation.md`)
- [x] T004 `pr-title.yml` en los cinco repositorios (copia del de `ingest`/`frontend`)
- [x] T005 `release-please-config.json`: `[LAB-100]` en el PR de release de chat, retrieval, catalog y eval
- [x] T006 Spec: FR-006 y SC-004 (el commit de squash es el título del PR)
- [x] T007 Contrato de los ajustes de GitHub (`contracts/main-ruleset.md`)
- [x] T008 `validation.md`; pedir autorización para commits y PR
- [ ] T009 Fusionar los cinco PR de código y el de la spec; el check `pr-title` corre y queda en verde en cada uno
- [ ] T010 **Con confirmación**: aplicar ajustes de fusión y ruleset en los cinco repos (`contracts/main-ruleset.md`)
- [ ] T011 PR de prueba mal titulado (`LAB-35 feat(x): y`) en cada repo: check en rojo y fusión bloqueada; título correcto: verde (SC-001, SC-002)
- [ ] T012 PR de un solo commit con título correcto y commit de formato de rama: en `main` queda el título del PR (SC-004)
- [ ] T013 El siguiente PR de release de cada repo se abre con `[LAB-100]` y se puede fusionar (FR-005)
- [ ] T014 **Con confirmación**: nota de la Release `v0.1.1` de `eval-service` con LAB-35 (opción a de `research.md`)
