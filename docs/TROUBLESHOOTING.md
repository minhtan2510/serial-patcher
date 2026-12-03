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
- GUI displays a warning banner and disables **Patch Driver** / **Restore** when a port is busy.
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
- Close the application using the serial port, click **Scan Ports** (`F5`), and retry **Patch Driver** or **Restore**.

---

## 4. Target Serial Port Does Not Appear in Dropdown

### Symptoms
- Device is plugged in, but **Connected Serial Port** shows no device or omits `/dev/ttyACM*` / `/dev/ttyS*`.

### Possible Causes
- **Port Filter** in **Settings** (`Ctrl+,`) disables `ACM (ttyACM*)` or `Serial (ttyS*)` by default (`usb: True, acm: False, serial: False` in `DEFAULT_CONFIG`).
- For `/dev/ttyS*`, `_has_real_serial_hardware()` hides virtual/unbound kernel TTY nodes whose `/sys/class/tty/<port>/device/driver` does not exist or whose `type` is `0`.

### Diagnosis
1. Open **⚙ Settings** (`Ctrl+,`) → **Port Filter** and verify which checkboxes are checked.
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
- Clicking **Reset Device** (`Ctrl+T`) fails, logs `[ERROR] Hardware reset failed: ...`, or puts an MCU into bootloader mode instead of normal run mode.

### Possible Causes
- Current user lacks write permission to `/dev/ttyUSB*` / `/dev/ttyACM*` (not in `dialout` group).
- **Pin Mapping** (`dtr_role` / `rts_role`) does not match the board's wiring.
- `ResetWorker` could not temporarily write `"N"` to `/sys/module/<driver>/parameters/disable_dtr_rts` (and `pkexec tee` was cancelled or failed).

### Diagnosis
Check port permissions and user groups:
```bash
ls -l /dev/ttyUSB0
groups
```
Check current `disable_dtr_rts` value:
```bash
cat /sys/module/<driver>/parameters/disable_dtr_rts
```

### Solution
- Add your user to `dialout` (re-login required):
  ```bash
  sudo usermod -aG dialout "$USER"
  ```
- Open **⚙ Settings** (`Ctrl+,`) → **Pin Mapping** and verify which line (`DTR` or `RTS`) is mapped to `Reset` vs `Boot`.

---

## 6. `pkexec` Authentication Cancelled or Fails

### Symptoms
- Log shows `[CANCEL] ... cancelled by user.` (exit code `126` or `127`) or `Failed (exit code ...)`.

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
