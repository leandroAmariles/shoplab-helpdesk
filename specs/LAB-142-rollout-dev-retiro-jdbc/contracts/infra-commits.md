# Contrato: commits de `dev` en `shoplab-infra`

Cada cambio va en su propio PR, con squash: queda **un commit** en `main`. Archivo:
`shoplab-infra/apps/<servicio>/base/kustomization.yaml`. Argo CD sincroniza solo (unos 3 minutos) y el `ConfigMap`
con hash reinicia únicamente ese servicio.

| Cambio | Diff | Título |
| --- | --- | --- |
| Activar | `SHOPLAB_PERSISTENCE_MODE=jdbc` → `r2dbc` y su comentario | `chore(<svc>): [LAB-142] activate r2dbc in dev` |
| Vuelta atrás | `r2dbc` → `jdbc` | `chore(<svc>): [LAB-142] roll back dev to jdbc` |
| Retirar (Fase B) | se borra la línea y su comentario; `R2DBC_URL` y `POSTGRES_URL` se quedan | `chore(<svc>): [LAB-142] drop the persistence mode` |

Reglas: un solo servicio por commit, sin cambios de imagen ni de esquema; `make kustomize policies` en verde; nunca se
tocan las líneas `images:` (son del bot de despliegue).

Comprobación tras fusionar (solo lectura):

```bash
kubectl -n argocd get applications
kubectl -n shoplab-dev get pods -l app.kubernetes.io/name=<servicio>
kubectl -n shoplab-dev logs deploy/<servicio> | grep -E "Persistence mode|migration"
```
