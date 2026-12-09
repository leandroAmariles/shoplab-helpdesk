# Validación: LAB-149

Estado: **parcial**. Aplicado y medido en dev el 2026-12-09; falta el ciclo con la rama principal (T009) y `promtool` en la CI (T008).

| Criterio | Antes | Después | Estado |
|---|---|---|---|
| FR-001 / SC-002: alertas disparadas en un entorno sano | `KubeProxyDown`, `KubeControllerManagerDown`, `KubeSchedulerDown` + `Watchdog` | solo `Watchdog` | ✅ |
| FR-002: solo se desactivan los tres | — | `KubeletDown`, `KubeAPIDown`, `ServiceDown` y 150 reglas de alerta cargadas; targets 18 de 18 `up` | ✅ |
| Reglas hermanas (render del chart) | 155 reglas de alerta | 149: solo las 6 de los tres componentes; sin reglas de grabación ni paneles de esos jobs | ✅ |
| FR-003: decisión documentada | — | `docs/observability.md`, apartado «Componentes del plano de control que no se vigilan» | ✅ |
| US1 escenario 2: `ServiceDown` sigue disparándose | — | la regla está cargada y no se tocó; su prueba (`promtool`) corre en la CI | ⏳ T008 |
| FR-004 / SC-001: sobrevive a `make down` + `make up`, 30 min | — | pendiente (T009) | ⏳ |

## Notas

- Se aplicó con `helm upgrade --reuse-values` de los tres valores nuevos, equivalente a lo que hará `terraform apply`.
- `terraform test`: 20 casos; el nuevo fallaba antes del cambio. `make fmt-check`, `tf-test`, `validate` y `pins` pasan.
- No se pudo parar un servicio de la tienda en vivo para ver `ServiceDown`: Argo CD (`selfHeal`) restauraría las réplicas.
- La afirmación sobre `kind` (componentes escuchando en `127.0.0.1`) es del comportamiento por defecto de kubeadm; no se probó en un
  clúster `kind`.
