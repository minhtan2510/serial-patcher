#!/usr/bin/env bash
# ==============================================================================
# build_docker.sh — Build Linux_Serial_Patcher in an Ubuntu 22.04 container
#
# Ensures the resulting PyInstaller ELF binary links against GLIBC 2.35 so it
# runs across Ubuntu 22.04, 24.04, 26.04, and newer Debian-based systems.
# ==============================================================================

set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT_DIR"

ENGINE=""
if command -v docker &>/dev/null; then
    ENGINE="docker"
elif command -v podman &>/dev/null; then
    ENGINE="podman"
else
    echo "[-] Error: Neither 'docker' nor 'podman' is installed." >&2
    echo "    Install docker (e.g. sudo apt install -y docker.io) and retry." >&2
    exit 1
fi

IMAGE_TAG="linux-serial-patcher-builder:ubuntu22.04"
VERSION="${1:-v1.6.0}"

echo "[*] Building container image ($IMAGE_TAG) via $ENGINE..."
"$ENGINE" build -t "$IMAGE_TAG" -f "$ROOT_DIR/Dockerfile.build" "$ROOT_DIR"

if [ ! -d "$ROOT_DIR/src/core/bundled_drivers" ]; then
    echo "[*] Fetching offline driver snapshots..."
    "$ROOT_DIR/scripts/fetch_kernel_sources.sh"
fi

echo "[*] Compiling Linux_Serial_Patcher inside Ubuntu 22.04 container..."
"$ENGINE" run --rm \
    -u "${SUDO_UID:-$(id -u)}:${SUDO_GID:-$(id -g)}" \
    -e HOME=/tmp \
    -v "$ROOT_DIR:/workspace" \
    -w /workspace \
    "$IMAGE_TAG" \
    bash -c "./scripts/build.sh && ./scripts/package_release.sh '$VERSION'"
