#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
export VIDUR_ENV="${VIDUR_ENV:-dev}"
cd "$PROJECT_DIR"

args=(companion.web:app --port 8443 --no-access-log)
case "$VIDUR_ENV" in
  dev) args+=(--host 127.0.0.1) ;;
  prod)
    shopt -s nullglob
    certificates=()
    for candidate in "$PROJECT_DIR"/certs/*.pem; do
      [[ "$candidate" == *-key.pem || "$candidate" == */rootCA.pem ]] && continue
      certificates+=("$candidate")
    done
    if [[ ${#certificates[@]} -ne 1 ]]; then
      echo "Production needs one mkcert certificate and its matching key in $PROJECT_DIR/certs." >&2
      exit 1
    fi
    certificate="${certificates[0]}"
    key="${certificate%.pem}-key.pem"
    if [[ ! -f "$key" ]]; then
      echo "Missing certificate key: $key" >&2
      exit 1
    fi
    args+=(--host 0.0.0.0 --ssl-certfile "$certificate" --ssl-keyfile "$key")
    ;;
  *) echo "VIDUR_ENV must be dev or prod." >&2; exit 1 ;;
esac

mkdir -p "$PROJECT_DIR/data"
PID_FILE="$PROJECT_DIR/data/server.pid"
if [[ -f "$PID_FILE" ]]; then
  previous_pid="$(cat "$PID_FILE")"
  if [[ "$previous_pid" =~ ^[0-9]+$ ]] && kill -0 "$previous_pid" 2>/dev/null; then
    echo "Vidur is already running (PID $previous_pid)." >&2
    exit 1
  fi
fi

server_pid=""
cleanup() {
  trap - EXIT INT TERM
  if [[ -n "$server_pid" ]]; then
    kill "$server_pid" 2>/dev/null || true
    wait "$server_pid" 2>/dev/null || true
  fi
  if [[ -f "$PID_FILE" && "$(cat "$PID_FILE")" == "$$" ]]; then
    rm -f "$PID_FILE"
  fi
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
echo "$$" > "$PID_FILE"
echo "$VIDUR_ENV" > "$PROJECT_DIR/data/server.env"
"$PROJECT_DIR/.venv/bin/python" -m uvicorn "${args[@]}" &
server_pid=$!
wait "$server_pid"
