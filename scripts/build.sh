#!/usr/bin/env bash
# ==============================================================================
# build.sh — Standalone Single Executable Packager for Serial Patcher
#
# Generates a standalone single-file ELF executable binary via PyInstaller
# identical to the packaging format of 'Gremsy Firmware Debug Tools'.
# ==============================================================================

set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT_DIR"

OUTPUT_NAME="Serial_Patcher"

echo "======================================================================"
echo " Packaging: $OUTPUT_NAME (Standalone ELF Binary)"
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

# 1. Ensure Python 3 is available
if ! command -v python3 &>/dev/null; then
    echo "[-] Error: python3 is required to build."
    exit 1
fi

# 2. Check / install PyInstaller
PYINSTALLER_BIN=""
if command -v pyinstaller &>/dev/null; then
    PYINSTALLER_BIN="pyinstaller"
elif [ -f "$HOME/.local/bin/pyinstaller" ]; then
    PYINSTALLER_BIN="$HOME/.local/bin/pyinstaller"
else
    echo "[*] PyInstaller not found. Installing via pip..."
    python3 -m pip install --user pyinstaller
    PYINSTALLER_BIN="$HOME/.local/bin/pyinstaller"
fi

echo "[+] Using PyInstaller: $($PYINSTALLER_BIN --version)"

# 3. Clean previous build artifacts
echo "[*] Cleaning old build artifacts..."
rm -rf "$ROOT_DIR/build" "$ROOT_DIR/dist" "$ROOT_DIR/$OUTPUT_NAME.spec"

# 4. Build single-file executable
echo "[*] Compiling and packaging single-file executable binary..."
PYINSTALLER_ARGS=(
    --name "$OUTPUT_NAME"
    --onefile
    --windowed
    --paths "src/gui"
    --add-data "src/core/uart_kernel_patch.sh:core"
    --add-data "src/core/patch_driver.py:core"
    --clean
    --noconfirm
)
if [ -d "$ROOT_DIR/src/core/bundled_drivers" ]; then
    PYINSTALLER_ARGS+=(--add-data "src/core/bundled_drivers:core/bundled_drivers")
fi
"$PYINSTALLER_BIN" "${PYINSTALLER_ARGS[@]}" src/gui/main.py

# 5. Verify output and clean temporary build artifacts
TARGET_BINARY="$ROOT_DIR/dist/$OUTPUT_NAME"
if [ -f "$TARGET_BINARY" ]; then
    chmod +x "$TARGET_BINARY"
    # Copy to root directory for convenient single-click execution
    cp -f "$TARGET_BINARY" "$ROOT_DIR/$OUTPUT_NAME"
    chmod +x "$ROOT_DIR/$OUTPUT_NAME"

    # Clean intermediate build directories to keep workspace pristine
    rm -rf "$ROOT_DIR/build" "$ROOT_DIR/dist" "$ROOT_DIR/$OUTPUT_NAME.spec"

    FILE_SIZE=$(du -h "$ROOT_DIR/$OUTPUT_NAME" | cut -f1)
    echo "======================================================================"
    echo "[✓] SUCCESS: Single-file binary created successfully!"
    echo "    - Output: $ROOT_DIR/$OUTPUT_NAME"
    echo "    - Format: $(file -b "$ROOT_DIR/$OUTPUT_NAME" | cut -d, -f1)"
    echo "    - Size:   $FILE_SIZE"
    echo "======================================================================"
    echo "You can now run it directly by double-clicking or executing:"
    echo "    ./$OUTPUT_NAME"
else
    echo "[-] Error: Build failed, binary not found in dist/"
    exit 1
fi

