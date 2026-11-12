#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
PROJECT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
REPO_DIR="$(cd -- "$PROJECT_DIR/.." && pwd)"
PID_FILE="$PROJECT_DIR/data/server.pid"

cd "$REPO_DIR"
git pull --ff-only
"$PROJECT_DIR/.venv/bin/python" -m pip install -r "$PROJECT_DIR/requirements.txt"

# launchd owns the server after Phase 4. Restart that job rather than racing
# its KeepAlive policy with a second manually launched process.
SERVICE="gui/$(id -u)/com.vidur.server"
if [[ "$(uname -s)" == Darwin ]] && launchctl print "$SERVICE" >/dev/null 2>&1; then
  launchctl kickstart -k "$SERVICE"
  echo "Restarted the managed Vidur service."
  exit 0
fi

if [[ -f "$PID_FILE" ]]; then
  server_pid="$(cat "$PID_FILE")"
  if [[ "$server_pid" =~ ^[0-9]+$ ]] && kill -0 "$server_pid" 2>/dev/null; then
    kill "$server_pid"
    for _ in {1..20}; do
      kill -0 "$server_pid" 2>/dev/null || break
      sleep 0.25
    done

    if [[ -x "$SCRIPT_DIR/run.sh" ]]; then
      mkdir -p "$PROJECT_DIR/data"
      server_env="$(cat "$PROJECT_DIR/data/server.env" 2>/dev/null || echo prod)"
      [[ "$server_env" == dev || "$server_env" == prod ]] || server_env=prod
      VIDUR_ENV="$server_env" nohup "$SCRIPT_DIR/run.sh" >> "$PROJECT_DIR/data/server.log" 2>&1 &
      echo "$!" > "$PID_FILE"
    else
      rm -f "$PID_FILE"
    fi
  else
    rm -f "$PID_FILE"
  fi
fi
