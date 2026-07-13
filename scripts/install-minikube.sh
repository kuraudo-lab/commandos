#!/usr/bin/env sh
set -eu

MINIKUBE_VERSION="${MINIKUBE_VERSION:-latest}"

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

install_with_brew() {
  log "Installing minikube with Homebrew..."
  brew install minikube
}

install_linux_binary() {
  arch="$(uname -m)"

  case "$arch" in
    x86_64 | amd64)
      minikube_arch="amd64"
      ;;
    aarch64 | arm64)
      minikube_arch="arm64"
      ;;
    *)
      fail "unsupported Linux architecture: $arch"
      ;;
  esac

  if [ "$MINIKUBE_VERSION" = "latest" ]; then
    url="https://storage.googleapis.com/minikube/releases/latest/minikube-linux-${minikube_arch}"
  else
    url="https://storage.googleapis.com/minikube/releases/${MINIKUBE_VERSION}/minikube-linux-${minikube_arch}"
  fi

  log "Installing minikube from $url..."
  tmp_file="$(mktemp)"
  trap 'rm -f "$tmp_file"' EXIT

  if require_cmd curl; then
    curl -fsSL "$url" -o "$tmp_file"
  elif require_cmd wget; then
    wget -q "$url" -O "$tmp_file"
  else
    fail "curl or wget is required to download minikube"
  fi

  chmod +x "$tmp_file"

  if [ -w /usr/local/bin ]; then
    mv "$tmp_file" /usr/local/bin/minikube
  elif require_cmd sudo; then
    sudo install "$tmp_file" /usr/local/bin/minikube
  else
    fail "cannot write /usr/local/bin and sudo is unavailable"
  fi
}

if require_cmd minikube; then
  log "minikube is already installed: $(minikube version --short 2>/dev/null || minikube version)"
  exit 0
fi

case "$(uname -s)" in
  Darwin)
    require_cmd brew || fail "Homebrew is required to install minikube on macOS"
    install_with_brew
    ;;
  Linux)
    install_linux_binary
    ;;
  *)
    fail "unsupported operating system: $(uname -s)"
    ;;
esac

require_cmd minikube || fail "minikube installation completed but minikube is not on PATH"
log "minikube installed: $(minikube version --short 2>/dev/null || minikube version)"
