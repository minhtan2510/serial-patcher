#!/usr/bin/env bash
# ==============================================================================
# fetch_kernel_sources.sh — Download & verify offline driver source snapshots
#
# Populates src/core/bundled_drivers/<branch>/ for popular kernel branches so
# Linux_Serial_Patcher can patch USB-serial drivers offline when git.kernel.org
# is unreachable (assuming target has linux-headers and build-essential).
# ==============================================================================

set -euo pipefail

ROOT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
OUT_BASE="$ROOT_DIR/src/core/bundled_drivers"
PATCH_SCRIPT="$ROOT_DIR/src/core/patch_driver.py"
BASE_URL="https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain"

BRANCHES=("5.15" "6.1" "6.6" "6.8" "6.12" "7.0")

# Module specs: "<module>:<srcdir>:<filestem>:<extra_comma_list>"
SPECS=(
    "cp210x:drivers/usb/serial:cp210x:"
    "ch341:drivers/usb/serial:ch341:"
    "ftdi_sio:drivers/usb/serial:ftdi_sio:ftdi_sio.h,ftdi_sio_ids.h"
    "pl2303:drivers/usb/serial:pl2303:pl2303.h"
    "cdc_acm:drivers/usb/class:cdc-acm:cdc-acm.h"
)

fetch_url()
{
    local url="$1"
    local dest="$2"
    if [ -x /usr/bin/curl ]; then
        /usr/bin/curl -sSf "$url" -o "$dest"
    else
        python3 - "$url" "$dest" <<'PY'
import sys, urllib.request
req = urllib.request.Request(sys.argv[1], headers={"User-Agent": "Linux-Serial-Patcher/1.6.0"})
with urllib.request.urlopen(req, timeout=30) as resp:
    data = resp.read()
with open(sys.argv[2], "wb") as f:
    f.write(data)
PY
    fi
}

TMP_CHECK=$(mktemp -d /tmp/verify_bundled_drivers.XXXXXX)
trap 'rm -rf "$TMP_CHECK"' EXIT

for br in "${BRANCHES[@]}"; do
    echo "[*] Fetching kernel v${br} driver sources..."
    br_dir="$OUT_BASE/$br"
    mkdir -p "$br_dir"

    for spec in "${SPECS[@]}"; do
        IFS=':' read -r mod srcdir stem extras <<< "$spec"
        c_file="$br_dir/${stem}.c"
        fetch_url "${BASE_URL}/${srcdir}/${stem}.c?h=v${br}" "$c_file"

        # Verify patch_driver.py works cleanly on this snapshot
        cp "$c_file" "$TMP_CHECK/${stem}.c"
        if ! python3 "$PATCH_SCRIPT" "$mod" "$TMP_CHECK/${stem}.c" >/dev/null; then
            echo "[-] ERROR: patch_driver.py failed on v${br} ${stem}.c" >&2
            exit 1
        fi

        if [ -n "$extras" ]; then
            IFS=',' read -ra extra_arr <<< "$extras"
            for ex in "${extra_arr[@]}"; do
                fetch_url "${BASE_URL}/${srcdir}/${ex}?h=v${br}" "$br_dir/${ex}" || true
            done
        fi
    done
    echo "    [OK] v${br} verified (5 drivers)"
done

echo "[+] All bundled driver sources saved to $OUT_BASE"
