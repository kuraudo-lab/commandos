#!/usr/bin/env sh
set -eu

APP_NAMESPACE="${APP_NAMESPACE:-otel-demo}"
OBS_NAMESPACE="${OBS_NAMESPACE:-observability}"
LOG_DIR="${TMPDIR:-/tmp}/kuraudo-lab-port-forward"

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  print_logs
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || fail "$1 is required"
}

print_logs() {
  for file in "$LOG_DIR"/*.log; do
    [ -f "$file" ] || continue
    printf '%s\n' "--- $(basename "$file") ---" >&2
    tail -40 "$file" >&2 || true
  done
}

cleanup() {
  for pid in ${PF_PIDS:-}; do
    kill "$pid" >/dev/null 2>&1 || true
    wait "$pid" 2>/dev/null || true
  done
}

start_port_forward() {
  name="$1"
  namespace="$2"
  service="$3"
  mapping="$4"
  log_file="$LOG_DIR/$name.log"

  kubectl port-forward --namespace "$namespace" "svc/$service" "$mapping" >"$log_file" 2>&1 &
  pid="$!"
  PF_PIDS="${PF_PIDS:-} $pid"
}

wait_for_url() {
  url="$1"
  label="$2"
  attempts=30

  i=1
  while [ "$i" -le "$attempts" ]; do
    status="$(curl -s -o /dev/null -w '%{http_code}' "$url" || true)"
    if [ "$status" = "200" ]; then
      log "ok: $label is available at $url"
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail "$label did not become available at $url"
}

wait_for_http_response() {
  url="$1"
  label="$2"
  attempts=30

  i=1
  last_status="000"
  while [ "$i" -le "$attempts" ]; do
    status="$(curl -s -o /dev/null -w '%{http_code}' "$url" || true)"
    last_status="$status"
    if [ "$status" != "000" ]; then
      if [ "$status" = "200" ]; then
        log "ok: $label is available at $url"
      else
        log "warn: $label port-forward is active at $url but returned HTTP $status"
      fi
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail "$label port-forward did not accept HTTP requests at $url; last status $last_status"
}

require_cmd kubectl
require_cmd curl

mkdir -p "$LOG_DIR"
rm -f "$LOG_DIR"/*.log
trap cleanup EXIT INT TERM

start_port_forward demo "$APP_NAMESPACE" frontend-proxy "8080:8080"
start_port_forward grafana "$OBS_NAMESPACE" observability-grafana "3000:80"
start_port_forward prometheus "$OBS_NAMESPACE" observability-prometheus-server "9090:80"
start_port_forward mimir "$OBS_NAMESPACE" observability-mimir "9009:9009"

wait_for_http_response "http://127.0.0.1:8080/" "Demo app"
wait_for_url "http://127.0.0.1:3000/api/health" "Grafana"
wait_for_url "http://127.0.0.1:9090/-/ready" "Prometheus"
wait_for_url "http://127.0.0.1:9009/ready" "Mimir"

log ""
log "Forwarding is active. Press Ctrl-C to stop."
log "Demo app: http://localhost:8080/"
log "Load Generator: http://localhost:8080/loadgen/"
log "Feature Flags: http://localhost:8080/feature/"
log "Grafana: http://localhost:3000/  (admin / admin)"
log "Prometheus: http://localhost:9090/"
log "Mimir: http://localhost:9009/"

while :; do
  sleep 3600
done
