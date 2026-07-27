#!/usr/bin/env sh
set -eu

OBS_NAMESPACE="${OBS_NAMESPACE:-observability}"
GRAFANA_PORT="${GRAFANA_PORT:-3000}"
PROMETHEUS_PORT="${PROMETHEUS_PORT:-9090}"
MIMIR_PORT="${MIMIR_PORT:-9009}"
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

fail_with_response() {
  message="$1"
  response="$2"

  printf 'error: %s\n' "$message" >&2
  printf '%s\n' "--- last response ---" >&2
  printf '%s' "$response" | head -c 2000 >&2 || true
  printf '\n' >&2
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

wait_for_mimir_series() {
  attempts="${1:-60}"
  response=""

  i=1
  while [ "$i" -le "$attempts" ]; do
    response="$(curl -s -H "X-Scope-OrgID: sre" "http://127.0.0.1:$MIMIR_PORT/prometheus/api/v1/query?query=count(up)" || true)"
    status="$(printf '%s' "$response" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
    if [ "$status" = "success" ] && printf '%s' "$response" | grep -Eq '"value":\[[^]]*,"[1-9][0-9]*(\.[0-9]+)?"\]'; then
      log "ok: Mimir query API returned non-empty Prometheus data"
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail_with_response "Mimir query API did not return non-empty Prometheus data" "$response"
}

wait_for_mimir_service_graph_series() {
  attempts="${1:-90}"
  response=""

  i=1
  while [ "$i" -le "$attempts" ]; do
    response="$(curl -s -H "X-Scope-OrgID: sre" "http://127.0.0.1:$MIMIR_PORT/prometheus/api/v1/query?query=count(traces_service_graph_request_total)" || true)"
    status="$(printf '%s' "$response" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
    if [ "$status" = "success" ] && printf '%s' "$response" | grep -Eq '"value":\[[^]]*,"[1-9][0-9]*(\.[0-9]+)?"\]'; then
      log "ok: Mimir query API returned Tempo service graph data"
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail_with_response "Mimir query API did not return Tempo service graph data" "$response"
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
kubectl rollout status deployment/observability-mimir --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status daemonset/observability-otel-collector-agent --namespace "$OBS_NAMESPACE" --timeout=180s
kubectl rollout status deployment/observability-grafana --namespace "$OBS_NAMESPACE" --timeout=180s

start_port_forward grafana observability-grafana "$GRAFANA_PORT:80"
start_port_forward prometheus observability-prometheus-server "$PROMETHEUS_PORT:80"
start_port_forward mimir observability-mimir "$MIMIR_PORT:9009"
start_port_forward loki observability-loki "$LOKI_PORT:3100"
start_port_forward tempo observability-tempo "$TEMPO_PORT:3200"

wait_for_url "http://127.0.0.1:$GRAFANA_PORT/api/health" "Grafana"
wait_for_url "http://127.0.0.1:$PROMETHEUS_PORT/-/ready" "Prometheus"
wait_for_url "http://127.0.0.1:$MIMIR_PORT/ready" "Mimir"
wait_for_url "http://127.0.0.1:$LOKI_PORT/ready" "Loki"
wait_for_url "http://127.0.0.1:$TEMPO_PORT/ready" "Tempo"

prometheus_response="$(curl -s "http://127.0.0.1:$PROMETHEUS_PORT/api/v1/query?query=up" || true)"
prometheus_status="$(printf '%s' "$prometheus_response" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
[ "$prometheus_status" = "success" ] || fail_with_response "Prometheus query API did not return success" "$prometheus_response"
log "ok: Prometheus query API returned success"

wait_for_mimir_series
wait_for_mimir_service_graph_series

loki_response="$(curl -s "http://127.0.0.1:$LOKI_PORT/loki/api/v1/labels" || true)"
loki_status="$(printf '%s' "$loki_response" | sed -n 's/.*"status":"\([^"]*\)".*/\1/p')"
[ "$loki_status" = "success" ] || fail_with_response "Loki labels API did not return success" "$loki_response"
log "ok: Loki labels API returned success"

tempo_response="$(curl -s "http://127.0.0.1:$TEMPO_PORT/api/search?limit=1" || true)"
tempo_status="$(printf '%s' "$tempo_response" | sed -n 's/.*"traces".*/success/p')"
[ "$tempo_status" = "success" ] || fail_with_response "Tempo search API did not return traces payload" "$tempo_response"
log "ok: Tempo search API returned a traces payload"

grafana_datasources="$(curl -s -u admin:admin "http://127.0.0.1:$GRAFANA_PORT/api/datasources" || true)"
grafana_mimir_datasource="$(curl -s -u admin:admin "http://127.0.0.1:$GRAFANA_PORT/api/datasources/uid/mimir" || true)"
grafana_dashboard="$(curl -s -u admin:admin "http://127.0.0.1:$GRAFANA_PORT/api/dashboards/uid/kuraudo-lab-incident-overview" || true)"
printf '%s' "$grafana_datasources" | grep -q '"uid":"mimir"' || fail "Grafana Mimir datasource is missing"
printf '%s' "$grafana_datasources" | grep -q '"name":"Mimir"' || fail "Grafana Mimir datasource has the wrong name"
printf '%s' "$grafana_datasources" | grep -q '"url":"http://observability-mimir:9009/prometheus"' || fail "Grafana Mimir datasource does not point to Mimir"
printf '%s' "$grafana_datasources" | grep -q '"httpHeaderName1":"X-Scope-OrgID"' || fail "Grafana Mimir datasource is missing the tenant header name"
printf '%s' "$grafana_mimir_datasource" | grep -q '"secureJsonFields":{"httpHeaderValue1":true}' || fail "Grafana Mimir datasource is missing the tenant header value"
printf '%s' "$grafana_datasources" | grep -q '"uid":"prometheus"' && fail "Grafana legacy Prometheus datasource is still present"
printf '%s' "$grafana_datasources" | grep -q '"uid":"loki"' || fail "Grafana Loki datasource is missing"
printf '%s' "$grafana_datasources" | grep -q '"uid":"tempo"' || fail "Grafana Tempo datasource is missing"
printf '%s' "$grafana_datasources" | grep -q '"url":"http://observability-tempo:3200"' || fail "Grafana Tempo datasource does not point to Tempo query port"
printf '%s' "$grafana_datasources" | grep -q '"serviceMap":{"datasourceUid":"mimir"}' || fail "Grafana Tempo datasource service graph is not backed by Mimir"
log "ok: Grafana datasources are provisioned"

printf '%s' "$grafana_dashboard" | grep -q '"title":"Recent Traces"' || fail "Grafana dashboard is missing the Recent Traces panel"
printf '%s' "$grafana_dashboard" | grep -q '"title":"Trace Rate by Service"' || fail "Grafana dashboard is missing the Trace Rate by Service panel"
printf '%s' "$grafana_dashboard" | grep -q '"title":"Trace p95 Duration"' || fail "Grafana dashboard is missing the Trace p95 Duration panel"
printf '%s' "$grafana_dashboard" | grep -q '"datasource":{"type":"tempo","uid":"tempo"}' || fail "Grafana dashboard does not reference the Tempo datasource"
log "ok: Grafana dashboard includes Tempo tracing panels"

log "Observability smoke checks passed."
