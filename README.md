# Serial Patcher

> **Linux DTR/RTS Reset Shield & Control Panel**  
> Prevent unwanted MCU, gimbal, and development board reboots caused by serial connections on Linux.

---

## Overview

When opening a serial port on Linux, the kernel and userspace libraries (PySerial, QtSerialPort, ROS, gimbal tools) automatically assert **DTR/RTS** lines (pulling them LOW / 0V). On microcontrollers (STM32, ESP32, Arduino) and drone gimbals (Gremsy), `DTR` is hardwired to the hardware `RESET`/`NRST` pin, triggering continuous device reboots upon connect.

**Serial Patcher** (`v2.3`) solves this at the kernel level by applying an out-of-tree **Deep Patch** to Linux serial drivers (installed cleanly into `updates/serial-patcher/` with DKMS auto-rebuild and `/etc/modprobe.d/` reboot persistence). It exposes a live runtime parameter (`disable_dtr_rts`) under `/sys/module/<driver>/parameters/` to lock reset pins HIGH (3.3V) with 1 click without reconnecting USB or recompiling, plus a per-port sysfs `trigger_reset` interface (`/sys/class/tty/<tty>/device/trigger_reset`) for pulsing `DTR`/`RTS` even when a port is locked by another application.

---

## Highlights

- **Standalone Single Binary**: Self-contained ELF executable (`Serial_Patcher`). Zero setup required — runs on Ubuntu 22.04 / 24.04 and Debian 12 without pre-installed Python or PyQt6.
- **System Tray Companion**: Minimizes silently to system tray. Features a 2-line device/status header with Soft Halo Ring color dots, a **Switch Port** submenu for multi-device setups, and instant **Block Reset Pin** toggling via direct sysfs write (`<1ms`, with `pkexec` fallback).
- **DKMS & Reboot Persistence**: Automatically rebuilds patched modules on kernel updates via DKMS and persists `disable_dtr_rts` state across reboots via `/etc/modprobe.d/`.
- **Ultra-Low Overhead**: Zero-wakeup self-pipe Netlink hotplug (`UdevHotplugMonitor`), non-blocking async port-lock checks (`PortLockWorker` with `1.5s` `fuser` timeout), snapshot-deduplicated System Tray updates, and sub-millisecond hardware scans via pure Linux sysfs/udev cache.
- **Locked-Port Hardware Reset**: Sends deliberate hardware reset pulses via kernel sysfs (`trigger_reset` on `cp210x`, `ch341`, `ftdi_sio`, `pl2303`) even while `/dev/ttyUSB*` is exclusively locked (`TIOCEXCL`) by another application, falling back to `ioctl` when needed.
- **Live On/Off Toggle**: Switch between **Protected Mode** (DTR held HIGH) and **Flash/Bootloader Mode** (DTR asserts normally) instantly.
- **Safe Kernel Module Lifecycle**: Clean unbind/bind, `updates/serial-patcher/` isolation, and one-click restore to official Ubuntu/Debian stock driver.

---

## Quick Start

### 1. Run Standalone Executable (Recommended)
Simply double-click **`Serial_Patcher`** or run from terminal:
```bash
./Serial_Patcher
```

### 2. Run from Source (Development)
```bash
./scripts/run.sh
```

### 3. Rebuild Executable
```bash
./scripts/build.sh
# Or build a GLIBC 2.35 compatible binary inside Ubuntu 22.04 Docker:
./scripts/build_docker.sh
```

### 4. Run Verification Suite
```bash
./scripts/verify.sh
```

### 5. Headless CLI Usage
For automated CI or headless servers without a desktop display:
```bash
# Patch and install driver for connected adapter (e.g. cp210x, ftdi_sio)
sudo ./src/core/uart_kernel_patch.sh patch cp210x

# Enable reset protection (DTR held HIGH)
sudo ./src/core/uart_kernel_patch.sh toggle cp210x 1

# Disable reset protection (allow bootloader flashing)
sudo ./src/core/uart_kernel_patch.sh toggle cp210x 0

# Restore original Ubuntu factory driver
sudo ./src/core/uart_kernel_patch.sh restore cp210x
```

---

## Project Structure

```text
LinuxUART/
├── Serial_Patcher            # Standalone executable binary (PyInstaller)
├── README.md                 # Project documentation
├── USER_GUIDE.md             # End-user quick guide
├── AGENTS.md                 # AI assistant guidelines & invariants
├── MEMORY.md                 # Architecture Decision Records & persistent memory
├── Dockerfile.build          # Ubuntu 22.04 container for portable binary builds
├── requirements-dev.txt      # Development & test dependencies (pytest, pytest-cov)
├── docs/                     # Developer documentation
│   ├── ARCHITECTURE.md       # System design, layers, runtime & build flows
│   ├── API.md                # CLI, Python module & widget API reference
│   └── TROUBLESHOOTING.md    # Diagnostics & verified solutions
├── scripts/                  # Development, verification & build automation (auto-activates .venv/venv)
│   ├── run.sh                # Launch GUI from Python source
│   ├── verify.sh             # Strict verification gate (syntax, pytest, QTest, coverage)
│   ├── build.sh              # Package into standalone ELF binary via PyInstaller
│   ├── build_docker.sh       # Build release binary inside Ubuntu 22.04 container
│   ├── fetch_kernel_sources.sh # Download & verify offline driver snapshots
│   └── package_release.sh    # Create .tar.gz / .zip release archives
├── tests/                    # Automated unit, sandbox lifecycle & QTest regression suite
└── src/                      # Source code
    ├── core/                 # Kernel patch engine (uart_kernel_patch.sh, patch_driver.py)
    └── gui/                  # Modular PyQt6 control panel & tray companion
        ├── main.py           # Entry point, IPC, internal CLI helpers
        ├── gui.py            # Backwards-compatible entry wrapper
        ├── app.py            # Unified 2-card UI & state machine (`580x540`)
        ├── widgets.py        # SmoothButton, StatusPill, DriverPill, FooterProgressBar, paint_rounded_surface, draw_vector_icon, AnimatedToggle, PortComboBox, SettingCheckBox, PreferencesDialog, ConfirmDialog, CustomTitleBar
        ├── scanner.py        # Pure sysfs/udev scanner & netlink parser
        ├── workers.py        # CommandWorker, BatchCommandWorker, ResetWorker, PortLockWorker, UdevHotplugMonitor
        ├── tray.py           # HiDPI tray & status dot icon renderer + autostart manager
        ├── styles.py         # Unified Light Mode QSS & status badge helpers
        └── constants.py      # App metadata (v2.3), paths & config persistence
```

---

## Supported Hardware Adapters

| Chipset | Kernel Module | Common Devices |
| :--- | :--- | :--- |
| **Silicon Labs** | `cp210x` | CP2102, CP2102N, CP2104, NodeMCU, ESP32 DevKit |
| **FTDI** | `ftdi_sio` | FT232R, FT232H, FT2232H, Gremsy Gimbals, Pixhawk |
| **WCH** | `ch341` | CH340G, CH340C, CH341A, Arduino Nano clones |
| **Prolific** | `pl2303` | PL2303HX, PL2303TA, industrial serial converters |
| **USB CDC ACM** | `cdc_acm` | Native USB serial gadgets, STM32 VCP, Teensy, Raspberry Pi Pico |

---

## How the Deep Patch Works

Standard userspace `termios` flags (`CLOCAL`, `~HUPCL`) fail because the Linux kernel triggers the driver's `.dtr_rts()` callback during `tty_port_open()` before userspace gains control.

The **5-Layer Deep Patch** intervenes directly inside the kernel driver:
1. **Module Parameter**: Exposes `/sys/module/<driver>/parameters/disable_dtr_rts` for dynamic control.
2. **Port Open Interception**: Commands adapter hardware to lock DTR/RTS HIGH immediately upon port initialization.
3. **IOCTL Filter**: Intercepts `ioctl(TIOCMSET)` to strip `TIOCM_DTR` and `TIOCM_RTS` bits from userspace requests.
4. **Kernel Callback Override**: Neutralizes `.dtr_rts()` driver callbacks.
5. **Flow Control Safeguard**: Prevents `set_termios` from re-asserting modem control lines.

In addition, the 4 USB-serial drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`) expose write-only `/sys/class/tty/<tty>/device/trigger_reset` (udev `0222`) so hardware resets can be triggered directly from the kernel even while another application holds the port open.

---

## Documentation

- [USER_GUIDE.md](USER_GUIDE.md) — End-user quick start and GUI settings guide
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Layered architecture, runtime flows, and build pipeline
- [docs/API.md](docs/API.md) — CLI, Python module, and widget reference
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — Common errors, diagnostics, and fixes
- [AGENTS.md](AGENTS.md) — AI assistant operating guidelines

---

## License

GPL-2.0 / MIT
