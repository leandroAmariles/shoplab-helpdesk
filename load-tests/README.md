# Pruebas de carga del chat (LAB-97)

Carga `POST /api/chat` con [k6](https://k6.io), guarda cada corrida y evalúa los cuatro SLOs de
[`docs/capacidad-chat.md`](../docs/capacidad-chat.md). No corre en CI.

> **Antes de lanzarla:** la carga la atiende Ollama en tu máquina (CPU/GPU y RAM) durante varios minutos. Los perfiles
> `smoke`, `baseline` y `ramp` no guardan conversaciones; `multi-turn` sí, y las borra al terminar.

## Uso

Necesita el entorno arriba y sembrado (`make up && make seed`), Docker y Python 3.

```bash
make load-test LOAD_PROFILE=smoke        # 5 turnos, 1 VU: comprueba contrato y métricas (unos 3 min con las esperas)
make load-test                           # baseline: 2 VUs, 5 min
make load-test LOAD_PROFILE=ramp         # 1 → 2 → 4 → 6 VUs, 2 min por escalón (MAX_VUS)
make load-test LOAD_PROFILE=multi-turn   # 2 VUs, conversaciones de 3 turnos, 5 min
```

Cada corrida deja `results/runs/<AAAAMMDD-HHMMSS>-<perfil>/` (ignorada en git) con `summary.json`, `k6-raw-summary.json`,
`report.md` y, en `multi-turn`, `conversation-ids.txt`. Las corridas que respaldan la documentación se copian sin ese
archivo a `results/reference/<AAAA-MM-DD>-<perfil>/`.

## Variables

| Variable | Por defecto | Qué hace |
| --- | --- | --- |
| `LOAD_PROFILE` | `baseline` | `smoke`, `baseline`, `ramp` o `multi-turn` |
| `LOAD_TARGET` | `cluster` | `cluster` (`http://shoplab.localtest.me:8080`) o `compose` (`http://localhost:8080`) |
| `CHAT_BASE_URL` | según `LOAD_TARGET` | Solo `localhost`, `127.0.0.1`, `shoplab.localtest.me` o `host.docker.internal` |
| `ALLOW_REMOTE_TARGET` | `0` | `1` permite otro host y fuerza `LOAD_CLEANUP=0` |
| `PROMETHEUS_URL` | `http://localhost:9090` | De donde sale el coste |
| `PROM_SCRAPE_WAIT_SECONDS` | `65` cluster, `35` compose | Espera antes de cada foto del gasto |
| `K6_IMAGE` | `grafana/k6:1.1.0` | Versión fija, nunca `:latest` |
| `K6_RUNNER` | `auto` | `docker`, `local` o `auto` (Docker si responde; si no, el `k6` del PATH) |
| `LOAD_CLEANUP` | `1` | Borra las conversaciones de `multi-turn` |
| `K6_MAX_CONVERSATIONS` | `500` | Tamaño del pool de UUID de `multi-turn` |
| `MAX_VUS` | `6` | Último escalón de `ramp` |
| `BASELINE_VUS`, `BASELINE_DURATION` | `2`, `5m` | Perfil `baseline` |
| `MULTI_TURN_DURATION` | `5m` | Perfil `multi-turn` |
| `INFRA_DIR` | `../shoplab-infra` | Solo para leer la versión desplegada de `chat-service` |

## Qué hace el script

1. Valida el destino y, en `multi-turn`, genera los UUID y comprueba que puede limpiar.
2. Comprueba que `gateway`, `chat-service` y `litellm` están `UP` en Prometheus (`cluster`) o que responde
   `/actuator/health` (`compose`) y hace un turno de calentamiento que debe traer fuentes, tokens y `done`.
   Si el calentamiento falla (por ejemplo, un `504` con el modelo sin cargar), repite pasado un minuto.
3. Lee el gasto de las claves `chat-*`, ejecuta k6, vuelve a leerlo y escribe el informe.

k6 solo corta la prueba por dos motivos: un `429` de presupuesto (`SLHD_CHAT_00007`) o demasiados errores (25 % tras
60 s; 50 % tras 90 s en `ramp`). En ese caso el script sale con código 99, marca `aborted: true` y limpia igualmente.
`Ctrl-C` detiene k6, escribe el informe y limpia (código 130). Con `K6_RUNNER=local` en Windows, un `kill` termina k6
sin que escriba sus cifras.

El coste es el **delta del gasto de referencia** de las claves `chat-*`: incluye cualquier otro tráfico de chat que haya
a la vez y no es dinero real.

Si la limpieza fallase: `bash load-tests/scripts/cleanup-load-turns.sh load-tests/results/runs/<run-id>/conversation-ids.txt`
(PostgreSQL del compose, base `chat`; solo borra esos UUID).

## Compose y Linux

- `LOAD_TARGET=compose`: `make up-all` no levanta Prometheus; para medir coste usa `COMPOSE_PROFILES=observability make up-all`.
  En compose no hay reglas de alerta ni Alertmanager.
- Linux sin Docker Desktop: los túneles del clúster escuchan en `127.0.0.1`, así que el contenedor usa la red del host
  (automático) o se puede usar `K6_RUNNER=local`.
