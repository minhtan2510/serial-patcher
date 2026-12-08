# API & CLI Reference

This document covers the public CLI interfaces, Python modules, classes, and helper functions in **Serial Patcher (`v2.3`)**.

---

## 1. Core Shell CLI (`src/core/uart_kernel_patch.sh`)

**Source:** `src/core/uart_kernel_patch.sh`

Manages kernel driver patching, live toggling, status inspection, and restoration.

### Commands

| Command | Root Required | Description |
| :--- | :--- | :--- |
| `patch <port\|module> [-y] [-v]` | Yes | Checks Secure Boot and build dependencies, prepares driver source, applies 5-layer deep patch, compiles `.ko`, installs to `updates/serial-patcher/`, registers DKMS, writes `/etc/modprobe.d/` and `99-serial-patcher.rules` (`0666` on `disable_dtr_rts`, `0222` on `ttyUSB*` `trigger_reset`), and loads the patched module. |
| `restore <port\|module> [-y] [-v]` | Yes | Safely unbinds/unloads patched module, removes DKMS registration, deletes `updates/serial-patcher/` override and `modprobe.d` config, runs `depmod -a`, reloads stock driver, and rebinds USB devices. |
| `toggle <port\|module> <1\|0\|on\|off>` | Yes | Writes `Y` or `N` to `/sys/module/<module>/parameters/disable_dtr_rts` without unloading the driver and updates `/etc/modprobe.d/` persistence. |
| `status` | No | Prints kernel version, Secure Boot state, kernel headers availability, status of supported modules (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`, `cdc_acm`), and connected `/dev/ttyUSB*` / `/dev/ttyACM*` ports. |

### Supported Module Identifiers

`<port|module>` accepts either a TTY device path (e.g., `/dev/ttyUSB0`, resolved via `/sys/class/tty/<port>/device/driver/module`) or a module name: `cp210x`, `ch341`, `ftdi_sio`, `pl2303`, `cdc_acm` (alias `cdc-acm`).

### Environment Hooks (Testing / Sandbox)

- `LSP_ROOT_PREFIX`: Optional filesystem root prefix used by `uart_kernel_patch.sh` for sandboxed lifecycle tests (`tests/test_core_lifecycle.py`).
- `LSP_BIN` / `LSP_SCRIPT`: Passed by `_build_pkexec_cmd()` so root helper operations can invoke `--internal-fetch` or `--internal-patch` cleanly inside `pkexec` environments.

---

## 2. Core Driver Transformer (`src/core/patch_driver.py`)

**Source:** `src/core/patch_driver.py`

### CLI Usage

```bash
python3 src/core/patch_driver.py <module_name> <source_file>
```

### Functions

| Function | Signature | Description |
| :--- | :--- | :--- |
| `patch_cp210x` | `(content: str) -> str` | Adds `disable_dtr_rts` module param, patches `cp210x_open`, `cp210x_tiocmset_port`, `cp210x_dtr_rts`, and `cp210x_set_flow_control`, and exposes `DEVICE_ATTR_WO(trigger_reset)`. |
| `patch_ch341` | `(content: str) -> str` | Adds `disable_dtr_rts` module param, patches `ch341_tiocmset` and `ch341_dtr_rts`, and exposes `DEVICE_ATTR_WO(trigger_reset)`. |
| `patch_ftdi` | `(content: str) -> str` | Adds `disable_dtr_rts` module param, patches `update_mctrl` in `ftdi_sio.c`, and exposes `DEVICE_ATTR_WO(trigger_reset)`. |
| `patch_cdc_acm` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `acm_port_dtr_rts` (supports both `active`/`USB_CDC_CTRL_*` and `5.15` `raise`/`ACM_CTRL_*`) and `acm_tty_tiocmset` (`trigger_reset` intentionally excluded). |
| `patch_pl2303` | `(content: str) -> str` | Adds `disable_dtr_rts` module param, patches `pl2303_dtr_rts` and `pl2303_tiocmset`, and exposes `DEVICE_ATTR_WO(trigger_reset)`. |

All chipset functions raise `ValueError` if expected upstream kernel patterns are not found. Unknown module names fall back to commenting out `.dtr_rts = ...` assignments.

---

## 3. Application Entry & Internal CLI (`src/gui/main.py`)

**Source:** `src/gui/main.py`

### Launch Flags

- No arguments: Starts the GUI or sends `"SHOW\n"` to an existing instance over `QLocalSocket` (`serial_patcher_ipc_<uid>`).
- `--minimized` / `-m`: Starts minimized to the system tray if `QSystemTrayIcon.isSystemTrayAvailable()` is `True`.
- `--internal-fetch <url> <dest>`: Downloads a file via `urllib.request` before importing PyQt6 (exit `0` on success, `1` on download error, `2` on invalid args).
- `--internal-patch <module> <src_file>`: Executes `src/core/patch_driver.py` via `runpy` before importing PyQt6.

---

## 4. Configuration & Constants (`src/gui/constants.py`)

**Source:** `src/gui/constants.py`

### Constants

- `APP_NAME = "Serial Patcher"`, `APP_VERSION = "v2.3"`, `APP_SLUG = "serial-patcher"`, `BINARY_NAME = "Serial_Patcher"`
- `CONFIG_FILE`: `~/.config/serial-patcher/config.json`
- `AUTOSTART_FILE`: `~/.config/autostart/serial-patcher.desktop`
- `APP_ICON_FILE`: `~/.local/share/icons/serial-patcher.png`
- `DEFAULT_CONFIG`:
  ```python
  {
      "dtr_role": "Reset",
      "rts_role": "Boot",
      "port_filters": {
          "usb": True,
          "acm": False,
          "serial": False,
      },
  }
  ```

### Functions

| Function | Description |
| :--- | :--- |
| `resolve_core_script() -> str` | Returns absolute path to `uart_kernel_patch.sh` in source mode or inside `sys._MEIPASS/core/` in frozen PyInstaller mode (ensuring executable permissions). |
| `load_user_config(config_file: str = CONFIG_FILE) -> dict` | Loads user JSON config and deep-merges `port_filters` booleans with `DEFAULT_CONFIG`. |
| `save_user_config(cfg: dict, config_file: str = CONFIG_FILE) -> bool` | Writes JSON configuration to disk, creating parent directories if needed. |
| `trim_memory() -> None` | Triggers `gc.collect()` and glibc `malloc_trim(0)`. |

---

## 5. Hardware Scanner (`src/gui/scanner.py`)

**Source:** `src/gui/scanner.py`

| Function | Signature | Description |
| :--- | :--- | :--- |
| `list_serial_ports` | `(dev_root="/dev", port_filters=None, sysfs_root="/sys") -> list[str]` | Lists and sorts matching serial port basenames (`ttyUSB*` → `ttyACM*` → hardware-backed `ttyS*`). When `port_filters` is `None`, defaults to `{"usb": True, "acm": True, "serial": False}`. |
| `get_port_metadata` | `(port_name, sysfs_root="/sys", udev_root="/run/udev/data", use_udevadm=True) -> tuple[str, str]` | Returns `(driver_name, description)` using sysfs driver symlink, `/run/udev/data/c<major>:<minor>`, sysfs USB product/manufacturer files, and optional `udevadm` fallback. |
| `scan_devices` | `(dev_root="/dev", sysfs_root="/sys", udev_root="/run/udev/data", use_udevadm=True) -> list[dict]` | Scans ports and returns `[{"port": ..., "driver": ..., "desc": ...}, ...]`. |
| `check_port_lock` | `(port_path, proc_root="/proc", timeout=1.5) -> tuple[Optional[str], Optional[str]]` | Runs `fuser <port_path>` with `timeout` seconds and resolves `(pid, comm)` from `/proc/<pid>/comm`. |
| `read_driver_shield_state` | `(driver, sysfs_root="/sys") -> tuple[bool, bool]` | Reads `/sys/module/<driver>/parameters/disable_dtr_rts`; returns `(param_exists, is_protected)` where `is_protected` is `True` for `"Y"` or `"1"`. |
| `has_patched_module` | `(driver, kver=None, modules_root="/lib/modules") -> bool` | Checks whether `<driver>.ko*` exists in `/lib/modules/<kver>/updates/serial-patcher/`. |
| `parse_netlink_uevent` | `(data: bytes) -> tuple[bool, str, str]` | Parses null-delimited Linux kobject uevent messages; returns `(is_relevant, action, devname_or_header)`. |

---

## 6. Worker Threads (`src/gui/workers.py`)

**Source:** `src/gui/workers.py`

| Class | Signals | Purpose |
| :--- | :--- | :--- |
| `CommandWorker(args, task_name)` | `log_signal(str)`, `finished_signal(bool, str)` | Executes `pkexec env ... uart_kernel_patch.sh <args>` asynchronously, streams ANSI-stripped stdout lines, and emits `"{task_name} Succeed"` on exit `0` or handles `pkexec` cancellation codes `126`/`127`. |
| `BatchCommandWorker(commands, task_name)` | `log_signal(str)`, `finished_signal(bool, str)` | Executes a sequence of `(args, label)` core commands via `pkexec` (used by `patch_all_connected()`), emitting `"{task_name} Succeed"` when all succeed. |
| `ResetWorker(port, driver, was_patch_active, dtr_role="Reset", rts_role="Boot")` | `log_signal(str)`, `finished_signal(bool, str)` | Writes `"dtr"`/`"rts"` to `/sys/class/tty/<tty>/device/trigger_reset` first (works even when the port is locked); falls back to temporarily setting `disable_dtr_rts` to `N`, pulsing via `TIOCMBIC`/`TIOCMBIS`, re-arming `Y`, emitting `"Reset {port} Succeed"`, and logging a rebuild hint on `EBUSY`. |
| `PortLockWorker(request_id, port_path, checker=None, parent=None)` | `result_ready(int, str, object, object)` | Runs `check_port_lock()` off the UI thread and emits `(request_id, port_path, pid, proc_name)` for stale-guarded UI gating. |
| `UdevHotplugMonitor(parent=None)` | `device_changed(str, str)` | Non-blocking `AF_NETLINK` (`NETLINK_KOBJECT_UEVENT = 15`) listener with an `os.pipe()` wakeup fd for zero-wakeup idle waiting and thread-owned cleanup in `stop()`. |

---

## 7. GUI Controller, Widgets, Styles & Tray

### `UARTShieldApp` (`src/gui/app.py`)
- Fixed `580x540` frameless `QWidget` controller managing the `34px`-tall port selector and primary actions (`Patch Driver`, `Restore`), `driver_pill` (`_format_driver_name()`, e.g., `cp210x` → `CP210x`), state badges (`PATCH ACTIVE`, `PATCH INACTIVE`, `SYSTEM DEFAULT`, `NO DEVICE`), `Block Reset Pin` label (`lbl_switch`) synced with `AnimatedToggle` via `_set_switch_enabled()`, direct sysfs toggle with `pkexec` fallback, `ACTIVITY LOG` header (`Copy` / `Clear`), footer left status stack (`lbl_footer` braille spinner + `FooterProgressBar` updated in `_on_worker_log()`) paired with `28px` footer buttons (`Reset Device`, `Settings`), context menu (`Force Rebuild Driver`, `Patch All Connected`), keyboard shortcuts (`Space`, `F5`, `Ctrl+T`, `Ctrl+,`), and system tray integration (2-line device/status header and `Switch Port` submenu formatted `<port> (<Driver>) · <STATUS>`).

### Custom Widgets (`src/gui/widgets.py`)
- `draw_vector_icon(painter, kind, rect, color) -> None`: Paints crisp anti-aliased vector glyphs (`'shield'`, `'close'`, `'refresh'`, `'warning'`, `'reset'`, `'settings'`).
- `paint_rounded_surface(painter, rect, radius, fill, border=None, border_width=1.0) -> None`: Paints subpixel-aligned, anti-aliased rounded rectangles and optional strokes.
- `SmoothButton(QPushButton)`: Subpixel anti-aliased button subclass (`icon_kind` optional) used for `btn_scan`, `btn_patch`, `btn_restore`, `btn_reset`, `btn_settings`, `btn_dialog_cancel`, and `btn_dialog_confirm` with unified Slate hover/focus states (`#ffffff` fill / `#cbd5e1` border on enabled normal `btn_restore`).
- `StatusPill(QLabel)`: Subpixel anti-aliased status badge (`BORDER_WIDTH = 0.75`, `CORNER_RADIUS = 10.0`, `set_state(state)`) rendering Emerald/Amber 100/300/800 and neutral Slate palettes cleanly.
- `DriverPill(QLabel)`: Anti-aliased subpixel pill badge displaying the active kernel driver name (`#f8fafc` fill, `#dce3ec` hairline border).
- `AnimatedToggle`: Custom painted switch (`QPropertyAnimation` on `thumbPosition`), supports `setChecked(checked: bool, animated: bool = True)`, `isChecked() -> bool`, and emits `toggled(bool)`.
- `FooterProgressBar(QWidget)`: Capsule progress bar (`220x5px`, `#e2e8f0` track, `0.75px` `#cbd5e1` border, `#3b82f6 → #2563eb` gradient fill + shimmer sweep) exposing `start()`, `set_progress(value: float, animated: bool = True)`, and `stop()` for Hybrid indeterminate/determinate background tracking.
- `PortComboBox` / `PortItemDelegate`: Anti-aliased vector dropdown (`paint_rounded_surface`, Slate hover/popup border, vector chevron, `doubleClicked` signal) with full-row hover highlight delegate.
- `SettingCheckBox`: Custom `QPainter` 16x16 checkbox supporting enabled, hover, and disabled/dimmed states.
- `PreferencesDialog`: Frameless modal card (`#preferences_card`, `460px` card width) with `_BackdropOverlay` (backdrop click / `Esc` dismiss) and 3 flat divider-separated sections (`HARDWARE PIN ROLE MAPPING`, `PORT FILTER`, `SYSTEM STARTUP`), enforcing at least one checked port filter.
- `ConfirmDialog`: Frameless confirmation modal with `_BackdropOverlay` dimming the parent window and `ConfirmDialog.ask(...)` helper.
- `CustomTitleBar`: Frameless header (`34px`, `20px` left margin) with vector shield icon, drag-to-move, and Close (`✕`) button only.
- `split_step_status(line: str) -> tuple[str, str, str] | None`: Splits numbered step log lines (`[1/4]... [OK]`) into left HTML, badge text, and badge color.
- `parse_step_progress(line: str) -> tuple[int, int] | None`: Extracts `(current, total)` step indices from `[x/y]` worker log lines (ignoring `[ERR]`/`[FAIL]` and out-of-range markers).
- `format_log_line(line: str, width_cols: int = 64) -> str`: Converts core/GUI log tags (5 concise tags `[RUN]`, `[OK]`, `[ERR]`, `[WARN]`, `[INFO]`, plus legacy aliases) into styled HTML lines, bold-coloring only the leading tag (`#0f172a`/`#334155` body) and normalizing bare `Error:` / `Error ...` lines to `[ERR]`.

### Styles & Tray (`src/gui/styles.py`, `src/gui/tray.py`)
- `MAIN_WINDOW_STYLESHEET`, `DIALOG_BUTTONS_STYLESHEET`, `PREFERENCES_DIALOG_STYLESHEET`, `CONFIRM_DIALOG_STYLESHEET`, `DRIVER_PILL_STYLE`, `status_badge_palette(state: str)`, `status_badge_style(state: str)`.
- `make_tray_icon(state: str) -> QIcon` (`"active"`, `"inactive"`, `"default"`, `"none"`), `make_status_dot_icon(state: str) -> QIcon` (`"active"`, `"inactive"`, `"default"`, preserves colors in `QIcon.Mode.Disabled`), `get_autostart_exec_command(entry_script: str) -> str`, `ensure_app_icon_saved(...)`, `write_autostart_entry(...)`.
