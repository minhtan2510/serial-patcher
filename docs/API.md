# API & CLI Reference

This document covers the public CLI interfaces, Python modules, classes, and helper functions in **Serial Patcher (`v2.1`)**.

---

## 1. Core Shell CLI (`src/core/uart_kernel_patch.sh`)

**Source:** `src/core/uart_kernel_patch.sh`

Manages kernel driver patching, live toggling, status inspection, and restoration.

### Commands

| Command | Root Required | Description |
| :--- | :--- | :--- |
| `patch <port\|module> [-y] [-v]` | Yes | Checks Secure Boot and build dependencies, prepares driver source, applies 5-layer deep patch, compiles `.ko`, installs to `updates/serial-patcher/`, registers DKMS, writes `/etc/modprobe.d/` persistence, and loads the patched module. |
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
| `patch_cp210x` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `cp210x_open`, `cp210x_tiocmset_port`, `cp210x_dtr_rts`, and `cp210x_set_flow_control`. |
| `patch_ch341` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `ch341_tiocmset` and `ch341_dtr_rts`. |
| `patch_ftdi` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `update_mctrl` in `ftdi_sio.c`. |
| `patch_cdc_acm` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `acm_port_dtr_rts` (supports both `active`/`USB_CDC_CTRL_*` and `5.15` `raise`/`ACM_CTRL_*`) and `acm_tty_tiocmset`. |
| `patch_pl2303` | `(content: str) -> str` | Adds `disable_dtr_rts` module param and patches `pl2303_dtr_rts` and `pl2303_tiocmset`. |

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

- `APP_NAME = "Serial Patcher"`, `APP_VERSION = "v2.1"`, `APP_SLUG = "serial-patcher"`, `BINARY_NAME = "Serial_Patcher"`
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
| `check_port_lock` | `(port_path, proc_root="/proc") -> tuple[Optional[str], Optional[str]]` | Runs `fuser <port_path>` and resolves `(pid, comm)` from `/proc/<pid>/comm`. |
| `read_driver_shield_state` | `(driver, sysfs_root="/sys") -> tuple[bool, bool]` | Reads `/sys/module/<driver>/parameters/disable_dtr_rts`; returns `(param_exists, is_protected)` where `is_protected` is `True` for `"Y"` or `"1"`. |
| `has_patched_module` | `(driver, kver=None, modules_root="/lib/modules") -> bool` | Checks whether `<driver>.ko*` exists in `/lib/modules/<kver>/updates/serial-patcher/`. |
| `parse_netlink_uevent` | `(data: bytes) -> tuple[bool, str, str]` | Parses null-delimited Linux kobject uevent messages; returns `(is_relevant, action, devname_or_header)`. |

---

## 6. Worker Threads (`src/gui/workers.py`)

**Source:** `src/gui/workers.py`

| Class | Signals | Purpose |
| :--- | :--- | :--- |
| `CommandWorker(args, task_name)` | `log_signal(str)`, `finished_signal(bool, str)` | Executes `pkexec env ... uart_kernel_patch.sh <args>` asynchronously and streams ANSI-stripped stdout lines. Handles `pkexec` cancellation codes `126` and `127`. |
| `BatchCommandWorker(commands, task_name)` | `log_signal(str)`, `finished_signal(bool, str)` | Executes a sequence of `(args, label)` core commands via `pkexec` (used by `patch_all_connected()`). |
| `ResetWorker(port, driver, was_patch_active, dtr_role="Reset", rts_role="Boot")` | `log_signal(str)`, `finished_signal(bool, str)` | Temporarily sets `disable_dtr_rts` to `N` if active, pulses the configured Reset pin via `TIOCMBIC`/`TIOCMBIS` while keeping Boot inactive, and re-arms `Y` in `finally`. |
| `UdevHotplugMonitor(parent=None)` | `device_changed(str, str)` | Non-blocking `AF_NETLINK` (`NETLINK_KOBJECT_UEVENT = 15`) listener; call `.stop()` on window exit. |

---

## 7. GUI Controller, Widgets, Styles & Tray

### `UARTShieldApp` (`src/gui/app.py`)
- Fixed `580x540` frameless `QWidget` controller managing the port selector, driver pill (`_format_driver_name()`, e.g., `cp210x` → `CP210x`), state badges (`PATCH ACTIVE`, `PATCH INACTIVE`, `SYSTEM DEFAULT`, `NO DEVICE`), direct sysfs toggle with `pkexec` fallback, patch/restore/reset actions, `ACTIVITY LOG` header (`Copy` / `Clear`), context menu (`Force Rebuild Driver`, `Patch All Connected`), keyboard shortcuts (`Space`, `F5`, `Ctrl+T`, `Ctrl+,`), and system tray integration (2-line device/status header and `Switch Port` submenu formatted `<port> (<Driver>) · <STATUS>`).

### Custom Widgets (`src/gui/widgets.py`)
- `paint_rounded_surface(painter, rect, radius, fill, border=None, border_width=1.0) -> None`: Paints subpixel-aligned, anti-aliased rounded rectangles and optional strokes.
- `SmoothButton(QPushButton)`: Subpixel anti-aliased button subclass used for `btn_scan`, `btn_patch`, `btn_restore`, `btn_reset`, `btn_settings`, `btn_dialog_cancel`, and `btn_dialog_confirm` with unified Slate hover/focus states.
- `AnimatedToggle`: Custom painted switch (`QPropertyAnimation` on `thumbPosition`), supports `setChecked(checked: bool, animated: bool = True)`, `isChecked() -> bool`, and emits `toggled(bool)`.
- `PortComboBox` / `PortItemDelegate`: Anti-aliased vector dropdown (`paint_rounded_surface`, Slate hover/popup border, vector chevron, `doubleClicked` signal) with full-row hover highlight delegate.
- `SettingCheckBox`: Custom `QPainter` 16x16 checkbox supporting enabled, hover, and disabled/dimmed states.
- `PreferencesDialog`: Frameless modal card (`#preferences_card`, `460px` card width) with `_BackdropOverlay` (backdrop click / `Esc` dismiss) and 3 flat divider-separated sections (`HARDWARE PIN ROLE MAPPING`, `PORT FILTER`, `SYSTEM STARTUP`), enforcing at least one checked port filter.
- `ConfirmDialog`: Frameless confirmation modal with `_BackdropOverlay` dimming the parent window and `ConfirmDialog.ask(...)` helper.
- `CustomTitleBar`: Frameless header (`34px`) with drag-to-move and Close (`✕`) button only.
- `split_step_status(line: str) -> tuple[str, str, str] | None`: Splits numbered step log lines (`[1/4]... [OK]`) into left HTML, badge text, and badge color.
- `format_log_line(line: str, width_cols: int = 64) -> str`: Converts core log tags (`[OK]`, `[ERR]`, `[WARN]`, `[DONE]`, `[SUCCESS]`, `[RESET]`, `[FLASH]`, `[INFO]`, `[CANCEL]`, `[FAIL]`, `[ERROR]`, `[ACTION]`) into styled HTML lines.

### Styles & Tray (`src/gui/styles.py`, `src/gui/tray.py`)
- `MAIN_WINDOW_STYLESHEET`, `DIALOG_BUTTONS_STYLESHEET`, `PREFERENCES_DIALOG_STYLESHEET`, `CONFIRM_DIALOG_STYLESHEET`, `DRIVER_PILL_STYLE`, `status_badge_style(state: str)`.
- `make_tray_icon(state: str) -> QIcon` (`"active"`, `"inactive"`, `"default"`, `"none"`), `make_status_dot_icon(state: str) -> QIcon` (`"active"`, `"inactive"`, `"default"`, preserves colors in `QIcon.Mode.Disabled`), `get_autostart_exec_command(entry_script: str) -> str`, `ensure_app_icon_saved(...)`, `write_autostart_entry(...)`.
