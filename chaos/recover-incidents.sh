#!/usr/bin/env bash
set -euo pipefail

APP_NAMESPACE="${APP_NAMESPACE:-otel-demo}"
OBS_NAMESPACE="${OBS_NAMESPACE:-observability}"
STATE_DIR="${STATE_DIR:-.data/.incident-state}"
PG_DEPLOYMENT="${PG_DEPLOYMENT:-postgresql}"
PG_DATABASE="${PG_DATABASE:-otel}"
PG_USER="${PG_USER:-root}"
PG_PASSWORD="${PG_PASSWORD:-}"
FLAGD_CONFIGMAP="${FLAGD_CONFIGMAP:-flagd-config}"
FLAGD_DEPLOYMENT="${FLAGD_DEPLOYMENT:-flagd}"
INGRESS_NAMESPACE="${INGRESS_NAMESPACE:-$APP_NAMESPACE}"
INGRESS_NAME="${INGRESS_NAME:-}"

usage() {
  cat <<'USAGE'
Usage:
  chaos/recover-incidents.sh list
  chaos/recover-incidents.sh recover <incident>
  chaos/recover-incidents.sh status <incident>

Environment:
  APP_NAMESPACE     Application namespace. Default: otel-demo
  OBS_NAMESPACE     Observability namespace. Default: observability
  STATE_DIR         Local backup directory. Default: .data/.incident-state
  INGRESS_NAME      Ingress name for ingress-delete. Default: saved or first Ingress

Incidents:
  frontend-service-delete
  frontend-service-selector-invalid
  checkout-service-delete
  postgres-service-delete
  valkey-service-delete
  collector-service-delete
  collector-service-selector-invalid
  postgres-table-drop
  postgres-table-rename
  redis-keyspace-flush
  feature-flag-config-invalid
  ingress-delete
USAGE
}

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1 || fail "$1 is required"
}

state_path() {
  local incident="$1"
  local name="$2"
  printf '%s/%s/%s' "$STATE_DIR" "$incident" "$name"
}

apply_backup() {
  local incident="$1"
  local kind="$2"
  local name="$3"
  local backup

  backup="$(state_path "$incident" "$kind-$name.yaml")"
  [ -f "$backup" ] || fail "missing backup for $incident: $backup"
  kubectl apply -f "$backup" >/dev/null
  log "recovered: $kind/$name from $backup"
}

service_delete_recover() {
  local incident="$1"
  local service="$2"
  apply_backup "$incident" service "$service"
}

service_selector_recover() {
  local namespace="$1"
  local service="$2"

  case "$service" in
    observability-otel-collector)
      kubectl patch service "$service" --namespace "$namespace" --type json \
        -p '[{"op":"replace","path":"/spec/selector","value":{"app.kubernetes.io/instance":"observability-otel-collector","app.kubernetes.io/name":"opentelemetry-collector","component":"agent-collector"}}]' >/dev/null
      ;;
    *)
      kubectl patch service "$service" --namespace "$namespace" --type json \
        -p "[{\"op\":\"replace\",\"path\":\"/spec/selector\",\"value\":{\"opentelemetry.io/name\":\"$service\"}}]" >/dev/null
      ;;
  esac

  log "recovered: restored service/$service selector in namespace $namespace"
}

service_status() {
  local namespace="$1"
  local service="$2"

  if ! kubectl get service "$service" --namespace "$namespace" >/dev/null 2>&1; then
    log "active: service/$service is missing in namespace $namespace"
    return
  fi

  local endpoints
  endpoints="$(kubectl get endpoints "$service" --namespace "$namespace" -o jsonpath='{.subsets[*].addresses[*].ip}' 2>/dev/null || true)"
  if [ -z "$endpoints" ]; then
    log "active: service/$service exists but has no endpoints in namespace $namespace"
  else
    log "recovered: service/$service has endpoints in namespace $namespace"
  fi
}

pg_exec() {
  local sql="$1"
  printf '%s\n' "$sql" |
    kubectl exec -i "deployment/$PG_DEPLOYMENT" --namespace "$APP_NAMESPACE" -- env \
      PGPASSWORD="$PG_PASSWORD" psql -v ON_ERROR_STOP=1 -U "$PG_USER" -d "$PG_DATABASE" -At
}

validate_identifier() {
  local value="$1"
  [[ "$value" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] || fail "unsafe SQL identifier: $value"
}

split_table_name() {
  local full_name="$1"
  local schema
  local table

  if [[ "$full_name" == *.* ]]; then
    schema="${full_name%%.*}"
    table="${full_name#*.}"
  else
    schema="public"
    table="$full_name"
  fi

  validate_identifier "$schema"
  validate_identifier "$table"
  printf '%s %s\n' "$schema" "$table"
}

postgres_table_drop_recover() {
  local table_file table schema name backup
  table_file="$(state_path postgres-table-drop table.txt)"
  [ -f "$table_file" ] || fail "missing PostgreSQL table state: $table_file"
  table="$(cat "$table_file")"
  read -r schema name < <(split_table_name "$table")
  backup="${name}__incident_backup"
  pg_exec "do \$\$ begin if to_regclass('$schema.$name') is null and to_regclass('$schema.$backup') is not null then execute 'create table \"$schema\".\"$name\" as table \"$schema\".\"$backup\"'; end if; if to_regclass('$schema.$backup') is not null then execute 'drop table \"$schema\".\"$backup\"'; end if; end \$\$;"
  log "recovered: restored PostgreSQL table $schema.$name"
}

postgres_table_rename_recover() {
  local table_file table schema name renamed
  table_file="$(state_path postgres-table-rename table.txt)"
  [ -f "$table_file" ] || fail "missing PostgreSQL table state: $table_file"
  table="$(cat "$table_file")"
  read -r schema name < <(split_table_name "$table")
  renamed="${name}__incident_renamed"
  pg_exec "alter table \"$schema\".\"$renamed\" rename to \"$name\";"
  log "recovered: renamed PostgreSQL table $schema.$renamed back to $schema.$name"
}

postgres_table_status() {
  local result
  result="$(pg_exec "select schemaname || '.' || tablename from pg_tables where schemaname not in ('pg_catalog', 'information_schema') order by schemaname, tablename;" || true)"
  if [ -z "$result" ]; then
    log "active: no application PostgreSQL table is available"
  else
    log "status: application PostgreSQL tables are available"
  fi
}

redis_keyspace_flush_recover() {
  log "recovered: no automatic data restore is available for redis-keyspace-flush"
  log "action: rerun the demo workflow that creates the missing cart/session state"
}

redis_keyspace_flush_status() {
  log "status: redis-keyspace-flush recovery requires recreating cache state through the application workflow"
}

feature_flag_config_invalid_recover() {
  local key="demo.flagd.json"
  local backup
  backup="$(state_path feature-flag-config-invalid "$key")"
  [ -f "$backup" ] || fail "missing feature flag backup: $backup"
  kubectl create configmap "$FLAGD_CONFIGMAP" --namespace "$APP_NAMESPACE" \
    --from-file="$key=$backup" \
    --dry-run=client -o yaml | kubectl replace -f - >/dev/null
  kubectl rollout restart "deployment/$FLAGD_DEPLOYMENT" --namespace "$APP_NAMESPACE" >/dev/null
  kubectl rollout status "deployment/$FLAGD_DEPLOYMENT" --namespace "$APP_NAMESPACE" --timeout=120s
  log "recovered: restored configmap/$FLAGD_CONFIGMAP and restarted deployment/$FLAGD_DEPLOYMENT"
}

ingress_name() {
  if [ -n "$INGRESS_NAME" ]; then
    printf '%s' "$INGRESS_NAME"
    return
  fi
  kubectl get ingress --namespace "$INGRESS_NAMESPACE" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true
}

ingress_delete_recover() {
  local name
  name="$(cat "$(state_path ingress-delete ingress-name.txt)" 2>/dev/null || true)"
  if [ -z "$name" ]; then
    name="$(ingress_name)"
  fi
  [ -n "$name" ] || {
    local backup
    backup="$(find "$STATE_DIR/ingress-delete" -name 'ingress-*.yaml' -print -quit 2>/dev/null || true)"
    [ -n "$backup" ] || fail "missing ingress backup"
    kubectl apply -f "$backup" >/dev/null
    log "recovered: ingress from $backup"
    return
  }
  apply_backup ingress-delete ingress "$name"
}

ingress_delete_status() {
  local name
  name="$(ingress_name)"
  if [ -z "$name" ]; then
    log "active-or-unavailable: no Ingress exists in namespace $INGRESS_NAMESPACE"
  else
    log "recovered: ingress/$name exists in namespace $INGRESS_NAMESPACE"
  fi
}

list_incidents() {
  cat <<'INCIDENTS'
frontend-service-delete
frontend-service-selector-invalid
checkout-service-delete
postgres-service-delete
valkey-service-delete
collector-service-delete
collector-service-selector-invalid
postgres-table-drop
postgres-table-rename
redis-keyspace-flush
feature-flag-config-invalid
ingress-delete
INCIDENTS
}

dispatch() {
  local action="$1"
  local incident="$2"

  case "$action:$incident" in
    recover:frontend-service-delete) service_delete_recover "$incident" frontend-proxy ;;
    status:frontend-service-delete) service_status "$APP_NAMESPACE" frontend-proxy ;;
    recover:frontend-service-selector-invalid) service_selector_recover "$APP_NAMESPACE" frontend-proxy ;;
    status:frontend-service-selector-invalid) service_status "$APP_NAMESPACE" frontend-proxy ;;
    recover:checkout-service-delete) service_delete_recover "$incident" checkout ;;
    status:checkout-service-delete) service_status "$APP_NAMESPACE" checkout ;;
    recover:postgres-service-delete) service_delete_recover "$incident" postgresql ;;
    status:postgres-service-delete) service_status "$APP_NAMESPACE" postgresql ;;
    recover:valkey-service-delete) service_delete_recover "$incident" valkey-cart ;;
    status:valkey-service-delete) service_status "$APP_NAMESPACE" valkey-cart ;;
    recover:collector-service-delete) service_delete_recover "$incident" observability-otel-collector ;;
    status:collector-service-delete) service_status "$OBS_NAMESPACE" observability-otel-collector ;;
    recover:collector-service-selector-invalid) service_selector_recover "$OBS_NAMESPACE" observability-otel-collector ;;
    status:collector-service-selector-invalid) service_status "$OBS_NAMESPACE" observability-otel-collector ;;
    recover:postgres-table-drop) postgres_table_drop_recover ;;
    status:postgres-table-drop) postgres_table_status ;;
    recover:postgres-table-rename) postgres_table_rename_recover ;;
    status:postgres-table-rename) postgres_table_status ;;
    recover:redis-keyspace-flush) redis_keyspace_flush_recover ;;
    status:redis-keyspace-flush) redis_keyspace_flush_status ;;
    recover:feature-flag-config-invalid) feature_flag_config_invalid_recover ;;
    status:feature-flag-config-invalid) kubectl get configmap "$FLAGD_CONFIGMAP" --namespace "$APP_NAMESPACE" >/dev/null && log "status: configmap/$FLAGD_CONFIGMAP exists" ;;
    recover:ingress-delete) ingress_delete_recover ;;
    status:ingress-delete) ingress_delete_status ;;
    *) usage >&2; exit 1 ;;
  esac
}

main() {
  require_cmd kubectl

  local action="${1:-}"
  local incident="${2:-}"

  case "$action" in
    list)
      list_incidents
      ;;
    recover|status)
      [ -n "$incident" ] || {
        usage >&2
        exit 1
      }
      dispatch "$action" "$incident"
      ;;
    *)
      usage >&2
      exit 1
      ;;
  esac
}

main "$@"
