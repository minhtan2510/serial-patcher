#!/usr/bin/env bash
# ==============================================================================
# run.sh — Entry Point Launcher for Serial Patcher GUI
# ==============================================================================

set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT_DIR"

# Activate local virtual environment if present
for VENV_ACTIVATE in "$ROOT_DIR/.venv/bin/activate" "$ROOT_DIR/venv/bin/activate"; do
    if [ -f "$VENV_ACTIVATE" ]; then
        # shellcheck disable=SC1090
        source "$VENV_ACTIVATE"
        break
    fi
done

# Verify python3 is installed
if ! command -v python3 &>/dev/null; then
    echo "Error: python3 is not installed on this system."
    exit 1
fi

# Launch GUI from src/gui
exec python3 "$ROOT_DIR/src/gui/main.py" "$@"
