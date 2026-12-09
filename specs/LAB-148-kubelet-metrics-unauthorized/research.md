# Investigación: 401 de kubelet y apiserver (LAB-148)

## Causa (FR-001)

Medido en dev el 2026-12-09, con los 4 targets caídos (`apiserver` y 3 de `kubelet`, todos `401 Unauthorized`):

| Prueba contra `GET /metrics` del apiserver | Resultado |
|---|---|
| Token del Secret `kube-prometheus-stack-prometheus-token` (el que usa Prometheus) | 401 |
| Token de un Secret legado nuevo, creado para probar, de la misma cuenta de servicio | 401 |
| Token temporal (`kubectl create token`) | 200 |
| Token proyectado del propio pod de Prometheus | 200 |

- Los dos tokens que fallan están firmados con la clave por defecto de k3s (`kid` distinto del de los que funcionan). Los que
  funcionan, con la clave que Floci pasa al apiserver (`--service-account-signing-key-file` y `--service-account-key-file`).
- Floci arranca k3s con su propia clave de cuentas de servicio. El apiserver solo verifica con esa; el
  kube-controller-manager sigue firmando los tokens legados (los Secret `kubernetes.io/service-account-token`) con la clave
  por defecto de k3s. Esos tokens no se pueden verificar, así que **es sistemático**: pasa en cada clúster, no es un token
  caducado ni algo de reanudar.
- El chart `kube-prometheus-stack` 92.x configura `kubelet`, `apiserver` y el resto de ServiceMonitor del plano de control con
  ese Secret legado (`prometheus.serviceAccount.createTokenSecret: true` por defecto). El 401 del kubelet es el mismo: el kubelet
  valida el token con el apiserver (TokenReview) y este no lo reconoce.
- `kubectl top` sí funciona porque no usa estos tokens.

No es un defecto de Floci que haya que esquivar: la clave propia es intencionada (identidad tipo EKS); lo que falla es que el
chart dependa de un token legado.

## Decisión

Usar la **scrape class del chart** (`prometheus.controlPlaneScrapeClass.enabled: true`), que autentica con el token proyectado
del pod de Prometheus (`credentialsFile: /var/run/secrets/kubernetes.io/serviceaccount/token`), que el kubelet rota y el
apiserver verifica. Y `prometheus.serviceAccount.createTokenSecret: false`, porque el chart lo permite una vez todos los
ServiceMonitor usan la scrape class y así no queda un token que no sirve.

Alternativas descartadas:
- **Desactivar la autenticación del kubelet o saltar la verificación**: prohibido por FR-005.
- **Cambiar los argumentos de k3s para que el apiserver acepte también la clave por defecto**: es configuración de Floci, que no
  es de este repositorio, y ensancha la confianza del apiserver.
- **Silenciar las alertas o desactivar los targets**: prohibido por FR-003.
- **Crear a mano un token** (`kubectl create token`): caduca y no sobrevive a `make down` + `make up`.

## Permisos (FR-005)

El ClusterRole de Prometheus no cambia: lectura (`get/list/watch`) de nodos, `nodes/metrics`, servicios, endpoints, pods,
endpointslices e ingresses, y `get` sobre `/metrics` y `/metrics/cadvisor`. No se concede nada nuevo.

## Fuera de este bug

`KubeProxyDown`, `KubeControllerManagerDown` y `KubeSchedulerDown` siguen disparadas: k3s no expone esos componentes como
targets. Se tratan en LAB-150.
