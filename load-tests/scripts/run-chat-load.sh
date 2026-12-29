#!/usr/bin/env bash
# Prueba de carga del chat (LAB-97): comprueba el destino, ejecuta k6, mide el coste de referencia en Prometheus, evalua
# los cuatro SLOs y limpia las conversaciones de la corrida. Se usa con `make load-test`; variables en load-tests/README.md.
set -euo pipefail

LOAD_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_DIR="$(cd "$LOAD_DIR/.." && pwd)"

export LOAD_PROFILE="${LOAD_PROFILE:-baseline}"
export LOAD_TARGET="${LOAD_TARGET:-cluster}"
export PROMETHEUS_URL="${PROMETHEUS_URL:-http://localhost:9090}"
export INFRA_DIR="${INFRA_DIR:-$REPO_DIR/../shoplab-infra}"
export MAX_VUS="${MAX_VUS:-6}"
export BASELINE_VUS="${BASELINE_VUS:-2}"
export BASELINE_DURATION="${BASELINE_DURATION:-5m}"
export MULTI_TURN_DURATION="${MULTI_TURN_DURATION:-5m}"
ALLOW_REMOTE_TARGET="${ALLOW_REMOTE_TARGET:-0}"
K6_IMAGE="${K6_IMAGE:-grafana/k6:1.1.0}"
K6_RUNNER="${K6_RUNNER:-auto}"
LOAD_CLEANUP="${LOAD_CLEANUP:-1}"
K6_MAX_CONVERSATIONS="${K6_MAX_CONVERSATIONS:-500}"
# Lo que Prometheus tarda en recoger: dos intervalos (30 s en el cluster, 15 s en compose) y 5 s de margen.
case "$LOAD_TARGET" in
  cluster) default_url="http://shoplab.localtest.me:8080"; default_wait=65 ;;
  compose) default_url="http://localhost:8080"; default_wait=35 ;;
  *) echo "LOAD_TARGET debe ser cluster o compose: $LOAD_TARGET" >&2; exit 2 ;;
esac
export CHAT_BASE_URL="${CHAT_BASE_URL:-$default_url}"
export PROM_SCRAPE_WAIT_SECONDS="${PROM_SCRAPE_WAIT_SECONDS:-$default_wait}"

die() { echo "load-test: $*" >&2; exit 1; }
log() { echo "==> $*"; }
# Ruta que entiende un programa nativo (k6, docker) tambien desde Git Bash.
native() { if command -v cygpath >/dev/null 2>&1; then cygpath -m "$1"; else printf '%s' "$1"; fi; }

PYTHON="$(command -v python3 || command -v python || true)"
[ -n "$PYTHON" ] || die "falta python3 o python"
summarize() { PYTHONUTF8=1 "$PYTHON" "$(native "$LOAD_DIR/scripts/summarize.py")" "$@"; }

case "$LOAD_PROFILE" in
  smoke | baseline | ramp | multi-turn) ;;
  *) die "LOAD_PROFILE debe ser smoke, baseline, ramp o multi-turn: $LOAD_PROFILE" ;;
esac

# ---- 1. Destino, carpeta de la corrida y trampa de limpieza ----------------------------------------------------------

host="$("$PYTHON" -c 'import sys, urllib.parse; print(urllib.parse.urlsplit(sys.argv[1]).hostname or "")' \
  "$CHAT_BASE_URL" | tr -d '\r')"
case "$host" in
  localhost | 127.0.0.1 | shoplab.localtest.me | host.docker.internal) ;;
  *)
    [ "$ALLOW_REMOTE_TARGET" = "1" ] \
      || die "$CHAT_BASE_URL no esta en la lista local permitida (ALLOW_REMOTE_TARGET=1 para forzarlo)"
    ;;
esac
if [ "$ALLOW_REMOTE_TARGET" = "1" ] && [ "$LOAD_CLEANUP" = "1" ]; then
  echo "AVISO: ALLOW_REMOTE_TARGET=1 fuerza LOAD_CLEANUP=0 (no se borra nada del PostgreSQL local)" >&2
  LOAD_CLEANUP=0
fi

if [ "$K6_RUNNER" = "auto" ]; then
  # La imagen fija es lo reproducible; el k6 nativo solo si no hay Docker.
  if docker info >/dev/null 2>&1; then K6_RUNNER=docker; else K6_RUNNER=local; fi
fi
case "$K6_RUNNER" in
  docker) export K6_VERSION_USED="$K6_IMAGE" ;;
  local)
    command -v k6 >/dev/null 2>&1 || die "K6_RUNNER=local y no hay k6 en el PATH"
    export K6_VERSION_USED="local $(k6 version | head -n 1 | tr -d '\r')"
    ;;
  *) die "K6_RUNNER debe ser docker, local o auto: $K6_RUNNER" ;;
esac
case "$K6_IMAGE" in *:latest) die "K6_IMAGE debe llevar una version fija, no :latest" ;; esac

export RUN_ID="$(date -u +%Y%m%d-%H%M%S)-$LOAD_PROFILE"
RUN_DIR="$LOAD_DIR/results/runs/$RUN_ID"
mkdir -p "$RUN_DIR"
WORK="$(mktemp -d)"
CONTAINER="k6-$RUN_ID"
IDS="$RUN_DIR/conversation-ids.txt"
CLEANUP_PENDING=0
export CLEANUP_APPLIED=0 INTERRUPTED=0 K6_EXIT=0

cleanup_conversations() {
  [ "$CLEANUP_PENDING" = "1" ] || return 0
  # Un k6 que siguiera vivo escribiria turnos despues del borrado.
  [ "$K6_RUNNER" != "docker" ] || docker rm -f "$CONTAINER" >/dev/null 2>&1 || true
  if bash "$LOAD_DIR/scripts/cleanup-load-turns.sh" "$IDS"; then
    CLEANUP_PENDING=0
    CLEANUP_APPLIED=1
  else
    echo "ERROR: no se limpiaron los turnos; repite: bash load-tests/scripts/cleanup-load-turns.sh '$IDS'" >&2
    return 1
  fi
}
on_exit() {
  status=$?
  cleanup_conversations || status=1
  rm -rf "$WORK"
  exit "$status"
}
trap on_exit EXIT
K6_PID=""
on_signal() {
  INTERRUPTED=1
  # k6 corre en segundo plano para poder pararlo aqui; con SIGINT/SIGTERM todavia escribe su resumen.
  [ -n "$K6_PID" ] || return 0
  if [ "$K6_RUNNER" = "docker" ]; then
    docker kill --signal=INT "$CONTAINER" >/dev/null 2>&1 || true
  else
    kill -TERM "$K6_PID" 2>/dev/null || true
  fi
}
trap on_signal INT TERM
# Espera al k6 lanzado en segundo plano; una senal interrumpe `wait` antes de que k6 termine.
wait_k6() {
  K6_PID=$!
  wait "$K6_PID" || K6_EXIT=$?
  while kill -0 "$K6_PID" 2>/dev/null; do
    K6_EXIT=0
    wait "$K6_PID" || K6_EXIT=$?
  done
  K6_PID=""
}
stop_if_interrupted() { [ "$INTERRUPTED" = "0" ] || exit 130; }

if [ "$LOAD_PROFILE" = "multi-turn" ]; then
  "$PYTHON" -c 'import sys, uuid
sys.stdout.buffer.write("".join(f"{uuid.uuid4()}\n" for _ in range(int(sys.argv[1]))).encode())' \
    "$K6_MAX_CONVERSATIONS" > "$IDS"
  if [ "$LOAD_CLEANUP" = "1" ]; then
    docker compose -f "$REPO_DIR/infra/docker-compose.yml" exec -T postgres psql -U chat -d chat -tAc 'SELECT 1' \
      >/dev/null || die "no se llega al PostgreSQL local: sin limpieza no se lanza multi-turn (LOAD_CLEANUP=0 para omitirla)"
    CLEANUP_PENDING=1
  fi
fi

# ---- 2. Comprobaciones previas y calentamiento ------------------------------------------------------------------------

PROMETHEUS_OK=1
curl -fsS --max-time 10 "$PROMETHEUS_URL/-/healthy" >/dev/null 2>&1 || PROMETHEUS_OK=0
if [ "$LOAD_TARGET" = "cluster" ]; then
  [ "$PROMETHEUS_OK" = "1" ] || die "Prometheus no responde en $PROMETHEUS_URL (make up y sus tuneles)"
  summarize targets "$PROMETHEUS_URL" || die "el cluster no esta listo"
else
  curl -fsS --max-time 10 "$CHAT_BASE_URL/actuator/health" >/dev/null \
    || die "el gateway no responde en $CHAT_BASE_URL/actuator/health (make up-all)"
  [ "$PROMETHEUS_OK" = "1" ] || echo "AVISO: sin Prometheus no hay coste (COMPOSE_PROFILES=observability make up-all)" >&2
fi

log "Turno de calentamiento (debe responder con fuentes: datos sembrados y modelo cargado)"
"$PYTHON" -c 'import json, sys
prompts = json.load(open(sys.argv[1], encoding="utf-8"))["singleTurn"]
message = next(p["message"] for p in prompts if p["category"] == "policy")
sys.stdout.buffer.write(json.dumps({"message": message}, ensure_ascii=False).encode())' \
  "$(native "$LOAD_DIR/k6/prompts.json")" > "$WORK/warmup.json"
http_code="$(curl -sS -N --max-time 65 -o "$WORK/warmup.sse" -w '%{http_code}' \
  -H 'Content-Type: application/json' -H 'Accept: text/event-stream' \
  --data-binary "@$(native "$WORK/warmup.json")" "$CHAT_BASE_URL/api/chat")" \
  || die "el calentamiento fallo: no hay respuesta completa de $CHAT_BASE_URL/api/chat en 65 s"
[ "$http_code" = "200" ] || die "el calentamiento respondio HTTP $http_code"
for event in sources token done; do
  grep -Eq "^event: ?$event" "$WORK/warmup.sse" \
    || die "el calentamiento no recibio 'event: $event' (falta make seed, o Ollama no responde)"
done
stop_if_interrupted

# ---- 3. Foto inicial de Prometheus ------------------------------------------------------------------------------------

export SNAPSHOT_BEFORE="" SNAPSHOT_AFTER=""
if [ "$PROMETHEUS_OK" = "1" ]; then
  log "Espera de $PROM_SCRAPE_WAIT_SECONDS s para que Prometheus recoja el calentamiento"
  sleep "$PROM_SCRAPE_WAIT_SECONDS"
  stop_if_interrupted
  summarize snapshot "$PROMETHEUS_URL" > "$WORK/before.json" || die "no se pudo leer el gasto en Prometheus"
  export SNAPSHOT_BEFORE="$(native "$WORK/before.json")"
fi
started_at=$SECONDS

# ---- 4. k6 ------------------------------------------------------------------------------------------------------------

K6_ARGS=(run)
log "k6 $LOAD_PROFILE contra $CHAT_BASE_URL (resultados en load-tests/results/runs/$RUN_ID)"
if [ "$K6_RUNNER" = "docker" ]; then
  base_url="$CHAT_BASE_URL"
  docker_args=(run --rm --name "$CONTAINER")
  if [ "$(uname -s)" = "Linux" ] && ! docker info --format '{{.OperatingSystem}}' | grep -q 'Docker Desktop'; then
    # En Linux nativo los tuneles escuchan en 127.0.0.1: solo se alcanzan desde la red del host.
    docker_args+=(--network host --user "$(id -u):$(id -g)")
  else
    docker_args+=(--add-host=host.docker.internal:host-gateway)
    [ "$LOAD_TARGET" != "cluster" ] || docker_args+=(--add-host=shoplab.localtest.me:host-gateway)
    base_url="$(printf '%s' "$base_url" | sed -E 's#^(https?://)(localhost|127\.0\.0\.1)([:/]|$)#\1host.docker.internal\3#')"
  fi
  docker_args+=(-v "$(native "$LOAD_DIR/k6"):/scripts:ro" -v "$(native "$RUN_DIR"):/results")
  [ "$LOAD_PROFILE" != "multi-turn" ] || docker_args+=(-v "$(native "$IDS"):/run/conversation-ids.txt:ro")
  docker_args+=(-e "BASE_URL=$base_url" -e RESULTS_DIR=/results -e CONVERSATION_IDS_FILE=/run/conversation-ids.txt)
  for name in LOAD_PROFILE RUN_ID MAX_VUS BASELINE_VUS BASELINE_DURATION MULTI_TURN_DURATION; do
    docker_args+=(-e "$name=${!name}")
  done
  [ "$LOAD_PROFILE" != "ramp" ] || K6_ARGS+=(--out json=/results/k6-points.json)
  # MSYS_NO_PATHCONV: Git Bash no debe reescribir las rutas de dentro del contenedor.
  MSYS_NO_PATHCONV=1 docker "${docker_args[@]}" "$K6_IMAGE" "${K6_ARGS[@]}" /scripts/chat-load.js &
  wait_k6
else
  [ "$LOAD_PROFILE" != "ramp" ] || K6_ARGS+=(--out "json=$(native "$RUN_DIR")/k6-points.json")
  BASE_URL="$CHAT_BASE_URL" RESULTS_DIR="$(native "$RUN_DIR")" CONVERSATION_IDS_FILE="$(native "$IDS")" \
    k6 "${K6_ARGS[@]}" "$(native "$LOAD_DIR/k6/chat-load.js")" &
  wait_k6
fi
[ "$K6_EXIT" = "0" ] || echo "AVISO: k6 termino con codigo $K6_EXIT" >&2

# ---- 5 y 6. Foto final, limpieza e informe ----------------------------------------------------------------------------

if [ -n "$SNAPSHOT_BEFORE" ]; then
  log "Espera de $PROM_SCRAPE_WAIT_SECONDS s para que Prometheus recoja los ultimos turnos"
  sleep "$PROM_SCRAPE_WAIT_SECONDS" || true
  window=$((SECONDS - started_at + 60))
  if summarize snapshot "$PROMETHEUS_URL" "$window" > "$WORK/after.json"; then
    export SNAPSHOT_AFTER="$(native "$WORK/after.json")"
  fi
fi
cleanup_failed=0
cleanup_conversations || cleanup_failed=1
summarize report "$(native "$RUN_DIR")"
log "Informe: load-tests/results/runs/$RUN_ID/report.md"
[ "$cleanup_failed" = "0" ] || exit 1
[ "$INTERRUPTED" = "0" ] || exit 130
exit "$K6_EXIT"
