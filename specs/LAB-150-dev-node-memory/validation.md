# Validación: LAB-150

Estado: **parcial**. Implementado y probado en local y contra dev (antes y caso límite); la medición final con `make up` real se
hace tras fusionar.

| Criterio | Antes | Después | Estado |
|---|---|---|---|
| Memoria usada del nodo en reposo | 8325 Mi (111 %) | ~5365 Mi (~72 %), **calculada** restando lo medido de Langfuse (2360) y Grafana (600) | ⏳ T013 |
| Memoria reservada / CPU reservada | 79 % / 87 % | ~45 % / ~54 % (calculado: −2496 Mi y −650 m de requests) | ⏳ T013 |
| FR-002 / SC-002: rollouts de cada servicio | no medido | pendiente | ⏳ T014 |
| SC-003: pods reiniciados por falta de memoria | no medido | pendiente | ⏳ T014 |
| FR-003: opcionales sin ampliar el nodo | — | Grafana y Langfuse opcionales, apagados por defecto; nodo sin cambios | ✅ |
| FR-004: decisión y mediciones documentadas | — | `docs/capacidad-dev.md` de `shoplab-infra` | ✅ |
| FR-005: con `make up`, sin pasos manuales | — | `OPTIONAL_COMPONENTS` + Terraform + Argo CD; elección guardada | ✅ en código, ⏳ T015 en vivo |
| Caso límite: servicio con Langfuse apagado | — | chat con `langfuse-web` inaccesible: 3 preguntas nuevas, 200 y respuesta completa | ✅ |
| Caso límite: equipo sin memoria suficiente | — | `check-memory.sh` falla antes de crear nada (prueba con 8 GiB) | ✅ |
| Render de Langfuse y del resto de `dev` | — | idénticos a los de antes (12 y 26 recursos) | ✅ |

## Notas

- `terraform test`: 25 casos (5 nuevos, vistos fallar antes). `scripts/tests/optional-components.test.sh`: 17 casos. Pasan también
  `make fmt-check`, `validate`, `pins` y `test-ci-scripts`.
- **No se pudo medir «después» en vivo**: Argo CD (`selfHeal`) revierte en segundos una escala a 0 a mano, y los manifiestos
  nuevos no están en `main` todavía. Las cifras de «después» son cálculos sobre la medición real.
- Con **Langfuse activado** el nodo queda en ~104 % de lo asignable: no cumple FR-001 y no se prometió; se avisa en `make up`.
- Falta en la CI: `make kustomize`, `policies` y `prom-rules` (no hay `kubeconform`, `yq` ni `conftest` en local).
- Afecta a la prueba de dev de LAB-146 (escalar `langfuse-web`) y a `make quality`: ahora hay que pedir Langfuse.
