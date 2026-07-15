#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
INCIDENTS_SH="$SCRIPT_DIR/incidents.sh"

run_incident() {
  local incident="$1"
  printf '\n== %s ==\n' "$incident"
  "$INCIDENTS_SH" inject "$incident"
  "$INCIDENTS_SH" status "$incident"
}

main() {
  local target="${1:-}"

  if [ -z "$target" ]; then
    cat <<USAGE
Usage:
  chaos/test-incidents.sh <incident>
  chaos/test-incidents.sh --all

Incidents:
USAGE
    "$INCIDENTS_SH" list
    exit 0
  fi

  if [ "$target" != "--all" ]; then
    run_incident "$target"
    exit 0
  fi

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
