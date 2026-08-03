#!/usr/bin/env bash

set -euo pipefail

if [[ $# -lt 4 ]]; then
  echo "Usage: $0 <start|stop|status|logs> <service> <pid_file> <log_file> [command...]" >&2
  exit 1
fi

ACTION="$1"
SERVICE="$2"
PID_FILE="$3"
LOG_FILE="$4"
shift 4

ensure_parent_dirs() {
  mkdir -p "$(dirname "$PID_FILE")" "$(dirname "$LOG_FILE")"
}

is_running() {
  if [[ ! -f "$PID_FILE" ]]; then
    return 1
  fi

  local pid
  pid="$(cat "$PID_FILE")"

  if [[ -z "$pid" ]]; then
    return 1
  fi

  kill -0 "$pid" 2>/dev/null
}

start_service() {
  ensure_parent_dirs

  if is_running; then
    echo "$SERVICE is already running with PID $(cat "$PID_FILE")."
    return 0
  fi

  rm -f "$PID_FILE"
  : > "$LOG_FILE"

  nohup "$@" >>"$LOG_FILE" 2>&1 < /dev/null &
  local pid=$!
  echo "$pid" > "$PID_FILE"

  sleep 1

  if kill -0 "$pid" 2>/dev/null; then
    echo "$SERVICE started with PID $pid. Logs: $LOG_FILE"
    return 0
  fi

  echo "$SERVICE failed to start. Check $LOG_FILE" >&2
  rm -f "$PID_FILE"
  return 1
}

stop_service() {
  if ! is_running; then
    rm -f "$PID_FILE"
    echo "$SERVICE is not running."
    return 0
  fi

  local pid
  pid="$(cat "$PID_FILE")"
  kill "$pid"

  for _ in {1..20}; do
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PID_FILE"
      echo "$SERVICE stopped."
      return 0
    fi
    sleep 0.5
  done

  kill -9 "$pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  echo "$SERVICE force stopped."
}

service_status() {
  if is_running; then
    echo "$SERVICE is running with PID $(cat "$PID_FILE")."
    return 0
  fi

  echo "$SERVICE is not running."
  return 1
}

tail_logs() {
  ensure_parent_dirs
  touch "$LOG_FILE"
  tail -f "$LOG_FILE"
}

case "$ACTION" in
  start)
    if [[ $# -eq 0 ]]; then
      echo "Start action requires a command to run." >&2
      exit 1
    fi
    start_service "$@"
    ;;
  stop)
    stop_service
    ;;
  status)
    service_status
    ;;
  logs)
    tail_logs
    ;;
  *)
    echo "Unknown action: $ACTION" >&2
    exit 1
    ;;
esac
