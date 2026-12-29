#!/usr/bin/env bash
# Borra de chat.conversation_turn (PostgreSQL local) SOLO las conversaciones de una corrida multi-turn (LAB-97).
# Uso: cleanup-load-turns.sh <run-dir>/conversation-ids.txt
# Las filas de chat.feedback caen en cascada (V3__answer_feedback.sql). Si el archivo falta, esta vacio o tiene una
# linea que no es un UUID canonico en minusculas, no se borra nada.
set -euo pipefail

FILE="${1:-}"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
UUID='^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'

die() { echo "cleanup-load-turns: $*" >&2; exit 1; }

[ -n "$FILE" ] || die "uso: cleanup-load-turns.sh <conversation-ids.txt>"
[ -s "$FILE" ] || die "no existe o esta vacio: $FILE"

ids=""
count=0
while IFS= read -r line || [ -n "$line" ]; do
  line="${line%$'\r'}"
  [ -n "$line" ] || continue
  [[ "$line" =~ $UUID ]] || die "linea que no es un UUID canonico en $FILE: no se borra nada"
  ids="${ids:+$ids,}$line"
  count=$((count + 1))
done < "$FILE"
[ "$count" -gt 0 ] || die "no hay ningun UUID en $FILE"

echo "cleanup-load-turns: borrando los turnos de $count conversaciones de carga"
# La SQL entra por la entrada estandar: cientos de UUID no caben comodos en la linea de comandos.
printf "DELETE FROM chat.conversation_turn WHERE conversation_id = ANY('{%s}'::uuid[]);\n" "$ids" \
  | docker compose -f "$REPO_DIR/infra/docker-compose.yml" exec -T postgres \
    psql -U chat -d chat -v ON_ERROR_STOP=1
