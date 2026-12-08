# Troubleshooting

This guide documents verifiable failure modes, diagnostic steps, and solutions grounded in **Serial Patcher** source code and tests.

---

## 1. Secure Boot Blocks Driver Patching

### Symptoms
- `uart_kernel_patch.sh patch ...` fails during `check_secure_boot()`.
- `status` reports `Secure Boot: SecureBoot enabled`.

### Possible Causes
- UEFI Secure Boot rejects loading unsigned out-of-tree `.ko` kernel modules compiled locally on the machine.

### Diagnosis
Run:
```bash
./src/core/uart_kernel_patch.sh status
```
or check directly:
```bash
mokutil --sb-state
```

### Solution
- Disable Secure Boot in your UEFI/BIOS firmware settings, then re-run **Patch Driver** or `sudo ./src/core/uart_kernel_patch.sh patch <module>`.

---

## 2. Missing Kernel Headers or Build Toolchain

### Symptoms
- Patching fails in `check_deps()` or `build_module()`.
- `./src/core/uart_kernel_patch.sh status` reports `Headers: no`.

### Possible Causes
- `linux-headers-$(uname -r)`, `gcc`, `make`, or `dkms` is not installed.

### Diagnosis
Check `/lib/modules/$(uname -r)/build` and `status` output:
```bash
ls -d "/lib/modules/$(uname -r)/build"
./src/core/uart_kernel_patch.sh status
```

### Solution
Install kernel headers and build tools on Ubuntu/Debian:
```bash
sudo apt-get update
sudo apt-get install -y linux-headers-"$(uname -r)" build-essential dkms
```

---

## 3. Port Locked by Another Process (`rmmod` / Patch / Restore Blocked)

### Symptoms
- GUI displays the `Port in use` warning banner and disables **Patch Driver** / **Restore** when a port is busy.
- `uart_kernel_patch.sh` fails to unload the kernel module during `unload_module_safely()`.

### Possible Causes
- A serial monitor, IDE, ROS node, or terminal emulator (e.g., `minicom`, `picocom`, `screen`, `putty`, VS Code Serial Monitor, Arduino IDE) holds an open file descriptor on `/dev/ttyUSB*` or `/dev/ttyACM*`.

### Diagnosis
Check which process holds the port (matching `scanner.check_port_lock()`):
```bash
fuser /dev/ttyUSB0
ps -p "$(fuser /dev/ttyUSB0 2>/dev/null | awk '{print $1}')" -o pid,comm
```

### Solution
- Close the application using the serial port, click the refresh button (**↻**) or press **F5**, and retry **Patch Driver** or **Restore**.

---

## 4. Target Serial Port Does Not Appear in Dropdown

### Symptoms
- Device is plugged in, but the port dropdown shows no device (`NO DEVICE`) or omits `/dev/ttyACM*` / `/dev/ttyS*`.

### Possible Causes
- **Port Filter** in **Settings** (`Ctrl+,`) disables `ACM (ttyACM*)` or `Serial (ttyS*)` by default (`usb: True, acm: False, serial: False` in `DEFAULT_CONFIG`).
- For `/dev/ttyS*`, `_has_real_serial_hardware()` hides virtual/unbound kernel TTY nodes whose `/sys/class/tty/<port>/device/driver` does not exist or whose `type` is `0`.

### Diagnosis
1. Open **Settings** (`Ctrl+,`) → **Port Filter** and verify which checkboxes are checked.
2. Inspect `/dev` and sysfs:
   ```bash
   ls -l /dev/ttyUSB* /dev/ttyACM* 2>/dev/null
   ls -la /sys/class/tty/ttyS0/device/driver 2>/dev/null
   ```

### Solution
- Enable `ACM (ttyACM*)` or `Serial (ttyS*)` in **Settings** → **Port Filter** and click **Save Settings**. The main window immediately triggers `refresh_devices()`.
- Note: The last remaining checked filter cannot be unchecked (it becomes disabled/dimmed with tooltip `"At least one port filter must remain enabled"`).

---

## 5. Hardware Reset Does Nothing or Enters Bootloader Mode

### Symptoms
- Clicking **Reset Device** (`Ctrl+T`) fails, logs `[ERR] Reset <port>: ...` (or `[INFO] Port busy — rebuild driver for sysfs reset`), or puts an MCU into bootloader mode instead of normal run mode.

### Possible Causes
- Current user lacks write permission to `/sys/class/tty/<tty>/device/trigger_reset` or `/dev/ttyUSB*` / `/dev/ttyACM*` (udev rule not reloaded or user not in `dialout` group).
- Driver was patched on an older release (`v2.0` / `v2.1`) before sysfs `trigger_reset` existed, and another process currently holds the port (`EBUSY` on `ioctl`).
- The active adapter uses `cdc_acm` (which intentionally excludes kernel sysfs `trigger_reset` and uses `ioctl`).
- **Pin Mapping** (`dtr_role` / `rts_role`) does not match the board's wiring.
- On the `ioctl` fallback path, `ResetWorker` could not temporarily write `"N"` to `/sys/module/<driver>/parameters/disable_dtr_rts` (and `pkexec tee` was cancelled or failed).

### Diagnosis
Check sysfs `trigger_reset` presence/permissions, port permissions, and user groups:
```bash
ls -l /sys/class/tty/ttyUSB0/device/trigger_reset 2>/dev/null
ls -l /dev/ttyUSB0
groups
```
Check current `disable_dtr_rts` value:
```bash
cat /sys/module/<driver>/parameters/disable_dtr_rts
```

### Solution
- If resetting a locked `ttyUSB*` port reports `Port busy — rebuild driver for sysfs reset`, right-click **Patch Driver** → **Force Rebuild Driver** (or run `sudo ./src/core/uart_kernel_patch.sh patch <driver> -y`) so the kernel driver exposes `/sys/class/tty/<tty>/device/trigger_reset` (`0222`).
- For `cdc_acm` (`ttyACM*`) or stock drivers, close the application holding the port before resetting, or add your user to `dialout` (re-login required):
  ```bash
  sudo usermod -aG dialout "$USER"
  ```
- Open **Settings** (`Ctrl+,`) → **Hardware Pin Role Mapping** and verify which line (`DTR Line:` or `RTS Line:`) is mapped to `Reset` vs `Boot`.

---

## 6. `pkexec` Authentication Cancelled or Fails

### Symptoms
- Core operation aborts quietly with status bar message `Cancelled` (when polkit returns exit code `126` or `127`) or logs `[ERR] ... Failed (exit code ...)`.

### Possible Causes
- The polkit authentication dialog was dismissed (`126`) or `pkexec` was unavailable (`127`).
- Running the GUI itself under `sudo` can break desktop display/polkit integration.

### Solution
- Always launch `./Serial_Patcher` or `./scripts/run.sh` as your normal desktop user and enter your password when `pkexec` prompts.
- For headless/SSH environments without a polkit agent, use the CLI directly:
  ```bash
  sudo ./src/core/uart_kernel_patch.sh patch cp210x -y
  ```

---

## 7. Qt Offscreen / XCB Missing Libraries in CI or Docker

### Symptoms
- Running `scripts/verify.sh` or `Serial_Patcher` fails with `Could not load the Qt platform plugin "xcb"` or missing `libGL.so.1` / `libxkbcommon-x11.so.0`.

### Diagnosis
Inspect `Dockerfile.build` and `.github/workflows/ci.yml` for required runtime libraries.

### Solution
Install the required system libraries on Ubuntu/Debian:
```bash
sudo apt-get install -y --no-install-recommends \
  libgl1 libegl1 libxkbcommon-x11-0 libxcb-cursor0 \
  libxcb-icccm4 libxcb-keysyms1 libxcb-shape0
```
For headless test runs, set `QT_QPA_PLATFORM=offscreen` (handled automatically by `scripts/verify.sh`).

---

## 8. Local Verification Gate (`compileall` PermissionError or Non-Root Core Test Failure)

### Symptoms
- `./scripts/verify.sh` fails at `[2/4] Compiling Python modules (compileall)` with `PermissionError: [Errno 13] Permission denied: 'tests/__pycache__/...'`.
- Running `tests/test_core_lifecycle.py::test_sandbox_toggle_and_modprobe_persistence` as a non-root user fails with exit code `1` from `uart_kernel_patch.sh toggle`.

### Possible Causes
- A previous `sudo` or Docker container run created `tests/__pycache__` owned by `root:root`.
- `uart_kernel_patch.sh toggle` enforces `[ "$(id -u)" -ne 0 ]` inside `main()`, so `test_sandbox_toggle_and_modprobe_persistence` requires root UID even when `LSP_ROOT_PREFIX` is set.

### Diagnosis
Check ownership of `tests/__pycache__`:
```bash
ls -ld tests/__pycache__
```

### Solution
- Remove the root-owned cache directory so `scripts/verify.sh` can write `.pyc` files cleanly:
  ```bash
  sudo rm -rf tests/__pycache__
  ```
- Or run the GUI/unit pytest suites read-only without writing bytecode or pytest cache:
  ```bash
  PYTHONDONTWRITEBYTECODE=1 QT_QPA_PLATFORM=offscreen .venv/bin/pytest -p no:cacheprovider \
    tests/test_gui_qtest.py tests/test_gui_state_machine.py tests/test_tray_and_workers.py \
    tests/test_scanner.py tests/test_patch_driver.py -v
  ```
- Run `test_sandbox_toggle_and_modprobe_persistence` in a root/Docker test environment where `id -u == 0`.
