# Architecture

This document describes the architecture, module boundaries, runtime flows, and build/verification pipeline of **Serial Patcher (`v2.3`)**.

---

## 1. System Overview

Serial Patcher prevents Linux USB-serial and CDC-ACM drivers from asserting `DTR`/`RTS` (pulling lines LOW) when opening or closing serial ports. It combines:

1. **Kernel Core (`src/core/`)**: A bash lifecycle orchestrator (`uart_kernel_patch.sh`) and a Python source transformer (`patch_driver.py`) that apply a 5-layer deep patch to Linux kernel serial drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`, `cdc_acm`), compile out-of-tree `.ko` modules, install them into `/lib/modules/$(uname -r)/updates/serial-patcher/`, register DKMS auto-rebuild, and persist runtime settings via `/etc/modprobe.d/`.
2. **PyQt6 Control Panel (`src/gui/`)**: A modular, single-instance desktop GUI and system tray companion running under unprivileged user permissions, elevating only kernel operations via `pkexec`.
3. **Build & Verification Automation (`scripts/`, `Dockerfile.build`)**: PyInstaller single-file ELF packaging (`Serial_Patcher`), Ubuntu 22.04 container builds (GLIBC 2.35 baseline), and an automated verification gate (`scripts/verify.sh`).

---

## 2. Layered Architecture

```mermaid
flowchart TD
    UI["GUI Layer (src/gui/app.py, widgets.py, styles.py, tray.py)"]
    IPC["Entry & Single-Instance IPC (src/gui/main.py)"]
    SCAN["Sysfs / Udev Scanner (src/gui/scanner.py)"]
    WORK["Worker Threads (src/gui/workers.py)"]
    PKEXEC["Privilege Boundary (pkexec env ...)"]
    CORE["Kernel Lifecycle Orchestrator (src/core/uart_kernel_patch.sh)"]
    TRANS["5-Layer Source Patcher (src/core/patch_driver.py)"]
    KERN["Linux Kernel / sysfs / modprobe.d / DKMS / udev"]

    IPC --> UI
    UI --> SCAN
    UI --> WORK
    UI -->|direct sysfs write fast-path| KERN
    WORK -->|patch / restore / toggle fallback| PKEXEC
    WORK -->|ResetWorker sysfs trigger_reset / ioctl| KERN
    WORK -->|UdevHotplugMonitor netlink + self-pipe| KERN
    PKEXEC --> CORE
    CORE --> TRANS
    CORE --> KERN
    SCAN -->|read-only sysfs & udev| KERN
```

### Layer Responsibilities

| Layer | Files | Responsibility |
| :--- | :--- | :--- |
| **Entry & IPC** | `src/gui/main.py`, `src/gui/gui.py` | Handles internal CLI helpers (`--internal-fetch`, `--internal-patch`), enforces single-instance GUI via `QLocalServer`/`QLocalSocket`, and launches `UARTShieldApp`. `gui.py` is a backwards-compatible entry wrapper. |
| **UI & State Machine** | `src/gui/app.py`, `src/gui/widgets.py`, `src/gui/styles.py` | Implements the fixed `580x540` frameless 2-card Light Mode UI (`#f1f5f9` canvas, `#dce3ec` hairline borders, `20px` left-aligned `CustomTitleBar`), device/patch state machine (`no_device`, `stock`, `inactive`, `active`, `operating`), custom vector-painted controls (`SmoothButton`, `StatusPill` with `0.75px` anti-aliased border and Emerald/Amber 100/300/800 palette, `DriverPill`, `FooterProgressBar`, `paint_rounded_surface`, `draw_vector_icon`, `AnimatedToggle` synced with `lbl_switch` `"Block Reset Pin"`, `PortComboBox`, `PortItemDelegate`, `SettingCheckBox`, `PreferencesDialog`, `ConfirmDialog`), `ACTIVITY LOG` header (`Copy` with transient `Copied` state, `Clear`, `135%` line height), concise timestamp-free 5-tag log formatting (`split_step_status`, `format_log_line` normalizing bare `Error` output to `[ERR]`), scrollbar-invariant `[OK]` tab alignment, and footer progress bar + braille spinner (`34px` main controls / `28px` footer actions). |
| **Hardware Discovery** | `src/gui/scanner.py` | Scans `/dev/ttyUSB*`, `/dev/ttyACM*`, and hardware-backed `/dev/ttyS*` ports, reads `/sys/class/tty` and `/run/udev/data`, checks `disable_dtr_rts` sysfs parameter state, checks `updates/serial-patcher/` overrides, detects port locks via `fuser` (`timeout=1.5`), and parses Netlink uevents. |
| **Async Workers** | `src/gui/workers.py` | Runs `pkexec` commands off the UI thread (`CommandWorker`, `BatchCommandWorker`), executes hardware reset pulses (`ResetWorker` sysfs-first with `ioctl` fallback), probes port locks off the UI thread (`PortLockWorker` with `request_id` stale-result guard), and listens to `NETLINK_KOBJECT_UEVENT` via self-pipe zero-wakeup `select()` (`UdevHotplugMonitor`). |
| **Tray & Autostart** | `src/gui/tray.py` | Renders HiDPI tray icons (`make_tray_icon`) with status pips, renders Soft Halo Ring menu status dots (`make_status_dot_icon` preserving color vibrancy in `QIcon.Mode.Disabled`), drives silent tray quick actions (avoids `showMessage()` SNI status glitches), deduplicates tray/submenu updates via snapshot comparison (`_tray_last_snapshot`, `_tray_switch_last_snapshot`), builds the 2-line device/status header and `Switch Port` submenu, and manages `~/.config/autostart/serial-patcher.desktop`. |
| **Config & Paths** | `src/gui/constants.py` | Defines metadata (`APP_VERSION = "v2.3"`), resolves `CORE_SCRIPT` for source and PyInstaller (`sys._MEIPASS`) execution, loads/saves `~/.config/serial-patcher/config.json`, and calls `malloc_trim(0)`. |
| **Kernel Core** | `src/core/uart_kernel_patch.sh`, `src/core/patch_driver.py` | Resolves kernel source (bundled snapshots, `apt-get source`, or `git.kernel.org`), applies driver patches, builds `.ko`, unbinds/rebinds USB interfaces safely, installs DKMS + modprobe/udev persistence, and toggles `/sys/module/<driver>/parameters/disable_dtr_rts`. |

---

## 3. Core Kernel Patching Architecture

Standard userspace `termios` flags (`CLOCAL`, `~HUPCL`) cannot stop reset pulses because Linux drivers assert DTR/RTS inside kernel callbacks before userspace gains full control, and userspace serial libraries issue `ioctl(TIOCMSET)` / `ioctl(TIOCMBIS)` on open.

`src/core/patch_driver.py` injects a runtime-configurable `disable_dtr_rts` module parameter (`bool`, mode `0644`, default `true`) and patches driver paths:

1. **Module Parameter**: Exposes `/sys/module/<driver>/parameters/disable_dtr_rts`.
2. **Port Open Override**: Forces DTR/RTS inactive (`HIGH` / 3.3V) during open (e.g., `cp210x_open`).
3. **IOCTL Interception**: Clears `TIOCM_DTR | TIOCM_RTS` from `set` and moves them to `clear` in `tiocmset` / `update_mctrl`.
4. **`.dtr_rts` Callback Override**: Forces DTR/RTS inactive on open/close callbacks while `disable_dtr_rts` is enabled.
5. **Flow Control Safeguard**: Prevents flow control updates (e.g., `cp210x_set_flow_control`) from re-asserting DTR/RTS.

### Driver Installation & Persistence

`src/core/uart_kernel_patch.sh` manages lifecycle via:
- **Override location**: `/lib/modules/<kver>/updates/serial-patcher/` (takes precedence over stock `kernel/drivers/usb/...` via `depmod -a`).
- **DKMS registration**: Registers source under `/usr/src/` so kernel upgrades automatically rebuild patched drivers.
- **Boot persistence**: Writes `/etc/modprobe.d/serial-patcher-<module>.conf` (`options <module> disable_dtr_rts=1|0`).
- **Sysfs permissions & `trigger_reset`**: Installs udev rules (`99-serial-patcher.rules`) and sets `0666` on `disable_dtr_rts`. For the 4 `usb-serial` drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`; `cdc_acm` intentionally excluded), `patch_driver.py` also injects `DEVICE_ATTR_WO(trigger_reset)` (`0200` in C) wired in `port_probe`/`port_remove`, and `uart_kernel_patch.sh` + udev (`ttyUSB*`) apply `chmod 0222` so unprivileged users can pulse `DTR`/`RTS` via `/sys/class/tty/<tty>/device/trigger_reset` even while the port is open.

---

## 4. GUI Runtime Flows

### 4.1 Startup & Single-Instance IPC

```mermaid
sequenceDiagram
    participant User
    participant Main as src/gui/main.py
    participant IPC as QLocalSocket / QLocalServer
    participant App as UARTShieldApp

    User->>Main: Launch ./Serial_Patcher or ./scripts/run.sh
    Main->>Main: _handle_internal_cli() (--internal-fetch / --internal-patch)
    Main->>IPC: Connect to serial_patcher_ipc_<uid>
    alt Existing instance running
        IPC-->>Main: Connected
        Main->>IPC: Write "SHOW\n"
        IPC->>App: Existing instance _show_window()
        Main-->>User: Exit(0)
    else Primary instance
        Main->>IPC: Listen on serial_patcher_ipc_<uid>
        Main->>App: Instantiate UARTShieldApp(start_minimized)
        App->>App: Start UdevHotplugMonitor + initial refresh_devices()
    end
```

### 4.2 Device Discovery & Filtering

1. `UdevHotplugMonitor` listens to `AF_NETLINK` (`NETLINK_KOBJECT_UEVENT = 15`) paired with a non-blocking `os.pipe()` wakeup fd (zero wakeups when idle, thread-owned cleanup on `stop()`) and emits `device_changed(action, devname)` when `parse_netlink_uevent()` detects `tty` or `usb` `add`/`remove` events.
2. `UARTShieldApp` debounces hotplug events (`150 ms` `QTimer`) and calls `refresh_devices()`, which dispatches `PortLockWorker` asynchronously with a monotonic `request_id` + port check to avoid blocking the UI thread if `fuser` is slow.
3. `list_serial_ports("/dev", self.config.get("port_filters"))` filters ports by user preferences (`usb`, `acm`, `serial`):
   - `ttyUSB*`: included when `port_filters["usb"]` is `True` (default `True`).
   - `ttyACM*`: included when `port_filters["acm"]` is `True` (default `False`).
   - `ttyS<N>`: included when `port_filters["serial"]` is `True` (default `False`) **and** `_has_real_serial_hardware()` confirms `/sys/class/tty/<port>/device/driver` exists and `/sys/class/tty/<port>/type != "0"`.
4. `PreferencesDialog` is a frameless modal rounded card (`#preferences_card`, `460px` card width) with a dimmed `_BackdropOverlay` and three flat divider-separated sections (`HARDWARE PIN ROLE MAPPING`, `PORT FILTER`, `SYSTEM STARTUP`). It enforces that at least one filter checkbox remains enabled: when only 1 filter is checked, it disables that checkbox (`setEnabled(False)`, dimmed state, `ArrowCursor`, and tooltip `"At least one port filter must remain enabled"`).

### 4.3 Live Shield Toggle (Direct Sysfs Fast-Path & `pkexec` Fallback)

When the user toggles the main `AnimatedToggle` switch (`Space` or click) or the tray **Block Reset Pin** action, `_on_switch_toggled()` in `src/gui/app.py`:
1. Attempts a direct Python file write (`"Y"` or `"N"`) to `/sys/module/<driver>/parameters/disable_dtr_rts` first (`<1 ms`, zero password prompts when the `0666` udev rule installed by `uart_kernel_patch.sh` is active).
2. Re-reads `read_driver_shield_state(driver)` and updates the UI badges, switch, and tray state immediately on success.
3. On `PermissionError` or `OSError`, falls back to `CommandWorker` invoking `pkexec env ... uart_kernel_patch.sh toggle <driver> <1|0>` asynchronously.

### 4.4 Hardware Reset Sequence (`ResetWorker`)

When the user triggers **Reset Device** (button, tray action, or `Ctrl+T`), `ResetWorker`:
1. Reads `dtr_role` and `rts_role` from user config (`DEFAULT_CONFIG`: `dtr_role="Reset"`, `rts_role="Boot"`).
2. **Sysfs-First Fast Path**: If `/sys/class/tty/<tty>/device/trigger_reset` exists (patched `usb-serial` drivers), writes `"dtr"` or `"rts"` directly to that sysfs file (`0222`). This pulses hardware lines inside the kernel even when the port is exclusively locked (`TIOCEXCL`)—without disarming `disable_dtr_rts` or prompting for `pkexec`.
3. **IOCTL Fallback**: Otherwise (e.g., `cdc_acm`, stock drivers, or drivers patched before `v2.2`), temporarily sets `disable_dtr_rts` to `"N"` if active (falling back to `pkexec tee` on `PermissionError`), opens the TTY with `O_RDWR | O_NONBLOCK | O_NOCTTY`, pulses Reset via `fcntl.ioctl` (`TIOCMBIC`/`TIOCMBIS`) for `150 ms` while holding Boot inactive, and re-arms `disable_dtr_rts` to `"Y"` in `finally`. On `EBUSY`, logs `[INFO] Port busy — rebuild driver for sysfs reset`.

---

## 5. Build, Verification, and Packaging

| Script / File | Purpose |
| :--- | :--- |
| `scripts/run.sh` | Automatically activates local `.venv`/`venv` if present and launches `python3 src/gui/main.py "$@"`. |
| `scripts/verify.sh` | Automatically activates local `.venv`/`venv` if present, runs `bash -n`, `python3 -m compileall`, `pytest tests/ -v` under `QT_QPA_PLATFORM=offscreen` (with `--cov=src/core --cov=src/gui --cov-fail-under=65` if `pytest-cov` is installed), and optionally (`--build`) builds and smoke-tests `Serial_Patcher`. |
| `scripts/build.sh` | Automatically activates local `.venv`/`venv` if present and packages `src/gui/main.py` via PyInstaller (`--onefile --windowed`) bundling `src/core/uart_kernel_patch.sh`, `src/core/patch_driver.py`, and optional `src/core/bundled_drivers/` into `./Serial_Patcher`. |
| `scripts/build_docker.sh` | Builds `Dockerfile.build` (`ubuntu:22.04`, GLIBC 2.35), fetches bundled driver snapshots if missing, compiles `./Serial_Patcher`, and packages release archives. |
| `scripts/fetch_kernel_sources.sh` | Downloads and patch-verifies upstream driver sources (`5.15`, `6.1`, `6.6`, `6.8`, `6.12`, `7.0`) into `src/core/bundled_drivers/`. |
| `scripts/package_release.sh` | Packages `./Serial_Patcher` and `USER_GUIDE.md` into `release/Serial-Patcher-<version>-linux-x86_64.{tar.gz,zip}` and generates `checksums-<version>.txt`. |
| `.github/workflows/ci.yml` | Runs `scripts/verify.sh` on `ubuntu-22.04` and `ubuntu-24.04` for pushes and PRs to `main` and `v2`. |

---

## 6. Key Design Decisions & Constraints

- **Privilege Separation (Verified)**: The GUI never runs as root; only `CommandWorker` / `BatchCommandWorker` (and `ResetWorker._write_param` fallback) invoke `pkexec`. Running PyQt6 GUI directly under `sudo` breaks X11/Wayland session access.
- **Zero-Subprocess Steady-State Scanning (Verified)**: `scanner.py` reads `/dev`, `/sys/class/tty`, `/sys/module`, and `/run/udev/data` directly in Python, spawning external tools only for `fuser` lock checks or optional `udevadm` fallback.
- **Fixed Frameless Window (Verified)**: `UARTShieldApp` uses `Qt.WindowType.FramelessWindowHint` + `WA_TranslucentBackground` with fixed geometry (`580x540`), `#f1f5f9` canvas background, `#dce3ec` hairline borders, and a custom title bar (`CustomTitleBar` with `20px` left margin and Close `✕` button only).
- **Subpixel Anti-Aliased Vector Controls & Hybrid Footer Progress (Verified)**: `SmoothButton`, `PortComboBox`, `StatusPill`, `DriverPill`, and `FooterProgressBar` paint rounded surfaces, borders, or vector glyphs (`draw_vector_icon()`) directly via `QPainter` (`paint_rounded_surface()` with subpixel inset) over transparent QSS borders (`border: 1px solid transparent; outline: none;`), eliminating Qt6 QSS rounded-corner aliasing, keeping `StatusPill` borders subtle (`0.75px`, Emerald/Amber 100/300/800), unifying button/combo hover/focus on a neutral Slate palette (`#f1f5f9` fill, `#94a3b8` `1.0px` border), and driving the `220x5px` footer gradient+shimmer bar in Hybrid mode (`indeterminate` while awaiting `pkexec`/quick tasks, transitioning via `parse_step_progress()` to `[x/y]` determinate steps alongside the `100ms` braille spinner).
- **Non-Blocking Runtime & Tray Dedup (Verified)**: `PortLockWorker` probes `fuser` (`1.5s` timeout) off the UI thread, `UdevHotplugMonitor` sleeps cleanly on `select([sock, wake_r])`, and `_update_tray()` / `_update_tray_switch_menu()` skip redundant DBus/menu updates when snapshot tuples are unchanged.
- **Secure Boot Constraint (Verified)**: `check_secure_boot()` in `uart_kernel_patch.sh` blocks patching if `mokutil --sb-state` reports Secure Boot enabled, because unsigned out-of-tree `.ko` modules cannot be loaded by the kernel.
