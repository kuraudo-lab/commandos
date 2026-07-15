#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INCIDENTS_SH="$SCRIPT_DIR/incidents.sh"

run_incident() {
  local incident="$1"
  printf '\n== %s ==\n' "$incident"

  set +e
  "$INCIDENTS_SH" inject "$incident"
  local inject_status="$?"
  "$INCIDENTS_SH" status "$incident"
  "$INCIDENTS_SH" recover "$incident"
  local recover_status="$?"
  "$INCIDENTS_SH" status "$incident"
  set -e

  if [ "$inject_status" -ne 0 ] || [ "$recover_status" -ne 0 ]; then
    printf 'failed: %s inject=%s recover=%s\n' "$incident" "$inject_status" "$recover_status" >&2
    exit 1
  fi
}

main() {
  "$INCIDENTS_SH" list

  while IFS= read -r incident; do
    [ -n "$incident" ] || continue
    if [ "$incident" = "ingress-delete" ]; then
      if ! kubectl get ingress --namespace "${INGRESS_NAMESPACE:-${APP_NAMESPACE:-otel-demo}}" -o name 2>/dev/null | grep -q .; then
        printf '\n== %s ==\n' "$incident"
        printf 'skip: no Ingress exists in the current local demo\n'
        continue
      fi
    fi
    run_incident "$incident"
  done < <("$INCIDENTS_SH" list)
}

main "$@"
