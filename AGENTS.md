# AGENTS.md — Operating Guidelines for AI Assistants

This document provides essential instructions, architectural boundaries, coding conventions, and operational workflows for any AI coding assistant working on the **Serial Patcher** (`LinuxUART`) repository.

For detailed developer documentation, see:
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/API.md](docs/API.md)
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)

---

## 1. Project Purpose & Scope

The **Serial Patcher** (`v2.3`) repository provides a kernel-level solution to prevent Ubuntu/Debian Linux and userspace applications from asserting `DTR`/`RTS` (pulling them LOW / 0V) when opening serial ports. This prevents connected hardware (such as Gremsy gimbals, STM32, ESP32, and Arduino boards) from experiencing unwanted resets triggered through hardware `RESET`/`NRST` lines.

---

## 2. Directory Layout & Invariance Rules

```text
LinuxUART/
├── Serial_Patcher               # Standalone PyInstaller ELF executable
├── AGENTS.md                    # Agent operational handbook (this file)
├── README.md                    # Project overview & quick start
├── USER_GUIDE.md                # End-user quick guide
├── MEMORY.md                    # Long-term architectural context & ADRs
├── Dockerfile.build             # Ubuntu 22.04 (GLIBC 2.35) build container
├── requirements-dev.txt         # Test dependencies (pytest, pytest-cov)
├── docs/                        # Developer documentation
│   ├── ARCHITECTURE.md
│   ├── API.md
│   └── TROUBLESHOOTING.md
├── scripts/
│   ├── run.sh                   # Launch GUI from Python source
│   ├── verify.sh                # Strict verification gate (syntax, pytest, QTest, coverage)
│   ├── build.sh                 # Package standalone ELF binary via PyInstaller
│   ├── build_docker.sh          # Build release binary inside Ubuntu 22.04 container
│   ├── fetch_kernel_sources.sh  # Fetch & verify offline driver snapshots
│   └── package_release.sh       # Create .tar.gz / .zip release archives
├── tests/                       # Automated unit, sandbox lifecycle & QTest regression suite
└── src/
    ├── core/                    # CORE DRIVER ENGINE
    │   ├── patch_driver.py      # 5-layer deep patch code transformer
    │   └── uart_kernel_patch.sh # Kernel build, updates/ & DKMS install, modprobe.d persistence
    └── gui/                     # MODULAR PYQT6 USER INTERFACE
        ├── main.py              # Entry point, single-instance IPC, internal CLI helpers
        ├── gui.py               # Backwards-compatible entry wrapper
        ├── app.py               # Unified 2-card UI & state machine (UARTShieldApp)
        ├── widgets.py           # SmoothButton, StatusPill, DriverPill, FooterProgressBar, paint_rounded_surface, draw_vector_icon, AnimatedToggle, PortComboBox, SettingCheckBox, PreferencesDialog, ConfirmDialog, CustomTitleBar
        ├── scanner.py           # Pure sysfs/udev scanner & Netlink uevent parser
        ├── workers.py           # CommandWorker, BatchCommandWorker, ResetWorker, PortLockWorker, UdevHotplugMonitor
        ├── tray.py              # HiDPI tray & status dot icon renderer + autostart manager
        ├── styles.py            # Unified Light Mode QSS & status badge helpers
        └── constants.py         # App metadata (v2.3), paths & config persistence
```

### Critical Invariance Rules
1. **Core Protection**: Files in `src/core/` (`uart_kernel_patch.sh` and `patch_driver.py`) are verified against real kernel driver workflows. **Do not modify `src/core/uart_kernel_patch.sh` or `src/core/patch_driver.py`** unless the user explicitly requests changes to core logic.
2. **Script Placement**: Operational scripts live under `scripts/` (e.g., `scripts/run.sh`, `scripts/verify.sh`, `scripts/build.sh`). Keep the repository root clean.
3. **Preserve Git History**: Use `git mv` when renaming or moving tracked files.
4. **Pre-Implementation Clarification & Confirmation**: Before executing any implementation request (code, UI, architecture, or documentation changes — excluding pure theoretical/lookup questions or explicit single-line typo/bug fixes):
   - Do **not** implement immediately. First analyze the request and explore relevant files.
   - Follow the `/grill-me` workflow using `ask_question` **one question at a time** (with a recommended answer) until all requirements and design decisions are completely clear.
   - Once requirements are clear, present a concise summary of what you understood and **wait for the user's explicit confirmation** before editing files or running implementation steps.
5. **Git & Delivery Hygiene**:
   - After implementing changes and rebuilding `./Serial_Patcher`, keep the working tree uncommitted for visual review unless the user explicitly asks to commit.
   - **Never** run `git push` (branches or tags) automatically unless explicitly instructed by the user.

---

## 3. Communication & Code Standards

### Language
- **User Explanations**: Vietnamese (`Tiếng Việt`).
- **Code & Identifiers**: English.
- **Code Comments**: English.
- **Doxygen Documentation**: English (`@brief`, `@param`, `@return`).

### Code Style
- **C/C++**: BSD/Allman style formatting (opening brace `{` on its own line for functions, control structures, and blocks).
- **Python**: Clean PEP 8 style, type hints where helpful, and Doxygen-style docstrings for new/modified public functions and classes.
- **GUI Framework & Styling**: **PyQt6** (`Fusion` style) with a **Unified Light Mode** palette (`src/gui/styles.py`), frameless 2-card fixed window (`580x540`, `FramelessWindowHint` + `WA_TranslucentBackground`, Close `✕` button only), custom frameless modals (`PreferencesDialog` and `ConfirmDialog` with `_BackdropOverlay`), anti-aliased `QPainter` controls (`SmoothButton`, `PortComboBox` with Slate hover/focus palette), and high-contrast Light Mode text/borders (`#334155`, `#0f172a`, `#cbd5e1`).

---

## 4. Workflows & Command Reference

### Launching & Verifying
```bash
# Launch GUI from source
./scripts/run.sh

# Strict verification gate (bash -n, compileall, pytest + QTest offscreen, coverage >= 65%)
./scripts/verify.sh

# Verification gate + PyInstaller binary build & smoke check
./scripts/verify.sh --build

# Build GLIBC 2.35 compatible release binary via Docker/Podman
./scripts/build_docker.sh
```

### Direct CLI Core Operations
```bash
# Check status of installed patches and active driver parameters
./src/core/uart_kernel_patch.sh status

# Patch cp210x driver (locks DTR/RTS High)
sudo ./src/core/uart_kernel_patch.sh patch cp210x -y

# Live toggle protection without reloading driver (1 = Shield Active, 0 = Inactive)
sudo ./src/core/uart_kernel_patch.sh toggle cp210x 1
sudo ./src/core/uart_kernel_patch.sh toggle cp210x 0

# Restore factory stock driver
sudo ./src/core/uart_kernel_patch.sh restore cp210x -y
```

---

## 5. Technical Context & Gotchas

1. **Root Elevation (`pkexec`)**:
   - The GUI runs as a normal desktop user and elevates only `src/core/uart_kernel_patch.sh` commands (or `ResetWorker._write_param` fallback) via `pkexec`.
   - Never launch the GUI directly with `sudo`, as running Qt desktop apps as root breaks X11/Wayland session integration.
2. **Device Unbinding Quirks**:
   - `rmmod` fails if a serial port is open in userspace. `unload_module_safely()` in `uart_kernel_patch.sh` unbinds USB interfaces prior to unloading, and `scanner.check_port_lock()` warns in the GUI if `fuser` detects an active lock.
3. **Settings & Port Filter Guard**:
   - `PreferencesDialog` enforces at least one checked port filter (`USB`, `ACM`, `Serial`): when only one filter remains checked, it is disabled/dimmed (`setEnabled(False)`) and `PreferencesDialog._on_filter_toggled()` also guards against programmatic unchecking.
4. **Anti-Aliased `QPainter` Controls, Slate Hover Palette & Frameless Modals**:
   - `SmoothButton`, `PortComboBox`, and `StatusPill` (`src/gui/widgets.py`) paint rounded surfaces and borders directly in `paintEvent()` via `paint_rounded_surface()` with subpixel inset, ending the background `QPainter` (`painter.end()`) before calling `super().paintEvent(event)`.
   - Keep `StatusPill` on `BORDER_WIDTH = 0.75`, `CORNER_RADIUS = 10.0`, and shared `status_badge_palette()` (`src/gui/styles.py`, Emerald/Amber `100/300/800`) over transparent QSS borders so corners stay smooth without thick `1px` QSS strokes.
   - In `src/gui/styles.py`, keep `background-color: transparent; border: 1px solid transparent; outline: none;` on `QComboBox` and `SmoothButton` selectors (rather than `border: none;` on bordered controls) so padding/sizeHint remain unchanged while Qt6 QSS does not overdraw aliased borders or dotted focus outlines.
   - Do **not** use bright blue (`#3b82f6`) hover/focus borders on outlined buttons or `PortComboBox`; keep hover/focus unified on the neutral Slate palette (`#f1f5f9` fill, `#94a3b8` `1.0px` border) matching `Restore`, reserving `#2563eb` for primary CTAs and checked checkboxes.
   - Keep all modal dialogs (`PreferencesDialog`, `ConfirmDialog`) on the shared frameless rounded-card + `_BackdropOverlay` + flat `#e2e8f0` divider pattern (no native OS window chrome or `QGroupBox`).
5. **System Tray Formatting & Disabled Icon Vibrancy**:
   - Keep `No Device Connected` icon-free with `tray_act_status` hidden.
   - Format driver names via `_format_driver_name()` (e.g., `CP210x`, `CDC_ACM`) and separate fields with middle dot `·` across the tray status row, `Switch Port` submenu, and tooltip.
   - Do not attach icons to checkable `Switch Port` submenu actions (avoids conflicting with Qt/GNOME AppIndicator radio indicators), and keep `icon.addPixmap(pixmap, QIcon.Mode.Disabled)` in `make_status_dot_icon()` so disabled status rows retain vibrant colors.
   - Never call `QSystemTrayIcon.showMessage()` (on Ubuntu GNOME `ubuntu-appindicators`, it switches `StatusNotifierItem` to `NeedsAttention` and replaces the tray icon with `dialog-information` blue `i` or `dialog-warning` red/orange icon); keep tray quick actions (`Block Reset Pin`, `Trigger Reset`) silent.
   - Keep snapshot deduplication (`_tray_last_snapshot`, `_tray_switch_last_snapshot`) in `_update_tray()` and `_update_tray_switch_menu()` so idle `8s`/`12s` refresh ticks never clear/rebuild menus or emit redundant DBus updates.
6. **Sysfs Test Isolation**:
   - Any GUI or unit test touching `/sys/module/<driver>/parameters/disable_dtr_rts` must mock `builtins.open` (e.g., raising `PermissionError` for the `pkexec` fallback path or redirecting to `tmp_path`) so running tests on a patched host never mutates live kernel sysfs parameters.
7. **Kernel Sysfs `trigger_reset` & Real `kbuild` Verification**:
   - Per-port `/sys/class/tty/<tty>/device/trigger_reset` applies to the 4 `usb-serial` drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`) and is intentionally excluded from `cdc_acm`.
   - Kernel C invariants (verified across Linux 5.15–7.0): declare `DEVICE_ATTR_WO(trigger_reset)` (`0200`) in C (never `0222`, rejected by `VERIFY_OCTAL_PERMISSIONS`) and apply `chmod 0222` in `99-serial-patcher.rules` + `install_module()`; never lock `serial->disc_mutex` inside `trigger_reset_store()` (AB-BA deadlock with `usb_serial_disconnect()` -> `device_remove_file()`); check `serial->disconnected` directly without `READ_ONCE()` (it is a 1-bit bit-field); always check `device_create_file()` return value (`__must_check`) and call `device_remove_file()` before `kfree()` in `*_port_remove()`.
   - Whenever modifying `src/core/patch_driver.py`, test against all 6 bundled kernel snapshots (`5.15`–`7.0`) and compile-test patched `.ko` modules via `kbuild` (`make -C /lib/modules/$(uname -r)/build`) when local kernel headers are installed.
8. **Concise Activity Log & Scrollbar-Invariant `[OK]` Alignment**:
   - Keep Activity Log concise, without timestamps, using the 5 unified short tags (`[RUN]`, `[OK]`, `[ERR]`, `[WARN]`, `[INFO]`): 1 line per quick action (Reset, Toggle, Settings, Autostart), short numbered steps (`[1/4]..[4/4]`, `[1/3]..[3/3]`) for Patch/Restore, and no redundant warning line on cancel. Color/bold only the leading semantic tag (`#0f172a`/`#334155` body), normalize bare `Error:` / `Error ...` output (e.g., `pkexec`) to `[ERR]`, and emit `<task> Succeed` for worker completion flashes.
   - In `UARTShieldApp.log()`, compute `tab_x` using scrollbar-reserved width (never raw `viewport().width()`, which shrinks by 6px when the vertical scrollbar appears and shifts `[OK]` badges mid-log). In `uart_kernel_patch.sh`, align CLI step `[OK]` badges with `printf "  %-40s ..."`.
9. **Async Port-Lock Probing & Self-Pipe Hotplug**:
   - Always keep `timeout=1.5` on `fuser` in `scanner.check_port_lock()` and run it off the UI thread via `PortLockWorker` (`request_id` + current-port check to drop stale results), waiting for running lock workers in `closeEvent()`.
   - Keep `UdevHotplugMonitor` (`src/gui/workers.py`) on a non-blocking `os.pipe()` wakeup fd paired with `select([self._sock, self._wake_r])` for zero idle wakeups; `stop()` writes to `_wake_w` only and lets `run()`'s `finally` block close the socket and pipe fds on its own thread.
10. **Release Versioning & Binary Smoke Check**:
    - When bumping the app version, update `APP_VERSION` in `src/gui/constants.py` only — do **not** modify `APP_VERSION="2.0"` in `src/core/uart_kernel_patch.sh` (that is the DKMS package version).
    - Merge releases to `main` via `git merge --ff-only`, tag with an annotated tag (`git tag -a vX.Y -m "Serial Patcher vX.Y"`), and smoke-check the PyInstaller binary using `test -x ./Serial_Patcher && (./Serial_Patcher --internal-fetch 2>&1 || true) | grep -q "Usage:"` (`--internal-fetch` without args exits with code `2`).
11. **Light Mode Polish, Footer Progress Bar & Control Proportions**:
    - Keep `#window_frame` on `#f1f5f9` with `#dce3ec` hairline borders, `CustomTitleBar` left margin at `20px`, `lbl_switch` (`"Block Reset Pin"`) synced via `_set_switch_enabled()`, `34px` fixed height on main-card controls (`combo_ports`, `btn_scan`, `btn_patch`, `btn_restore`; enabled normal `btn_restore` uses `#ffffff` fill + `#cbd5e1` border), and `28px` height with `10px` spacing on footer actions (`btn_reset`, `btn_settings`).
    - Footer left stack places `lbl_footer` (`"⠋  <task>..."` with 2 spaces after spinner, `#1e293b` when running, `#059669` on flash) `4px` above `FooterProgressBar` (`220x5px` gradient/shimmer capsule, hidden when idle, Hybrid indeterminate → `[x/y]` determinate + batch progress via `parse_step_progress()`).
12. **Non-Root Test Execution with Root-Owned `tests/__pycache__`**:
    - Previous `sudo pytest tests/test_core_lifecycle.py` runs can leave `tests/__pycache__` owned by `root`. Validate Python syntax with `ast.parse` instead of `py_compile`/`compileall` over `tests/`, and pass `PYTHONDONTWRITEBYTECODE=1` with `-p no:cacheprovider` for non-root pytest runs.
