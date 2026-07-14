#!/usr/bin/env sh
set -eu

APP_NAMESPACE="${APP_NAMESPACE:-otel-demo}"
LOCAL_PORT="${LOCAL_PORT:-8080}"
BASE_URL="http://127.0.0.1:${LOCAL_PORT}"
PF_LOG="${TMPDIR:-/tmp}/kuraudo-otel-demo-port-forward.log"

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  if [ -f "$PF_LOG" ]; then
    printf '%s\n' "--- port-forward log ---" >&2
    tail -40 "$PF_LOG" >&2 || true
  fi
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || fail "$1 is required"
}

wait_for_url() {
  path="$1"
  label="$2"
  attempts="${3:-30}"

  i=1
  while [ "$i" -le "$attempts" ]; do
    status="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}${path}" || true)"
    if [ "$status" = "200" ]; then
      log "ok: $label returned HTTP 200"
      return
    fi
    sleep 1
    i=$((i + 1))
  done

  fail "$label did not return HTTP 200 at ${BASE_URL}${path}"
}

check_optional_url() {
  path="$1"
  label="$2"
  status="$(curl -s -o /dev/null -w '%{http_code}' "${BASE_URL}${path}" || true)"
  if [ "$status" = "200" ]; then
    log "ok: optional $label returned HTTP 200"
  else
    log "skip: optional $label is not available in this deployment"
  fi
}

rollout_if_present() {
  kind="$1"
  name="$2"
  if kubectl get "$kind/$name" --namespace "$APP_NAMESPACE" >/dev/null 2>&1; then
    kubectl rollout status "$kind/$name" --namespace "$APP_NAMESPACE" --timeout=120s
  else
    log "skip: optional $kind/$name is not installed"
  fi
}

cleanup() {
  if [ "${PF_PID:-}" ]; then
    kill "$PF_PID" >/dev/null 2>&1 || true
    wait "$PF_PID" 2>/dev/null || true
  fi
}

require_cmd kubectl
require_cmd curl

log "Checking OpenTelemetry Demo rollout in namespace '$APP_NAMESPACE'..."
for deployment in \
  frontend frontend-proxy load-generator checkout payment cart postgresql valkey-cart kafka; do
  kubectl rollout status "deployment/${deployment}" --namespace "$APP_NAMESPACE" --timeout=120s
done
rollout_if_present deployment prometheus
rollout_if_present deployment grafana
rollout_if_present deployment jaeger
rollout_if_present statefulset opensearch

rm -f "$PF_LOG"
kubectl port-forward --namespace "$APP_NAMESPACE" svc/frontend-proxy "${LOCAL_PORT}:8080" >"$PF_LOG" 2>&1 &
PF_PID="$!"
trap cleanup EXIT INT TERM

wait_for_url "/" "Webstore"
wait_for_url "/loadgen/" "Load Generator"
wait_for_url "/feature/" "Feature Flags UI"
check_optional_url "/grafana/" "Grafana"
check_optional_url "/jaeger/ui/" "Jaeger UI"

log "OpenTelemetry Demo smoke checks passed."
