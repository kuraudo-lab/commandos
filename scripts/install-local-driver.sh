#!/usr/bin/env sh
set -eu

MINIKUBE_DRIVER="${MINIKUBE_DRIVER:-qemu2}"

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

install_brew_formula() {
  formula="$1"
  require_cmd brew || fail "Homebrew is required to install $formula on macOS"
  brew install "$formula"
}

ensure_docker_driver() {
  if require_cmd docker; then
    log "docker driver dependency is available: $(command -v docker)"
    return
  fi

  fail "docker driver selected but docker is not on PATH. Install Docker Desktop, or run with MINIKUBE_DRIVER=qemu2 and use make install-local-driver."
}

ensure_qemu_driver() {
  if require_cmd qemu-system-aarch64 || require_cmd qemu-system-x86_64; then
    log "qemu driver dependency is available"
    return
  fi

  case "$(uname -s)" in
    Darwin)
      log "Installing qemu with Homebrew for minikube qemu2 driver..."
      install_brew_formula qemu
      ;;
    Linux)
      fail "qemu driver selected but qemu is not on PATH. Install qemu with your OS package manager."
      ;;
    *)
      fail "qemu driver selected on unsupported operating system: $(uname -s)"
      ;;
  esac
}

ensure_vfkit_driver() {
  if require_cmd vfkit; then
    log "vfkit driver dependency is available: $(command -v vfkit)"
    return
  fi

  case "$(uname -s)" in
    Darwin)
      log "Installing vfkit with Homebrew for minikube vfkit driver..."
      install_brew_formula vfkit
      ;;
    *)
      fail "vfkit driver is only supported here on macOS"
      ;;
  esac
}

case "$MINIKUBE_DRIVER" in
  docker)
    ensure_docker_driver
    ;;
  qemu2)
    ensure_qemu_driver
    ;;
  vfkit)
    ensure_vfkit_driver
    ;;
  auto | "")
    log "minikube will auto-detect a driver"
    ;;
  *)
    log "No dependency installer is defined for MINIKUBE_DRIVER=$MINIKUBE_DRIVER"
    log "If minikube start fails, install the driver dependency manually."
    ;;
esac
