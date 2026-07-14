#!/usr/bin/env sh
set -eu

OBS_NAMESPACE="${OBS_NAMESPACE:-observability}"
GRAFANA_PORT="${GRAFANA_PORT:-3000}"
PROMETHEUS_PORT="${PROMETHEUS_PORT:-9090}"
LOKI_PORT="${LOKI_PORT:-3100}"
TEMPO_PORT="${TEMPO_PORT:-3200}"
TMP_BASE="${TMPDIR:-/tmp}/kuraudo-observability"

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  for file in "$TMP_BASE".*.log; do
    [ -f "$file" ] || continue
    printf '%s\n' "--- $(basename "$file") ---" >&2
    tail -40 "$file" >&2 || true
  done
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || fail "$1 is required"
}

start_port_forward() {
  name="$1"
  service="$2"
  mapping="$3"
  log_file="$TMP_BASE.$name.log"

  rm -f "$log_file"
  kubectl port-forward --namespace "$OBS_NAMESPACE" "svc/$service" "$mapping" >"$log_file" 2>&1 &
  pid="$!"
  PF_PIDS="${PF_PIDS:-} $pid"
}

wait_for_url() {
  url="$1"
  label="$2"
  attempts="${3:-45}"

  i=1
  while [ "$i" -le "$attempts" ]; do
    status="$(curl -s -o /dev/null -w '%{http_code}' "$url" || true)"
    if [ "$status" = "200" ]; then
      log "ok: $label returned HTTP 200"
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail "$label did not return HTTP 200 at $url"
}

cleanup() {
  for pid in ${PF_PIDS:-}; do
    kill "$pid" >/dev/null 2>&1 || true
    wait "$pid" 2>/dev/null || true
  done
}

require_cmd kubectl
require_cmd curl

trap cleanup EXIT INT TERM

log "Checking observability rollouts in namespace '$OBS_NAMESPACE'..."
kubectl rollout status statefulset/observability-loki --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status statefulset/observability-tempo --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status deployment/observability-prometheus-server --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status daemonset/observability-otel-collector-agent --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status deployment/observability-grafana --namespace "$OBS_NAMESPACE" --timeout=180s

start_port_forward grafana observability-grafana "$GRAFANA_PORT:80"
start_port_forward prometheus observability-prometheus-server "$PROMETHEUS_PORT:80"
start_port_forward loki observability-loki "$LOKI_PORT:3100"
start_port_forward tempo observability-tempo "$TEMPO_PORT:3200"

wait_for_url "http://127.0.0.1:$GRAFANA_PORT/api/health" "Grafana"
wait_for_url "http://127.0.0.1:$PROMETHEUS_PORT/-/ready" "Prometheus"
wait_for_url "http://127.0.0.1:$LOKI_PORT/ready" "Loki"
wait_for_url "http://127.0.0.1:$TEMPO_PORT/ready" "Tempo"

prometheus_status="$(curl -s "http://127.0.0.1:$PROMETHEUS_PORT/api/v1/query?query=up" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
[ "$prometheus_status" = "success" ] || fail "Prometheus query API did not return success"
log "ok: Prometheus query API returned success"

loki_status="$(curl -s "http://127.0.0.1:$LOKI_PORT/loki/api/v1/labels" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
[ "$loki_status" = "success" ] || fail "Loki labels API did not return success"
log "ok: Loki labels API returned success"

tempo_status="$(curl -s "http://127.0.0.1:$TEMPO_PORT/api/search?limit=1" | sed -n 's/.*"traces".*/success/p')"
[ "$tempo_status" = "success" ] || fail "Tempo search API did not return traces payload"
log "ok: Tempo search API returned a traces payload"

grafana_datasources="$(curl -s -u admin:admin "http://127.0.0.1:$GRAFANA_PORT/api/datasources" || true)"
printf '%s' "$grafana_datasources" | grep -q '"uid":"prometheus"' || fail "Grafana Prometheus datasource is missing"
printf '%s' "$grafana_datasources" | grep -q '"uid":"loki"' || fail "Grafana Loki datasource is missing"
printf '%s' "$grafana_datasources" | grep -q '"uid":"tempo"' || fail "Grafana Tempo datasource is missing"
log "ok: Grafana datasources are provisioned"

log "Observability smoke checks passed."
