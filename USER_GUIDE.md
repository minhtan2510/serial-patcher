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
1. Select your port in **Connected Serial Port** (e.g. `/dev/ttyUSB0 (ftdi_sio)`).
2. Click **Patch Driver** and enter your `sudo` password.
3. Status becomes **`PROTECTED`** — resets are now blocked for all apps (and persisted across reboots).

### Step 2: Pause / Resume Protection
- Use the toggle switch:
  - **`PROTECTED`**: Reset suppression is ON.
  - **`PATCH INACTIVE`**: Default Linux behavior (turn this on when flashing firmware).

### Step 3: Trigger Hardware Reset (Deliberate)
- Click **Reset Device** (or right-click the System Tray icon → **Trigger Reset**) to send a manual reset pulse to the device.

### Step 4: Restore Original Driver
- Click **Restore** to revert to the factory Linux kernel driver at any time.

---

## 3. Settings (⚙)

Click **⚙ Settings** in the bottom-right corner (or press `Ctrl+,`) to configure:
- **Pin Mapping**: Set which line triggers **Reset** vs **Boot** (`DTR` or `RTS`).
- **Port Filter**: Choose which port types appear in the dropdown (`USB (ttyUSB*)`, `ACM (ttyACM*)`, `Serial (ttyS*)`). At least one filter must remain enabled (the last remaining checked option is locked).
- **Startup**: Check **Start Minimized on Boot** to run silently in the system tray on login.

### Keyboard Shortcuts
- `Space`: Toggle reset protection
- `F5`: Scan / refresh serial ports
- `Ctrl+T`: Trigger hardware reset
- `Ctrl+,`: Open Settings

---

## 4. System Tray

Right-click the tray icon for quick controls:
- **🟢 Green**: Protected (Active)
- **🟠 Amber**: Protection Paused
- **⚪ Gray**: Stock Driver
- **Actions**: Open Control Panel, Trigger Reset, Quit.

---

For troubleshooting (Secure Boot, missing headers, port locks, or permissions), see [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
