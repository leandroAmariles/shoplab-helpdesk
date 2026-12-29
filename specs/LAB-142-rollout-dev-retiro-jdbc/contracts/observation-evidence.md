# Contrato: evidencia de observación

Solo lectura: `kubectl get|describe|logs|port-forward` y la API de Prometheus. **Nunca** `delete`, `rollout restart`,
`edit`, `patch`, `scale` ni `exec`. No se leen `Secret`.

## Archivos

```text
evidence/
├── baseline/<servicio>/            # captura en jdbc
├── rollback-drill.md
├── session-NN/session.md           # inicio, fin, horas, versiones, operaciones, hallazgos
├── session-NN/<servicio>/capture-HHMM/{alerts.json,metrics.json,pods.txt,log.txt}
├── verdict.md                      # una fila por servicio
└── gate-b.md
```

`log.txt` se revisa antes de versionarlo: sin claves, tokens, contraseñas ni texto de preguntas o datos personales. Si
es muy grande se guardan las líneas `WARN`/`ERROR`, la de `Persistence mode` y las de migración, y el recuento total.

## Captura (por servicio, `$S`; `$W` = horas desde la captura anterior, máximo 6h)

```bash
export KUBECONFIG=../shoplab-infra/terraform/envs/dev/kubeconfig.yaml
P=http://localhost:9090/api/v1/query
kubectl -n shoplab-dev get pods -l app.kubernetes.io/name=$S -o wide        # pods.txt
kubectl -n shoplab-dev logs deploy/$S --since=$W --timestamps               # log.txt
curl -s http://localhost:9090/api/v1/alerts                                 # alerts.json
curl -s $P --data-urlencode "query=<consulta>"                              # metrics.json
```

| Criterio | Consulta o búsqueda | Cumple si |
| --- | --- | --- |
| Modo efectivo | `Persistence mode:` en el registro de arranque | dice `r2dbc` (en línea base, `jdbc`) |
| Sin migraciones | `migration(s) applied` en el arranque | 0 aplicadas |
| Alertas | `ALERTS{alertstate="firing"}` en la ventana (`max_over_time(...[$W])`) | solo `Watchdog` y las de la línea base |
| Errores nuevos | líneas `ERROR`, agrupadas por logger y excepción | ningún grupo ausente en la línea base |
| Reinicios | `increase(kube_pod_container_status_restarts_total{namespace="shoplab-dev",container="$S"}[$W])` | 0 |
| Disponibilidad | `min_over_time(kube_deployment_status_replicas_available{namespace="shoplab-dev",deployment="$S"}[$W])` | 1, salvo el despliegue inicial |
| 5xx | `sum(increase(http_server_requests_seconds_count{application="$S",outcome="SERVER_ERROR"}[$W]))` | no supera la línea base |
| Pool | `max_over_time(r2dbc_pool_pending_connections{application="$S"}[$W])` | 0 sostenido (un pico aislado se anota) |
| Latencia | p95 de `http_server_requests_seconds_bucket{application="$S"}` | informativo, no bloquea |

Las consultas exactas se confirman contra el Prometheus real al tomar la línea base; si una serie no existe, se anota
y se corrige este contrato antes de la primera activación.

## Operaciones que la ventana debe ejercitar

| Servicio | Operaciones |
| --- | --- |
| `eval-service` | `GET /api/eval/history/runs`, `GET /api/eval/history/runs/{runId}`, `GET /api/eval/history/compare`, `POST /api/eval/runs` (guardar, con token), `GET /api/eval/runs/{runId}` |
| `catalog-service` | `GET /api/catalog/categories`, `GET /api/catalog/products` (con y sin filtros), `GET /api/catalog/products/{id}`, `GET …/{id}/stock`, herramientas MCP `search_products` y `get_product_details` |
| `chat-service` | `POST /api/chat` en una conversación de varios turnos (lee y escribe memoria), `PUT /api/chat/feedback/{turnId}`, `GET /api/chat/feedback`, `POST /api/chat/feedback/{turnId}/promote` |
| `retrieval-service` | `POST /api/documents` (subida y reemplazo, con candado de indexado), `GET /api/documents`, `GET /api/knowledge/search` en modo vectorial e híbrido, `GET /api/knowledge/products/search`, `POST /api/knowledge/catalog/sync` y su `status`, indexado al arrancar |

Los datos de prueba son del corpus del repositorio o marcadores evidentes. El token de `POST /api/eval/runs` lo pone el
usuario en una variable de entorno; no se escribe en la evidencia. Cada sesión ejercita lo que pueda; la puerta exige
el total acumulado, con cada operación respondiendo sin 5xx.
