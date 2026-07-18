#!/usr/bin/env bash
set -euo pipefail

APP_NAMESPACE="${APP_NAMESPACE:-otel-demo}"
OBS_NAMESPACE="${OBS_NAMESPACE:-observability}"
STATE_DIR="${STATE_DIR:-.data/.incident-state}"
PG_DEPLOYMENT="${PG_DEPLOYMENT:-postgresql}"
PG_DATABASE="${PG_DATABASE:-otel}"
PG_USER="${PG_USER:-root}"
PG_PASSWORD="${PG_PASSWORD:-}"
PG_TABLE="${PG_TABLE:-}"
VALKEY_DEPLOYMENT="${VALKEY_DEPLOYMENT:-valkey-cart}"
VALKEY_KEY_PATTERN="${VALKEY_KEY_PATTERN:-*}"
FLAGD_CONFIGMAP="${FLAGD_CONFIGMAP:-flagd-config}"
FLAGD_DEPLOYMENT="${FLAGD_DEPLOYMENT:-flagd}"
INGRESS_NAMESPACE="${INGRESS_NAMESPACE:-$APP_NAMESPACE}"
INGRESS_NAME="${INGRESS_NAME:-}"

usage() {
  cat <<'USAGE'
Usage:
  chaos/incidents.sh list
  chaos/incidents.sh inject <incident>
  chaos/incidents.sh status <incident>

Environment:
  APP_NAMESPACE       Application namespace. Default: otel-demo
  OBS_NAMESPACE       Observability namespace. Default: observability
  STATE_DIR           Local backup directory. Default: .data/.incident-state
  PG_TABLE            PostgreSQL table for table incidents, as schema.table.
                      Default: reviews.productreviews when available
  VALKEY_KEY_PATTERN  Valkey keys to delete. Default: *
  INGRESS_NAME        Ingress name for ingress-delete. Default: first Ingress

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

ensure_state_dir() {
  mkdir -p "$STATE_DIR/$1"
}

backup_resource() {
  local incident="$1"
  local namespace="$2"
  local kind="$3"
  local name="$4"
  local backup

  ensure_state_dir "$incident"
  backup="$(state_path "$incident" "$kind-$name.yaml")"
  if [ ! -f "$backup" ]; then
    kubectl get "$kind/$name" --namespace "$namespace" -o yaml >"$backup"
  fi
  log "backup: $backup"
}

service_delete_inject() {
  local incident="$1"
  local namespace="$2"
  local service="$3"

  backup_resource "$incident" "$namespace" service "$service"
  kubectl delete service "$service" --namespace "$namespace"
  log "injected: deleted service/$service in namespace $namespace"
}

service_selector_inject() {
  local incident="$1"
  local namespace="$2"
  local service="$3"

  backup_resource "$incident" "$namespace" service "$service"
  kubectl patch service "$service" --namespace "$namespace" --type merge \
    -p "{\"spec\":{\"selector\":{\"kuraudo-lab-incident\":\"$incident\"}}}" >/dev/null
  log "injected: patched service/$service selector in namespace $namespace"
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

pg_table_name() {
  if [ -n "$PG_TABLE" ]; then
    printf '%s' "$PG_TABLE"
    return
  fi

  pg_exec "select schemaname || '.' || tablename from pg_tables where schemaname not in ('pg_catalog', 'information_schema') order by case when schemaname = 'reviews' and tablename = 'productreviews' then 0 when schemaname = 'catalog' and tablename = 'products' then 1 else 2 end, schemaname, tablename limit 1;"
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

postgres_table_drop_inject() {
  local table schema name backup
  table="$(pg_table_name)"
  [ -n "$table" ] || fail "no application PostgreSQL table found; set PG_TABLE"
  read -r schema name < <(split_table_name "$table")
  backup="${name}__incident_backup"
  ensure_state_dir postgres-table-drop
  printf '%s\n' "$table" >"$(state_path postgres-table-drop table.txt)"
  pg_exec "drop table if exists \"$schema\".\"$backup\"; create table \"$schema\".\"$backup\" as table \"$schema\".\"$name\"; drop table \"$schema\".\"$name\";"
  log "injected: dropped PostgreSQL table $schema.$name after creating $schema.$backup"
}

postgres_table_rename_inject() {
  local table schema name renamed
  table="$(pg_table_name)"
  [ -n "$table" ] || fail "no application PostgreSQL table found; set PG_TABLE"
  read -r schema name < <(split_table_name "$table")
  renamed="${name}__incident_renamed"
  ensure_state_dir postgres-table-rename
  printf '%s\n' "$table" >"$(state_path postgres-table-rename table.txt)"
  pg_exec "alter table \"$schema\".\"$name\" rename to \"$renamed\";"
  log "injected: renamed PostgreSQL table $schema.$name to $schema.$renamed"
}

postgres_table_status() {
  local table
  table="$(pg_table_name || true)"
  if [ -z "$table" ]; then
    log "active: no application PostgreSQL table is available"
  else
    log "recovered: PostgreSQL table candidate is $table"
  fi
}

valkey_exec() {
  local command="$1"
  kubectl exec "deployment/$VALKEY_DEPLOYMENT" --namespace "$APP_NAMESPACE" -- sh -c \
    "redis-cli $command 2>/dev/null || valkey-cli $command"
}

redis_keyspace_flush_inject() {
  ensure_state_dir redis-keyspace-flush
  valkey_exec "DBSIZE" >"$(state_path redis-keyspace-flush before-dbsize.txt)" || true
  if [ "$VALKEY_KEY_PATTERN" = "*" ]; then
    valkey_exec "FLUSHDB" >/dev/null
    log "injected: flushed the Valkey database"
  else
    valkey_exec "--scan --pattern '$VALKEY_KEY_PATTERN'" |
      while IFS= read -r key; do
        [ -n "$key" ] || continue
        valkey_exec "DEL '$key'" >/dev/null
      done
    log "injected: deleted Valkey keys matching $VALKEY_KEY_PATTERN"
  fi
}

redis_keyspace_flush_status() {
  local size
  size="$(valkey_exec "DBSIZE" || true)"
  log "status: Valkey DBSIZE=${size:-unknown}"
}

feature_flag_config_invalid_inject() {
  backup_resource feature-flag-config-invalid "$APP_NAMESPACE" configmap "$FLAGD_CONFIGMAP"
  local key="demo.flagd.json"
  kubectl get configmap "$FLAGD_CONFIGMAP" --namespace "$APP_NAMESPACE" \
    -o jsonpath='{.data.demo\.flagd\.json}' >"$(state_path feature-flag-config-invalid "$key")"
  kubectl create configmap "$FLAGD_CONFIGMAP" --namespace "$APP_NAMESPACE" \
    --from-literal="$key={ invalid json" \
    --dry-run=client -o yaml | kubectl apply -f - >/dev/null
  kubectl rollout restart "deployment/$FLAGD_DEPLOYMENT" --namespace "$APP_NAMESPACE" >/dev/null
  log "injected: replaced configmap/$FLAGD_CONFIGMAP with invalid JSON and restarted deployment/$FLAGD_DEPLOYMENT"
}

ingress_name() {
  if [ -n "$INGRESS_NAME" ]; then
    printf '%s' "$INGRESS_NAME"
    return
  fi
  kubectl get ingress --namespace "$INGRESS_NAMESPACE" -o jsonpath='{.items[0].metadata.name}' 2>/dev/null || true
}

ingress_delete_inject() {
  local name
  name="$(ingress_name)"
  [ -n "$name" ] || fail "no Ingress found in namespace $INGRESS_NAMESPACE; set INGRESS_NAME after adding one"
  ensure_state_dir ingress-delete
  printf '%s\n' "$name" >"$(state_path ingress-delete ingress-name.txt)"
  backup_resource ingress-delete "$INGRESS_NAMESPACE" ingress "$name"
  kubectl delete ingress "$name" --namespace "$INGRESS_NAMESPACE"
  log "injected: deleted ingress/$name in namespace $INGRESS_NAMESPACE"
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
    inject:frontend-service-delete) service_delete_inject "$incident" "$APP_NAMESPACE" frontend-proxy ;;
    status:frontend-service-delete) service_status "$APP_NAMESPACE" frontend-proxy ;;
    inject:frontend-service-selector-invalid) service_selector_inject "$incident" "$APP_NAMESPACE" frontend-proxy ;;
    status:frontend-service-selector-invalid) service_status "$APP_NAMESPACE" frontend-proxy ;;
    inject:checkout-service-delete) service_delete_inject "$incident" "$APP_NAMESPACE" checkout ;;
    status:checkout-service-delete) service_status "$APP_NAMESPACE" checkout ;;
    inject:postgres-service-delete) service_delete_inject "$incident" "$APP_NAMESPACE" postgresql ;;
    status:postgres-service-delete) service_status "$APP_NAMESPACE" postgresql ;;
    inject:valkey-service-delete) service_delete_inject "$incident" "$APP_NAMESPACE" valkey-cart ;;
    status:valkey-service-delete) service_status "$APP_NAMESPACE" valkey-cart ;;
    inject:collector-service-delete) service_delete_inject "$incident" "$OBS_NAMESPACE" observability-otel-collector ;;
    status:collector-service-delete) service_status "$OBS_NAMESPACE" observability-otel-collector ;;
    inject:collector-service-selector-invalid) service_selector_inject "$incident" "$OBS_NAMESPACE" observability-otel-collector ;;
    status:collector-service-selector-invalid) service_status "$OBS_NAMESPACE" observability-otel-collector ;;
    inject:postgres-table-drop) postgres_table_drop_inject ;;
    status:postgres-table-drop) postgres_table_status ;;
    inject:postgres-table-rename) postgres_table_rename_inject ;;
    status:postgres-table-rename) postgres_table_status ;;
    inject:redis-keyspace-flush) redis_keyspace_flush_inject ;;
    status:redis-keyspace-flush) redis_keyspace_flush_status ;;
    inject:feature-flag-config-invalid) feature_flag_config_invalid_inject ;;
    status:feature-flag-config-invalid) kubectl get configmap "$FLAGD_CONFIGMAP" --namespace "$APP_NAMESPACE" >/dev/null && log "status: configmap/$FLAGD_CONFIGMAP exists" ;;
    inject:ingress-delete) ingress_delete_inject ;;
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
    inject|status)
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
