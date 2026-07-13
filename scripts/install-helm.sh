#!/usr/bin/env sh
set -eu

log() {
  printf '%s\n' "$*"
}

fail() {
  printf 'error: %s\n' "$*" >&2
  exit 1
}

require_cmd() {
  command -v "$1" >/dev/null 2>&1
}

if require_cmd helm; then
  log "helm is already installed: $(helm version --short 2>/dev/null || helm version)"
  exit 0
fi

case "$(uname -s)" in
  Darwin)
    require_cmd brew || fail "Homebrew is required to install Helm on macOS"
    brew install helm
    ;;
  Linux)
    require_cmd curl || fail "curl is required to install Helm on Linux"
    curl -fsSL https://raw.githubusercontent.com/helm/helm/main/scripts/get-helm-3 | sh
    ;;
  *)
    fail "unsupported operating system: $(uname -s)"
    ;;
esac

require_cmd helm || fail "Helm installation completed but helm is not on PATH"
log "helm installed: $(helm version --short 2>/dev/null || helm version)"
