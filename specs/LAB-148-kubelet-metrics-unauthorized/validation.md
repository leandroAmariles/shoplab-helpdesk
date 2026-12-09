# Validación: LAB-148

Estado: **parcial**. La corrección se aplicó y midió en dev el 2026-12-09; faltan los ciclos con la rama principal (T008, T009).

| Criterio | Antes | Después | Estado |
|---|---|---|---|
| SC-001: targets caídos de `kubelet` y `apiserver` | 4 de 4 (401) | 0 de 4 | ✅ |
| SC-002: pods de `shoplab-dev` con métrica de memoria | 0 (consulta vacía) | 15 de 15 en ejecución | ✅ |
| Alertas citadas (`KubeAPIInstanceUnreachable`, `TargetDown`, `KubeletDown`, `KubeletInstanceUnreachable`) | disparadas | resueltas a los ~3 min del cambio | ✅ |
| FR-003: sin silenciar ni desactivar la recogida | — | los 4 targets siguen recogidos; sin silencios | ✅ |
| FR-005: permisos | lectura de métricas | iguales (sin ClusterRole nuevo) | ✅ |
| Targets totales | 14 de 18 `up` | 18 de 18 `up` | ✅ |
| SC-003: 30 min después de `make down` + `make up` | — | pendiente (T008) | ⏳ |
| US2 escenario 2: clúster nuevo sin pasos manuales | — | pendiente (T009) | ⏳ |

## Notas

- El cambio en dev se aplicó con `helm upgrade --reuse-values` de los dos valores nuevos, equivalente a lo que hará
  `terraform apply` con el módulo. Los ciclos pendientes se hacen con la rama principal ya fusionada, para comprobar que
  Terraform deja el mismo resultado.
- `make tf-test`, `make fmt-check`, `make validate` y `make pins` pasan en el worktree. `terraform test`: 19 casos, el nuevo
  fallaba antes del cambio.
- Siguen disparadas `KubeProxyDown`, `KubeControllerManagerDown` y `KubeSchedulerDown`: son de LAB-150.
