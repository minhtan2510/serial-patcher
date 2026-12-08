# Serial Patcher — Quick Guide

A tool to block unwanted hardware resets when opening serial ports on Linux.

---

## 1. Launch

Double-click `Serial_Patcher` or run in terminal:
```bash
./Serial_Patcher
```
*(Requires Secure Boot disabled in BIOS).*

---

## 2. Basic Usage

### Step 1: Block Resets (Patch)
1. Select your port in the port dropdown (e.g. `/dev/ttyUSB0 (cp210x) — CP2102N`), or click the refresh button (`F5`) to rescan.
2. Click **Patch Driver** and enter your `sudo` password when prompted (the footer shows live spinner + progress bar feedback while building/loading).
3. Status becomes **`PATCH ACTIVE`** — resets are now blocked for all apps (and persisted across reboots).

### Step 2: Pause / Resume Protection
- Use the **Block Reset Pin** toggle switch (or press `Space`):
  - **`PATCH ACTIVE`**: Reset suppression is ON.
  - **`PATCH INACTIVE`**: Default Linux behavior (turn this on when flashing firmware).
  - *(Unpatched drivers show **`SYSTEM DEFAULT`**; when no matching ports are plugged in, **`NO DEVICE`** is shown.)*

### Step 3: Trigger Hardware Reset (Deliberate)
- Click **Reset Device** (or right-click the System Tray icon → **Trigger Reset**) to send a manual reset pulse to the device.
- Patched USB-serial drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`) support resetting via kernel sysfs `trigger_reset` even while another application holds the port open (`TIOCEXCL`), without disabling `PATCH ACTIVE` or prompting for a password.
- *(If you patched a driver in `v2.0`/`v2.1` and see a busy-port hint, right-click **Patch Driver** → **Force Rebuild Driver** once to enable sysfs `trigger_reset`.)*

### Step 4: Restore Original Driver
- Click **Restore** to revert the active driver back to the factory Linux kernel driver at any time.

---

## 3. Settings

Click **Settings** in the bottom-right corner (or press `Ctrl+,`) to configure:
- **Hardware Pin Role Mapping**: Set which line triggers **Reset** vs **Boot** (`DTR Line:` or `RTS Line:`).
- **Port Filter**: Choose which port types appear in the dropdown (`USB (ttyUSB*)`, `ACM (ttyACM*)`, `Serial (ttyS*)`). At least one filter must remain enabled (the last remaining checked option is locked).
- **System Startup**: Check **Start Minimized on Boot** to run silently in the system tray on login.

*(Click outside the Settings card or press `Esc` to dismiss without saving.)*

### Keyboard Shortcuts
- `Space`: Toggle reset protection
- `F5`: Scan / refresh serial ports
- `Ctrl+T`: Trigger hardware reset
- `Ctrl+,`: Open Settings

---

## 4. System Tray

Right-click the tray icon for quick controls:
- **Open Control Panel**: Restore and focus the main window.
- **Switch Port** *(shown when 2+ devices are connected)*: Select the active port and view each port's driver status.
- **Port & Driver Status**: Shows the active port path and `<Driver> · <STATUS>` with a colored status dot:
  - **Green dot**: `PATCH ACTIVE`
  - **Amber dot**: `PATCH INACTIVE`
  - **Slate dot**: `SYSTEM DEFAULT`
  - *(When no device is plugged in, shows `No Device Connected`.)*
- **Block Reset Pin**: Live checkable toggle matching the main switch.
- **Trigger Reset**: Send a manual reset pulse to the active port.
- **Quit**: Exit the application completely.

---

For troubleshooting (Secure Boot, missing headers, port locks, or permissions), see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
