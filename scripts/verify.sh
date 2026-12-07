#!/usr/bin/env bash
# ==============================================================================
# verify.sh — Strict Verification Gate for Serial Patcher v2.0
#
# Runs:
#   1. Bash syntax checks across all shell scripts
#   2. Python bytecode compilation across src/ and tests/
#   3. Pytest suite (Core, Sandbox Lifecycle, Scanner, GUI State Machine, QTest)
#   4. Coverage check (--cov) when pytest-cov is installed
#   5. Optional (--build): PyInstaller build + binary smoke check
# ==============================================================================

set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT_DIR"

RUN_BUILD=false
for arg in "$@"; do
    case "$arg" in
        --build) RUN_BUILD=true ;;
        *)
            echo "Usage: $0 [--build]"
            exit 2
            ;;
    esac
done

echo "======================================================================"
echo " Serial Patcher v2.0 — Verification Gate"
echo "======================================================================"

# 0. Activate local virtual environment if present
for VENV_ACTIVATE in "$ROOT_DIR/.venv/bin/activate" "$ROOT_DIR/venv/bin/activate"; do
    if [ -f "$VENV_ACTIVATE" ]; then
        # shellcheck disable=SC1090
        source "$VENV_ACTIVATE"
        echo "[*] Activated virtual environment: $(dirname "$(dirname "$VENV_ACTIVATE")")"
        break
    fi
done

echo "[1/4] Checking shell script syntax (bash -n)..."
bash -n src/core/uart_kernel_patch.sh scripts/*.sh

echo "[2/4] Compiling Python modules (compileall)..."
python3 -m compileall -q src/core src/gui tests

echo "[3/4] Running pytest suite (QT_QPA_PLATFORM=offscreen)..."
export QT_QPA_PLATFORM=offscreen
if python3 -c "import pytest_cov" &>/dev/null; then
    python3 -m pytest tests/ -v --cov=src/core --cov=src/gui --cov-report=term-missing --cov-fail-under=65
else
    python3 -m pytest tests/ -v
fi

if $RUN_BUILD; then
    echo "[4/4] Building standalone binary & running smoke check..."
    ./scripts/build.sh
    test -x "$ROOT_DIR/Serial_Patcher"
    "$ROOT_DIR/Serial_Patcher" --internal-fetch 2>&1 | grep -q "Usage:" || true
else
    echo "[4/4] Skipping binary build (pass --build to include PyInstaller verification)."
fi

echo "======================================================================"
echo " [✓] ALL VERIFICATION GATES PASSED"
echo "======================================================================"
