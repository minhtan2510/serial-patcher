# Project Memory & Architecture Context

## 1. Project Overview & Core Stack
* **Repository:** `LinuxUART` — **Serial Patcher** (`v2.3`, Linux USB-UART DTR/RTS Reset Shield).
* **Core Problem:** Linux kernel and userspace serial libraries (PySerial, QtSerialPort, Gimbal GUIs) automatically assert `DTR`/`RTS` (driving them LOW / 0V) on connect. On gimbals (Gremsy) and microcontrollers (STM32, ESP32, Arduino), `DTR` is hardwired to the MCU hardware `NRST`/`RESET` line, causing continuous resets upon connection.
* **Architecture:**
  - **Entry Points:** Standalone executable [`Serial_Patcher`](file:///home/minhtan/Desktop/Script/LinuxUART/Serial_Patcher) in root for end-users, or developer launcher [`scripts/run.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/scripts/run.sh) (invoking [`src/gui/main.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/main.py)).
  - **Core Layer ([`src/core/`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core)):** Out-of-tree kernel driver deep-patching engine ([`patch_driver.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core/patch_driver.py), [`uart_kernel_patch.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core/uart_kernel_patch.sh)).
  - **GUI Layer ([`src/gui/`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui)):** Modular PyQt6 control panel & system tray companion ([`app.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/app.py), [`widgets.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/widgets.py), [`scanner.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/scanner.py), [`workers.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/workers.py), [`tray.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/tray.py), [`styles.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/styles.py), [`constants.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui/constants.py)).

---

## 2. Key Architectural Decisions (ADR)

### [2026-11-05] ADR-01: Deep Kernel Driver Patching vs Userspace `termios`
* **Context:** Initial userspace attempts using C `termios` (`CLOCAL`, `~HUPCL`, `ioctl(TIOCMBIC)`) failed to prevent Gimbal resets.
* **Root Cause:**
  1. Kernel `tty_port_open()` triggers the driver's `.dtr_rts()` callback before userspace gains control.
  2. Userspace libraries explicitly invoke `ioctl(TIOCMSET)` / `ioctl(TIOCMBIS)` with `TIOCM_DTR`, which triggers `.tiocmset` in the driver and pulls `DTR` low.
  3. `CP210X_IFC_ENABLE` during interface initialization defaults modem control pins to active low unless explicitly commanded.
* **Decision:** Implement a 5-layer Deep Patch in the kernel driver:
  - **Layer 1 (Runtime Parameter):** Expose `disable_dtr_rts` in `/sys/module/<mod>/parameters/` for live on/off toggling without recompiling.
  - **Layer 2 (Port Open):** Issue hardware command `CP210X_SET_MHS` with mask `0x0300` immediately upon opening to lock DTR/RTS HIGH (3.3V).
  - **Layer 3 (IOCTL Interception):** Filter out `TIOCM_DTR` and `TIOCM_RTS` from `set` bitmask in `tiocmset_port()`.
  - **Layer 4 (Kernel Callback):** Override `.dtr_rts` callback to unconditionally force pins inactive.
  - **Layer 5 (Flow Control):** Ensure `set_termios` cannot re-assert DTR.
* **Consequences:** 100% immune to userspace app behavior; Gimbal stays online without resetting.

### [2026-11-05] ADR-02: Out-of-Tree Dynamic Build for Ubuntu HWE Kernels
* **Context:** Ubuntu 22.04 LTS running HWE kernel 6.8 does not have `linux-source-6.8` in standard apt repositories (only `linux-source-5.15`).
* **Decision:** [`uart_kernel_patch.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core/uart_kernel_patch.sh) dynamically downloads the official driver source from `git.kernel.org` matching the major kernel version, patches it via [`patch_driver.py`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core/patch_driver.py), and builds against installed `linux-headers-$(uname -r)`.
* **Output Path:** Installed to `/lib/modules/$(uname -r)/updates/` with higher loading priority than factory `/lib/modules/$(uname -r)/kernel/drivers/usb/serial/`.

### [2026-11-05] ADR-03: Safe Module Unloading Mechanism
* **Context:** `rmmod cp210x` frequently failed with `rmmod: ERROR: Module cp210x is in use` while the USB device was physically plugged in.
* **Decision:** [`uart_kernel_patch.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core/uart_kernel_patch.sh) implements `unload_module_safely()`:
  1. Searches `/sys/bus/usb/drivers/<mod>` and `/sys/bus/usb-serial/drivers/<mod>`.
  2. Unbinds each active interface via `echo "$dev" > unbind`.
  3. Verifies `refcnt == 0` in `/sys/module/<mod>/refcnt`.
  4. Unloads module cleanly via `rmmod`.

### [2026-11-05] ADR-04: Single Root Executable & Folder Organization
* **Context:** Root directory previously contained multiple loose scripts (`gui.py`, `run_gui.sh`, `uart_kernel_patch.sh`, `patch_driver.py`).
* **Decision:** Reorganized to:
  - Root: [`run.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/run.sh) (sole executable).
  - [`src/core/`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core): Internal driver patcher and kernel scripts.
  - [`src/gui/`](file:///home/minhtan/Desktop/Script/LinuxUART/src/gui): UI application.
* **Consequences:** Clean repository root, preserved Git history via `git mv`, zero path fragility.

### [2026-11-05] ADR-05: Ultra-Compact UI & Typography System
* **Context:** User requested a modern minimalist design that is as compact as possible and easy to read.
* **Decision:**
  - Window dimensions: `360x285` (collapsed), `360x435` (expanded with log).
  - Modern Dark palette: Slate 950 (`#090D16`), Card (`#111726`), Border (`#1E293B`).
  - Typography: `Google Sans` (UI) with fallback to `SF Pro Display` / `Ubuntu` / `Inter`, and `SF Mono` (Monospace) with fallback to `Fira Code` / `JetBrains Mono`.

### [2026-11-05] ADR-06: Modern Interactive Switch, Port Lock Warning & UX Polish
* **Context:** Binary runtime toggling via `toggle 0|1` was previously operated via a generic button, which did not cleanly convey binary on/off state, and port conflicts with background processes caused silent `rmmod` failures.
* **Decision:**
  - Implemented `ModernSwitch` (`tk.Canvas` pill toggle switch) for direct tactile on/off control of `disable_dtr_rts`.
  - Added `_check_port_lock()` using `fuser` to detect and display warning chips when a background process holds the port open.
  - Added danger hover state (`#ef4444`) to `Restore Stock` to protect against accidental downgrade.
  - Added in-button animated ASCII progress spinner during async `pkexec` operations.
  - Added keyboard shortcuts (`Space` to toggle, `Ctrl+R` to scan, `Ctrl+L` for logs, `Esc` to quit) and double-click to copy port.
* **Consequences:** Intuitive tactile control, zero accidental resets, and instant visibility into port locks.

### [2026-11-05] ADR-07: Migration from Tkinter to PyQt6 for Hardware-Accelerated Modern UI
* **Context:** Tkinter relies on 1990s X11 bitmap rendering without hardware acceleration or antialiased rounded borders, leading to crude, blocky visuals and poor FreeType font rendering. The host system already possesses PyQt6 (Qt 6.11.2).
* **Decision:** Re-architected `src/gui/gui.py` to use PyQt6:
  - Antialiased hardware-accelerated rounded rectangles (`border-radius: 12px;` on card, `border-radius: 8px;` on combobox & buttons).
  - High-precision text shaping with HarfBuzz and subpixel antialiasing.
  - 60fps animated toggle switch via `QPropertyAnimation`.
  - Background asynchronous command execution via `QThread` and Qt signals/slots.
* **Consequences:** Commercial-grade modern desktop aesthetics, fluid animations, crisp typography, and zero lag.

### [2026-11-05] ADR-08: Clean Minimalist Light Mode Theme & Custom Vector Controls
* **Context:** User requested a Light Theme ("Đổi theme của giao diện thành Light cho dễ nhìn") to enhance daylight legibility and visual comfort.
* **Decision:**
  - Modern Minimalist Light palette inspired by Tailwind Slate / Zinc:
    - Base background: Slate-50 (`#f8fafc`) to eliminate harsh 100% white glare.
    - Card surfaces & inputs: Crisp pure white (`#ffffff`) with Slate-200 (`#e2e8f0`) and Slate-300 (`#cbd5e1`) borders.
    - Typography: Slate-900 (`#0f172a`) for crisp contrast; Slate-600 (`#475569`) for secondary metadata; Slate-400 (`#94a3b8`) for hints.
    - Status Pills:
      - Shield Active: Emerald-50 (`#ecfdf5`), border Emerald-200 (`#a7f3d0`), text Emerald-800 (`#065f46`).
      - Shield Inactive: Amber-50 (`#fffbeb`), border Amber-200 (`#fde68a`), text Amber-800 (`#92400e`).
      - Stock Driver: Slate-100 (`#f1f5f9`), border Slate-300 (`#cbd5e1`), text Slate-600 (`#475569`).
    - Custom Port ComboBox Chevron: Replaced legacy Fusion 3D beveled arrow with custom antialiased vector chevron (`QPainterPath` with round cap/join in `PortComboBox.paintEvent`).
* **Consequences:** Pristine, modern light theme with superior daylight readability and clean vector aesthetics.

### [2026-11-05] ADR-09: Rebrand Project to `Kernel UART Patcher`
* **Context:** The previous title `UART Shield` was ambiguous and frequently misidentified as an Arduino/Raspberry Pi hardware expansion board rather than an out-of-tree kernel driver patching utility.
* **Decision:**
  - Officially renamed the desktop tool and repository identity to **`Kernel UART Patcher`**.
  - Updated window title: `Kernel UART Patcher`.
  - Re-badged header tag from `KERNEL` to `DTR/RTS` to eliminate lexical redundancy (`Kernel UART Patcher • DTR/RTS`).
* **Consequences:** Accurate technical branding reflecting its kernel-level out-of-tree patching capabilities.

### [2026-11-05] ADR-10: Expanded Window Layout & Permanent Activity Log
* **Context:** User requested slightly increasing window dimensions and making the activity log view permanent by default, removing the collapsible drawer toggle.
* **Decision:**
  - Upgraded window dimensions to `420x500` px (providing room for ~55-character log lines without wrapping).
  - Made `QPlainTextEdit` activity log permanently visible.
  - Removed log toggle button (`Log ▸` / `Log ▾`), collapsible state variable, and `Ctrl+L` shortcut.
  - Simplified footer to status / spinner on left, `Clear` button on right.
  - Added modern minimalist 6px rounded scrollbar styling (`QScrollBar:vertical`) to eliminate bulky default Fusion scrollbars.
* **Consequences:** Instant visibility into kernel module status, unbind operations, and compiler output without manual expansion; clean, stable window layout without geometric shifting.

### [2026-11-06] ADR-11: Frictionless Direct Sysfs Toggling & Self-Healing Parameter Permissions
* **Context:** When the user clicked the toggle switch to turn off reset protection, `gui.py` spawned `pkexec uart_kernel_patch.sh toggle <mod> 0`. This popped up a root authentication dialog. Dismissing or canceling the prompt aborted the toggle with `rc=126 (Request dismissed)`. The GUI then re-read the unchanged sysfs parameter and reverted the switch back to ON, causing an apparent "switch bounces back ON when turned OFF" bug.
* **Decision:**
  1. **Direct Sysfs Write in GUI (`src/gui/gui.py`):** Attempt direct Python file write to `/sys/module/<driver>/parameters/disable_dtr_rts` first. If permissions allow, state transitions occur in <1ms without sub-processes or password prompts.
  2. **Self-Healing Permissions (`src/core/uart_kernel_patch.sh`):**
     - During `install_module()`, immediately `chmod 0666` the parameter file and install `/etc/udev/rules.d/99-kernel-uart-patcher.rules` so permissions persist across reboots and USB reconnects.
     - In `cmd_toggle()`, apply `chmod 0666` whenever executed via pkexec fallback.
     - In `cmd_restore()`, clean up the udev rule when no patched drivers remain.
* **Consequences:** Zero password prompts when clicking the toggle switch, instant tactile feedback, and elimination of toggle bounce-backs.

### [2026-11-06] ADR-13: Full Multi-Driver Patching Engine & Hardware Port Prioritization
* **Context:** User clicked "Install Kernel Shield", log reported success, but status remained `△ Stock Driver` and physical testing showed no reset protection.
* **Root Causes:**
  1. **Alphabetical Port Inversion:** Python alphabetical sort placed `/dev/ttyACM0` (Linux for Tegra USB gadget) before `/dev/ttyUSB0` (CP2102N UART Bridge). The GUI defaulted to index 0, so the user unknowingly initiated patching for `cdc_acm` instead of `cp210x`.
  2. **Incomplete Driver Support:** `patch_driver.py` lacked implementation for `cdc_acm` and `pl2303`, falling back to an inert stub that did not inject `disable_dtr_rts`.
  3. **Non-Fatal Verification:** `uart_kernel_patch.sh` emitted a `warn` instead of `die` when `disable_dtr_rts` was absent in sysfs, returning exit code 0 and causing a false-positive success log.
* **Decision:**
  - Implemented complete deep-patch support for `cdc_acm` and `pl2303` in `src/core/patch_driver.py`.
  - Made sysfs parameter verification strictly fatal in `src/core/uart_kernel_patch.sh` (`die` on missing parameter).
  - Prioritized `ttyUSB*` ahead of `ttyACM*` and injected `udevadm` device model descriptions directly into the ComboBox.
  - Dynamically branded install/patch buttons with target driver names (e.g. `Install Kernel Shield (cp210x)`).
* **Consequences:** Physical UART bridges are selected first; all 5 major USB-UART/ACM drivers are fully protected; zero false-positive success logs.

### [2026-11-06] ADR-14: Action Row Consolidation (70/30) & Elimination of Redundant Rebuild
* **Context:** The GUI previously displayed redundant actions (`Install Kernel Shield` inside the hero card + `Rebuild Patch` / `Restore` row below). Furthermore, once a driver was already patched and operating (`PATCHED ACTIVATED` / `PATCHED INACTIVE`), displaying a 70%-width `Rebuild Patch` button was confusing, redundant for daily use, and risked accidental recompilation/port disconnect.
* **Decision:**
  1. **Consolidated Action Row (70/30 Split):**
     - Removed `btn_install` from the hero card, keeping only the bottom 2 action buttons.
     - Bottom row configured with `stretch=7` for Button 1 and `stretch=3` for Button 2.
  2. **State-Driven Button Visibility:**
     - **`SYSTEM DEFAULT` / `NO DEVICE`**:
       - Button 1 (`btn_patch`): Visible, primary CTA `#2563eb` with text `Patch Driver (<driver>)`.
       - Button 2 (`btn_restore`): Visible, disabled with tooltip: `"Cannot restore: driver is already the original factory driver."`.
     - **`PATCH ACTIVE` / `PATCH INACTIVE`**:
       - Button 1 (`btn_patch`): **Hidden completely** to eliminate confusion and focus user attention on the Toggle Switch.
       - Button 2 (`btn_restore`): Expands to full width with text `Restore Original Driver (<driver>)`, enabled with subtle border and red hover highlight.
  3. **Developer Rebuild Access:**
     - Right-click context menu on the Hero Card provides `Force Rebuild Driver (<driver>)`.
     - Keyboard shortcut `Ctrl+Shift+R` triggers forced rebuild.
  4. **Direct Status Badges:**
     - Removed all icons from the status badges.
     - Standardized on exact terms: `PATCH ACTIVE`, `PATCH INACTIVE`, `SYSTEM DEFAULT`, `NO DEVICE`.
     - Upgraded typography and padding (`PILL_STYLE_BASE`: 12px bold, 5px 14px padding, 8px radius).
* **Consequences:** Clean visual hierarchy; zero button redundancy; focus remains 100% on the toggle switch when protected; developer rebuild options remain readily accessible via shortcut and context menu.

### [2026-11-06] ADR-15: Synchronized Light Semantic Log Console with Visual Outcome Banners
* **Context:** The activity log previously rendered all messages in monochrome gray inside a white box. Success, errors, build steps, and action triggers looked identical, making it difficult for users to visually confirm whether long operations (patching, compiling, restoring) succeeded or failed.
* **Decision:**
  1. **Synchronized Light Console (`#ffffff`):**
     - Retained pure white `#ffffff` background with `#cbd5e1` border and rounded 8px corners to preserve 100% theme consistency with the hero card and controls.
     - Monospaced typography with crisp rendering and comfortable padding (`8px 10px`).
     - Minimalist light vertical scrollbar styling.
  2. **Semantic Color Highlighting on Pure White Background (No Text Background Chips):**
     - **Action Header (`[ACTION]`):** Bold blue (`#1d4ed8`) with prefix `▶`.
     - **Success Outcome (`[DONE]` / `[SUCCESS]`):** Bold forest green (`#15803d`) with prefix `✓` (no background highlight).
     - **Failure Outcome (`[FAIL]` / `[ERROR]`):** Bold crimson red (`#dc2626`) with prefix `✗` (no background highlight).
     - **Milestone Steps (`[OK]`):** Forest green (`#16a34a`) with checkmark `✓`.
     - **Step Errors (`[ERR]`):** Crimson red (`#dc2626`) with crossmark `✗`.
     - **Warnings (`[WARN]`, `[!!]`):** Amber (`#b45309`) with warning sign `⚠`.
     - **Cancel Notice (`[CANCEL]`):** Neutral muted slate (`#64748b`) with prefix `⊘`.
     - **Background/Compiler Output:** Soft muted slate (`#64748b` for indented lines, `#334155` for standard text).
  3. **Auto-Scrolling:**
     - Dynamically scrolls `QPlainTextEdit` to the maximum vertical scroll value upon each new line appended.
* **Consequences:** Seamless aesthetic consistency across the light interface; instant visual comprehension of operation outcomes without visual jarring.

### ADR-16: Prominent Status Badge Architecture with High-Contrast Theming
* **Status:** Accepted (2026-11-06)
* **Context:** The status badge in the hero card (`lbl_pill`) conveys critical hardware driver state (`PATCH ACTIVE`, `PATCH INACTIVE`, `SYSTEM DEFAULT`). The previous `12px` font with subtle `1px` pastel border looked like a secondary tag rather than the primary visual focal point.
* **Decision:**
  - Increased typography size from `12px` to `14px` (`font-weight: bold; letter-spacing: 0.5px;`).
  - Increased padding from `5px 14px` to `7px 18px` with rounded radius `9px` (height scaled from 27px to 36px).
  - Doubled border thickness to `2px solid` with rich, high-contrast Tailwind palette:
    - `PATCH ACTIVE`: Background `#dcfce7` (Emerald 100), Border `#10b981` (Emerald 500), Text `#047857` (Emerald 700).
    - `PATCH INACTIVE`: Background `#fef3c7` (Amber 100), Border `#f59e0b` (Amber 500), Text `#92400e` (Amber 800).
    - `SYSTEM DEFAULT`: Background `#f1f5f9` (Slate 100), Border `#94a3b8` (Slate 400), Text `#1e293b` (Slate 800).
  - Scaled animated toggle switch to `48x26` and centered both widgets vertically via `Qt.AlignmentFlag.AlignVCenter`.
* **Consequences:** Immediately draws user attention to the current driver protection state while maintaining strict light-theme harmony.

### ADR-17: Self-Healing Stock Driver Recovery with Dynamic DPKG/APT Resolution
* **Status:** Accepted (2026-11-06)
* **Context:** If the backup directory (`/var/backups/uart_dtr_patch/`) or `.orig` file is manually removed by a user or cleanup script, `cmd_restore` would fail with an unrecoverable `die` abort.
* **Decision:**
  - Implemented `recover_stock_module()` self-healing fallback triggered whenever the local backup file is absent.
  - Dynamically resolves the exact parent kernel package owning the target module file on the running system using `dpkg -S "$target_orig"` (e.g. `linux-modules-extra-$(uname -r)` across generic, lowlatency, oem, hwe).
  - Automatically fetches the official deb package via `apt-get download "$pkg"`, extracts only the pristine stock `.ko` file via `dpkg-deb -x`, and populates the backup cache before completing the restore.
  - Secondary fallback: If APT/network is unavailable, compiles clean unpatched source directly via `prepare_source` + `build_module` (matching module compression `.ko`, `.zst`, `.xz`, `.gz`).
  - Automatically adapts to any supported driver (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`, `cdc_acm`).
  - Prompts user confirmation explicitly before performing APT recovery:
    - In GUI: Displays dedicated `QMessageBox.question` warning that local backup is missing and asking to download stock driver from Ubuntu APT.
    - In CLI: Prompts interactive confirmation `read -rp` unless `-y` is supplied.
* **Consequences:** Eliminates single-point-of-failure on backup files. Restore operations always succeed even if user purged backups.

### ADR-18: Fixed Window Dimension Optimization (520x420) for Single-Line Status Logs
* **Status:** Accepted (2026-11-06)
* **Context:** The original window size was `420x500`. At 420px width, standard status lines (e.g., `[SUCCESS] PATCH ACTIVE set via sysfs (instant).`, `[DONE] Driver 'cp210x' patched and reloaded successfully!`) were truncated into multiple wrapped lines, making the console feel cramped and segmented. Conversely, with the streamlined pipeline step logs (ADR-19), a 520px height left excessive unused vertical whitespace.
* **Decision:**
  - Expanded `WINDOW_WIDTH` from `420` to `520px` to guarantee single-line log display without line breaks.
  - Adjusted `WINDOW_HEIGHT` to `420px` (aspect ratio ~1.24:1 landscape) to perfectly frame the Hero Card, Action Buttons, and concise 5-line activity log without redundant empty space.
  - Retained rigid fixed-size enforcement (`setFixedSize(520, 420)`) per user requirement to preserve widget layout stability and compact floating tool ergonomics.
* **Consequences:** All primary status, milestone, and outcome log lines render completely on a single unbroken line while preserving a compact, visually balanced, distraction-free control panel footprint.

### ADR-19: Pipeline Step Log Architecture for Patch and Restore Operations
* **Status:** Accepted (2026-11-06)
* **Context:** Previously, the core script printed 15-20 unnumbered verbose log lines during patching and restoration (internal path locations, temporary unbind/unload chatter, static feature descriptions), which cluttered the console and buried critical step milestones.
* **Decision:**
  - Refactored `cmd_patch()` into 4 distinct numbered milestones:
    - `[1/4] Preparing kernel source (<stem>.c)... [OK]`
    - `[2/4] Applying DTR/RTS reset shield patch... [OK]`
    - `[3/4] Compiling kernel module (<stem>.ko)... [OK]`
    - `[4/4] Installing & activating in kernel RAM... [OK]`
    - `[DONE] Driver '<module>' patched successfully (PATCH ACTIVE).`
  - Refactored `cmd_restore()` into 3 distinct numbered milestones:
    - `[1/3] Unloading patched driver from RAM... [OK]` (or `Recovering stock driver from Ubuntu APT... [OK]` if backup missing)
    - `[2/3] Restoring original stock driver file... [OK]`
    - `[3/3] Reloading factory kernel module... [OK]`
    - `[DONE] Original Ubuntu driver restored (SYSTEM DEFAULT).`
  - Internal low-level messages redirected to `detail()` helper, activated only when `-v` or `--verbose` is specified.
  - Enhanced `_format_log_line()` in PyQt GUI to parse `m_step_ok` (`✓ [OK]`) and `m_step_err` (`✗ [ERR]`) with high-contrast formatting on pure white background.
* **Consequences:** Operations fit within 5-6 clean single lines in the 520x520 console without scrolling. Users see immediate progress awareness and exact point of failure if an error occurs.

### ADR-20: System Tray Companion with Quick Toggle and Hide-to-Tray Lifecycle
* **Status:** Accepted (2026-11-06)
* **Context:** Embedded developers switch frequently between debugging serial output (requires reset shield active) and flashing firmware (requires DTR/RTS assertions to trigger MCU bootloader). Leaving a 520x420 window constantly on screen occupies valuable desktop space across IDEs and terminals, while closing and reopening the app introduces workflow friction.
* **Decision:**
  - Integrated `QSystemTrayIcon` lifecycle into `UARTShieldApp`:
    - Intercepted `closeEvent` (and `Escape` key): If system tray is available and not a forced exit, silently hides the window to tray (`event.ignore()`, `self.hide()`) without disturbing popup notifications.
    - If tray is unavailable on the desktop environment (e.g. headless/minimal WM), falls back gracefully to standard window close (`event.accept()`).
    - Added global shortcut `Ctrl+Q` and Tray Context Menu `Quit` to terminate the process cleanly via `_force_quit = True` and `QApplication.quit()`.
  - Implemented dynamic 22x22 HiDPI USB-UART adapter icon with real-time status pip (`_make_tray_icon`):
    - Scaled at 2.0 device pixel ratio (44x44 physical canvas mapped to 22x22 logical display) for razor-sharp rendering on Retina/4K/GNOME fractional scaling.
    - Metaphor: Minimalist USB Type-A metal connector with dual contact cutouts and obsidian adapter body (`#1e293b`), consistent with modern desktop system icons (Docker, Wireshark, VSCode).
    - Status Badge Pip (bottom-right corner) with protective cutout barrier:
      - `PATCH ACTIVE`: Emerald pip (`#10b981`, border `#047857`) with white checkmark (`✓`) indicating active hardware reset protection.
      - `PATCH INACTIVE`: Amber pip (`#f59e0b`, border `#b45309`) with white horizontal pause/bypass bar (`—`) denoting bootloader/flash pass-through mode.
      - `SYSTEM DEFAULT`: Slate pip (`#94a3b8`, border `#475569`) with white center dot signifying unpatched factory driver.
      - `NO DEVICE`: Dotted outline adapter body (`#94a3b8`, `Qt.PenStyle.DashLine`) with translucent fill for standby/disconnected state.
  - Implemented Tray Context Menu:
    - Header: Displays active device, port, and driver state (disabled informational row).
    - Quick Toggle: Checkable `Block Reset Pins (Patch Active)` action that writes instantly to sysfs parameter (`/sys/module/<driver>/parameters/disable_dtr_rts`) without elevating unless needed, reflecting state directly via instant icon color switch (<2ms).
    - Completely avoids `QSystemTrayIcon.showMessage()` or popup toasts, ensuring zero desktop distractions and zero FreeDesktop SNI status glitches.
    - Open Control Panel: Restores, activates, and raises the main window.
    - Quit: Clean process exit.
  - Left-click or double-click on tray icon restores and brings window to focus.
  - Real-time synchronization & Glitch Prevention:
    - Pre-caches static `QIcon` objects for all 4 states (`active`, `inactive`, `default`, `none`) to eliminate runtime re-allocation and DBus pixmap deserialization race conditions.
    - Resolves physical hardware devices via `refresh_devices()` prior to `_setup_tray()`, initializing the tray directly with the accurate state (preventing the GNOME AppIndicator fallback warning/exclamation icon glitch).
    - Signature-based diffing in `refresh_devices()`: prevents clearing combobox and zeroing `self.devices` on routine 3000ms timer ticks unless hardware is physically plugged or removed, eliminating spurious state transitions.
* **Consequences:** Enables zero-friction, instantaneous single-click toggle of MCU reset shield from top panel without window clutter, transforming the application into a persistent, unobtrusive status bar companion.

### [2026-11-06] ADR-21: Background Resource Profiling & Zero-Subprocess Low-Power Optimization
* **Context:** The application operates as a long-running background tray companion. Periodic polling (spawning `udevadm` and `fuser` every 3000ms) caused unnecessary CPU context switches and process table churn.
* **Profiling Findings:**
  - Initial RSS: ~85.4 MB; USS (True Private Memory): ~55-57 MB. (Note: A 100% empty `QApplication` baseline in PyQt6 on Linux accounts for ~43 MB USS / ~67 MB RSS, meaning application widgets, tray, styling, and graphics only consume ~8-12 MB).
  - Background CPU utilization: ~0.07% idle, but periodically spawned 20-40 child processes/minute (`udevadm`, `fuser`).
* **Optimizations Implemented:**
  1. **Zero-Fork Pure Python Metadata Resolution:** Replaced `subprocess.check_output(["udevadm", ...])` with direct read of `/run/udev/data/c<major>:<minor>` and sysfs product descriptors (`/sys/class/tty/{port}/device/../product`), yielding 50x faster execution (0.05ms vs 2.4ms) with zero spawned child processes.
  2. **Hardware List Diffing:** Caches `raw_ports` from `/dev`. If the physical device list is unchanged, metadata extraction and combobox rebuilds are completely bypassed.
  3. **Conditional Port-Lock Inspection:** Guarded `_check_port_lock()` with `if not self.isVisible(): return None, None`. Bypasses `fuser` process inspection when hidden in tray, since lock warnings only apply to the main dialog.
  4. **Adaptive Polling Rate:** Switches timer interval from 3000ms (when visible) to 5000ms (when hidden in tray), cutting idle timer wakeups by 40%.
  5. **Memory Heap Trimming:** Invokes `gc.collect()` and `libc.malloc_trim(0)` on `closeEvent` (minimize to tray), releasing freed virtual heap pages immediately back to the OS.
  6. **Bounded Log Buffer:** Added `self.txt_log.setMaximumBlockCount(1000)` to prevent unbounded memory growth from long-running command output.
* **Results:**
  - Child processes spawned in background: **0** (eliminated 100% of periodic subprocess forks).
  - CPU utilization in background: **0.00%** (CPU time over 16s benchmark: 0.0100s).
  - Context switches reduced by **>90%**.

### [2026-11-06] ADR-22: Standalone Single Executable Packaging with PyInstaller
* **Context:** User requested packaging the entire project into a single standalone executable file (`Linux_Serial_Patcher`), matching the structure and distribution format of `Gremsy Firmware Debug Tools` (ELF 64-bit LSB stripped binary, ~60MB).
* **Architecture & Implementation:**
  - Integrated PyInstaller packaging with `--onefile --windowed`.
  - Bundled core driver patcher scripts into the binary payload via `--add-data`:
    - `src/core/uart_kernel_patch.sh -> core/`
    - `src/core/patch_driver.py -> core/`
  - Dynamic `sys._MEIPASS` runtime asset resolution:
    - Updated `src/gui/gui.py` to detect `sys.frozen` and resolve `CORE_SCRIPT = os.path.join(sys._MEIPASS, "core", "uart_kernel_patch.sh")`.
    - Automatically enforces `0o755` executable permissions on `sys._MEIPASS`, `core/`, `uart_kernel_patch.sh`, and `patch_driver.py` at startup, ensuring seamless `pkexec` root execution without permission faults.
  - Implemented automated one-click build script [`build.sh`](file:///home/minhtan/Desktop/Script/LinuxUART/scripts/build.sh):
    - Automatically installs PyInstaller if missing, compiles with `--clean --noconfirm`, and copies the final binary directly to the project root: `Linux_Serial_Patcher` (56MB ELF executable).
* **Consequences:** The application is now fully portable. Users can copy the single `Linux_Serial_Patcher` binary to any Linux machine and run it directly without installing Python, PyQt6, or dependencies.

### [2026-11-06] ADR-23: Folder Restructuring for Developer Hygiene & Single-Click Release
* **Context:** The repository root previously held mixed artifacts: standalone executable, build scripts, development launchers, and technical docs, alongside temporary PyInstaller build directories (`build/`, `dist/`, `*.spec`).
* **Decision:**
  - Root: Retains only `Linux_Serial_Patcher` (56MB standalone binary for instant single-click execution) and `README.md`.
  - `docs/`: Technical context and architecture records (`MEMORY.md`, `AGENT.md`).
  - `scripts/`: Development and packaging automation (`run.sh` for source execution, `build.sh` for binary recompilation).
  - `src/`: Clean modular source code (`src/core/`, `src/gui/`).
  - Cleaned and auto-purged all transient build artifacts (`build/`, `dist/`, `*.spec`).
* **Consequences:** Pristine workspace layout matching commercial tools like Gremsy Firmware Debug Tools while keeping source code, build scripts, and documentation strictly modularized.

### [2026-11-06] ADR-24: "Start Minimized on Boot" Autostart Integration via XDG Desktop Entry
* **Context:** User requested seamless autostart on system boot so serial DTR/RTS reset protection is active from the moment the user logs in, without requiring manual app launch.
* **Architecture & Implementation:**
  - Added CLI flag support: `--minimized` (or `-m`) in `src/gui/gui.py` `main()`.
  - When `--minimized` is passed and system tray is available:
    - Bypasses `window.show()`.
    - Automatically initializes tray icon, sets refresh timer to 5000ms background interval, and trims memory via `_trim_memory()`.
    - Window remains completely hidden until user explicitly clicks the tray icon or selects "Open Control Panel".
  - Two-Way Synchronized UI Control:
    - Added checkable action in System Tray context menu: `Start Minimized on Boot`.
    - Added checkable checkbox in main window footer: `Start on boot`.
    - Both controls are bidirectionally synchronized without signal recursion.
  - XDG Autostart Specification Compliance:
    - Manages `~/.config/autostart/linux-serial-patcher.desktop`.
    - Resolves executable dynamically (`sys.executable` if frozen, or root `Linux_Serial_Patcher` binary, or `scripts/run.sh`).
    - Automatically renders and exports the vector USB plug icon to `~/.local/share/icons/linux-serial-patcher.png` (64x64) for desktop environment icon integration.
* **Consequences:** End-users can enable/disable system startup with a single click from either the tray or the main window, converting the tool into a persistent background hardware protection daemon.

### [2026-11-09] ADR-26: Hardware Reset Trigger (Autonomous DTR/RTS Pulse Delivery)
* **Context:** When debugging or after configuring MCUs/gimbals, users often need to reset the device. Because the patch actively blocks DTR/RTS resets, users had to physically disconnect the USB cable or press the board's hardware reset button.
* **Decision:** Implemented a one-click "Trigger Reset" mechanism on both GUI (`Reset Device` button in footer, shortcut `Ctrl+T`) and System Tray (`Trigger Reset (<port>)` action).
* **Consequences:** Eliminates physical cable replugging while keeping the shield fully active during normal operation. Does not block GUI or tray event loop.

### [2026-11-09] ADR-27: Hardware Pin Mapping & Smart Flashing Bypass (Sequence Pattern)
* **Context:** Firmware flashing tools (`esptool`, `avrdude`, `stm32flash`) need DTR/RTS toggles to enter bootloader mode, but a strict deep patch blocks all toggles. Additionally, different boards wire DTR/RTS differently (e.g. DTR=Reset vs DTR=Boot).
* **Decision:**
  1. **Pin Mapping Configuration:** Added user-configurable `dtr_role` and `rts_role` in `PreferencesDialog` (saved to `~/.config/kernel-uart-patcher/config.json`) with bidirectional automatic inversion.
  2. **Smart Flashing Bypass (Sequence Pattern Detection):** Added `smart_bypass` kernel module parameter (default: `true`). In kernel driver `tiocmset`, single `open()` events are 100% blocked, while rapid alternating toggle sequences ($\ge 2$ within 600ms) are recognized as intentional flashing sequences and permitted.
  3. **Role-Aware Reset & Bootloader Mode:** `ResetWorker` now supports both normal reboot (pulses Reset line while holding Boot inactive) and dedicated Bootloader mode (asserts Boot, pulses Reset, releases Boot), accessible via GUI Settings and System Tray.
* **Consequences:** Flashing tools work out of the box without manual shield toggling, while single-open resets (gTune, monitors) remain completely blocked. Preserves 0.00% background CPU and 0 subprocesses.

### [2026-11-10] ADR-28: Rebrand Project Identity to `Linux Serial Patcher`
* **Context:** The previous title `Kernel UART Patcher` was technically imprecise: the tool does not patch native SoC/on-chip UART hardware controllers (8250/PL011) or the monolithic kernel core, but specifically targets USB-to-Serial adapter drivers (`drivers/usb/serial/*`) and modem control lines (DTR/RTS).
* **Decision:**
  - Officially rebranded the desktop application, executable, and documentation to **`Linux Serial Patcher`**.
  - Binary executable: `Linux_Serial_Patcher` (standalone ELF binary).
  - Config directory: `~/.config/linux-serial-patcher` with automatic backward-compatible fallback to legacy `~/.config/kernel-uart-patcher`.
  - Udev rule: `/etc/udev/rules.d/99-linux-serial-patcher.rules`.
* **Consequences:** Accurate technical alignment with Linux serial subsystem naming conventions, eliminated ambiguity regarding hardware UART vs USB-serial bridges.

### [2026-12-03..07] ADR-29: Modular `v2.0`/`v2.1` PyQt6 Architecture, `updates/serial-patcher/` Isolation, Port Filter & Direct Sysfs Toggle
* **Context:** As the codebase grew beyond a single `gui.py` script, maintainability, automated CI testing, and clean branding (`Serial Patcher`) required modular separation, hardware-backed serial filtering, and frictionless runtime toggling.
* **Decision:**
  1. **Modular GUI & Packaging (`v2.0` -> `v2.1`):** Split the GUI into `src/gui/` (`main.py`, `app.py`, `widgets.py`, `scanner.py`, `workers.py`, `tray.py`, `styles.py`, `constants.py`) with `gui.py` kept as a backwards-compatible wrapper, `Serial_Patcher` as the standalone ELF binary, Ubuntu 22.04 GLIBC 2.35 Docker build (`Dockerfile.build`, `scripts/build_docker.sh`), and automated `scripts/verify.sh` + GitHub Actions CI.
  2. **Driver Override Isolation:** Install patched modules into `/lib/modules/$(uname -r)/updates/serial-patcher/` alongside DKMS auto-rebuild and `/etc/modprobe.d/serial-patcher-<mod>.conf`.
  3. **UI Streamlining & Port Filter:** Fixed `580x540` frameless 2-card Light Mode window (`CustomTitleBar` with Close `✕` button only), `PATCH ACTIVE` / `PATCH INACTIVE` / `SYSTEM DEFAULT` / `NO DEVICE` status badges, `ACTIVITY LOG` header (`Copy` with transient `Copied` state, `Clear`), `Port Filter` (`USB`, `ACM`, `Serial` with last-checked lock guard), and automatic `.venv`/`venv` activation across `build.sh`, `verify.sh`, and `run.sh`.
  4. **Direct Sysfs Toggle Fast-Path:** Restored direct Python write to `/sys/module/<driver>/parameters/disable_dtr_rts` on toggle (`<1 ms`) with `CommandWorker` (`pkexec`) fallback on `PermissionError`/`OSError`.
* **Consequences:** Clean module boundaries, automated QTest/pytest coverage (`>= 65%` gate), and instant passwordless toggling whenever udev `0666` permissions are active.

### [2026-12-07] ADR-30: 2-Line System Tray Status Header, Soft Halo Ring Icon & `Switch Port` Submenu
* **Context:** Single-line tray status text with emoji glyphs looked cramped and rendered washed-out when the informational menu row was disabled (`setEnabled(False)`), and multi-adapter users needed a quick way to switch active ports from the tray.
* **Decision:**
  - Split tray status into two disabled rows (`tray_act_device` showing `/dev/ttyUSBx` without an icon; `tray_act_status` showing `<Driver> · <STATUS>` formatted via `_format_driver_name()` with a `16x16` HiDPI Soft Halo Ring icon from `make_status_dot_icon()`).
  - Registered `icon.addPixmap(pixmap, QIcon.Mode.Disabled)` in `make_status_dot_icon()` so status dot colors stay crisp on disabled menu actions.
  - Hid `tray_act_status` when no device is connected (`No Device Connected` stays clean without an icon), and added a checkable `Switch Port` submenu (`<port> (<Driver>) · <STATUS>`, hidden when `<= 1` device) without item icons so Qt/GNOME radio indicators remain intact.
* **Consequences:** Clear visual hierarchy in the tray menu across single-device, multi-device, and disconnected states.

### [2026-12-07] ADR-31: Unified Frameless Modal `PreferencesDialog` & Subpixel Anti-Aliased `QPainter` Slate Controls
* **Context:** `PreferencesDialog` still used OS-native window borders and `QGroupBox` frames, inconsistent with `ConfirmDialog` and the main window. Meanwhile, Qt6's stylesheet engine rendered `border: 1px solid; border-radius: 8px;` on `QComboBox` and buttons with corner aliasing—most visibly on high-contrast hover borders.
* **Decision:**
  - Converted `PreferencesDialog` into a frameless rounded modal (`#preferences_card`, `460px` card width) with `_BackdropOverlay` (backdrop click / `Esc` dismiss), flat `#e2e8f0` dividers separating `HARDWARE PIN ROLE MAPPING`, `PORT FILTER`, and `SYSTEM STARTUP`, and shared `DIALOG_BUTTONS_STYLESHEET`.
  - Added `paint_rounded_surface()` and `SmoothButton(QPushButton)` in `src/gui/widgets.py`, and upgraded `PortComboBox.paintEvent()` to draw subpixel-inset anti-aliased rounded surfaces/borders directly via `QPainter` over transparent QSS borders (`border: 1px solid transparent; outline: none;`).
  - Standardized all bordered controls and hover/focus states on a unified neutral Slate palette (`#f1f5f9` hover fill, `#94a3b8` `1.0px` hover/focus border) matching `Restore`.
* **Consequences:** Crisp, artifact-free rounded corners across all controls and complete visual parity between the main window, `PreferencesDialog`, and `ConfirmDialog`.

### [2026-12-07..08] ADR-32: Kernel Sysfs `trigger_reset`, Silent GNOME Tray, Concise Log & `StatusPill` (`v2.2`)
* **Context:** Users needed deliberate hardware reset even when `/dev/ttyUSB*` is exclusively locked (`TIOCEXCL`) by another app, Ubuntu GNOME `ubuntu-appindicators` replaced the tray icon with `dialog-information`/`dialog-warning` whenever `showMessage()` triggered `NeedsAttention`, verbose timestamped logs clutter-shifted `[OK]` badges when the `6px` scrollbar appeared, and the `PATCH ACTIVE` status badge needed stronger contrast with a thinner border.
* **Decision:**
  - Exposed write-only `/sys/class/tty/<tty>/device/trigger_reset` (`DEVICE_ATTR_WO(trigger_reset)` in C + udev `0222` permission) on `cp210x`, `ch341`, `ftdi_sio`, and `pl2303` (`cdc_acm` excluded), with `ResetWorker` trying sysfs first before falling back to `ioctl` + `EBUSY` rebuild hint.
  - Kept all System Tray quick actions silent (no `QSystemTrayIcon.showMessage()`).
  - Simplified Activity Log to 5 concise tags (`[RUN]`, `[OK]`, `[ERR]`, `[WARN]`, `[INFO]`) without timestamps and computed `tab_x` with scrollbar-reserved width so `[OK]` columns stay aligned across the scrollbar threshold.
  - Introduced `StatusPill(QLabel)` (`0.75px` anti-aliased `QPainter` border) and `status_badge_palette()` using Emerald/Amber `100/300/800` tones.
* **Consequences:** Locked-port resets work without disarming `disable_dtr_rts` or prompting for `pkexec`, tray icons remain reliable under GNOME AppIndicators, and UI/log visuals stay crisp and aligned.

### [2026-12-08] ADR-33: Non-Blocking Port-Lock Checks, Zero-Wakeup Self-Pipe Hotplug & Tray Snapshot Dedup
* **Context:** Synchronous `subprocess.run(["fuser", port_path])` without timeout ran inside `_update_selected_info()` on every 8s/12s refresh tick; `UdevHotplugMonitor` woke up every `0.5s` and closed its socket across threads; and `_update_tray()` / `_update_tray_switch_menu()` cleared and rebuilt the DBus/Qt menu on every refresh tick even when state had not changed.
* **Decision:**
  - Added `timeout=1.5` to `fuser` in `scanner.check_port_lock()` and moved probing off the UI thread into `PortLockWorker(QThread)` guarded by monotonic `request_id` and current-port checks to ignore stale results.
  - Added a non-blocking `os.pipe()` wakeup fd to `UdevHotplugMonitor` so `select([self._sock, self._wake_r])` blocks with zero idle wakeups, wakes immediately via `os.write(self._wake_w, b"\x01")`, and performs all socket/pipe closing inside `run()`'s `finally` block.
  - Added `_tray_last_snapshot` and `_tray_switch_last_snapshot` in `UARTShieldApp` so `_update_tray()` and `_update_tray_switch_menu()` skip redundant updates when state and submenu entries are unchanged.
* **Consequences:** Zero UI freezes from slow `fuser` runs, zero idle wakeups or cross-thread socket close races in `UdevHotplugMonitor`, and zero redundant tray/submenu DBus churn.

### [2026-12-08] ADR-34: Refined Light Mode Polish, Hybrid Footer Progress Bar & `[ERR]` / `Succeed` Log Normalization (`v2.3`)
* **Context:** Further daylight UI review identified several ergonomic and visual polish gaps: raw Unicode emojis/monospace brackets lacked crispness compared to vector strokes, the empty span between the status badge row and toggle switch gave no text hint, `btn_restore` enabled/disabled contrast was subtle, colored body text in Activity Log competed visually with leading semantic tags, unbracketed `Error ...` output (e.g., `pkexec`) rendered without `[ ]`, and background patch/restore operations needed clearer visual progress than a text spinner alone.
* **Decision:**
  - **Light Mode Surface & Controls:** Updated canvas background to `#f1f5f9` with `#dce3ec` hairline borders, `20px` `CustomTitleBar` left alignment, vector icon renderer `draw_vector_icon()`, anti-aliased `DriverPill`, companion `lbl_switch` (`"Block Reset Pin"`) synchronized via `_set_switch_enabled()`, unified `34px` main-card control heights (`#ffffff`/`#cbd5e1` on enabled `btn_restore`), and `28px` footer buttons spaced `10px` apart.
  - **Hybrid Footer Progress Bar + Braille Spinner:** Added `FooterProgressBar` (`220x5px` gradient `#3b82f6 -> #2563eb` with `#cbd5e1` hairline border and shimmer sweep) `4px` below `"⠋  <task>..."` (`#1e293b` active text, hidden when idle), sliding in indeterminate mode while awaiting `pkexec`/short tasks and smoothly stepping determinately via `parse_step_progress()` on `[x/y]` output across single and batch worker commands.
  - **Consistent Tag Styling & Completion Status:** Updated `format_log_line()` (`src/gui/widgets.py`) to bold-color only leading semantic tags (`#0f172a`/`#334155` body), normalized bare `Error:` / `Error ...` lines to `[ERR]` (`src/gui/main.py` startup check updated too), and standardized worker completion flashes on `... Succeed` (`src/gui/workers.py`).
* **Consequences:** Cohesive vector Light Mode aesthetics, clear determinate/indeterminate progress feedback without bloating footer height, and uniform bracketed Activity Log tags across both GUI and `pkexec`/core output.

---

## 3. Known Gotchas & Constraints

1. **Background Processes Holding Serial Ports:**
   - If an application (e.g. `./main`, `minicom`, `screen`) has an open file descriptor on `/dev/ttyUSB*`, `rmmod` will fail even after unbind. Check `fuser /dev/ttyUSB*` or `lsof /dev/ttyUSB*` if unbind hangs.
2. **`set -euo pipefail` in Bash:**
   - Do NOT pipe `lsmod | grep <module>` directly under `set -e` as `grep` returning non-zero causes immediate script termination. Instead check `[ -d "/sys/module/<mod>" ]`.
3. **Core Preservation Rule:**
   - Files in [`src/core/`](file:///home/minhtan/Desktop/Script/LinuxUART/src/core) are tested, verified, and committed. Do NOT modify core logic unless explicitly authorized by the user.
4. **Remote Push Policy:**
   - NEVER run `git push` (branches or tags) to remote repositories automatically unless the user explicitly requests or commands it. All commits must remain local until instructed.

---

## 4. Current Roadmap & Active Milestones
* [x] Core 5-layer deep patch for `cp210x` verified on hardware.
* [x] Safe unbind and automatic restore verified.
* [x] Modular PyQt6 Light Mode GUI (`v2.3`) with vector icons, `DriverPill`, `FooterProgressBar`, system tray, `Port Filter`, `StatusPill`, async port-lock checks, self-pipe hotplug, and tray snapshot dedup.
* [x] Kernel sysfs `trigger_reset` across the 4 `usb-serial` drivers (`cp210x`, `ch341`, `ftdi_sio`, `pl2303`) verified with `kbuild` (`7.0.0-44-generic`) and 30 bundled kernel snapshots (`5.15`–`7.0`).
* [x] Standalone `Serial_Patcher` PyInstaller binary + Ubuntu 22.04 GLIBC 2.35 Docker build & release packaging scripts.
* [x] Automated pytest + QTest offscreen suite (`>= 65%` coverage gate) and GitHub Actions CI workflow.
* [ ] Hardware-in-the-loop verification across all remaining USB-UART bridges (`ch341`, `ftdi_sio`, `pl2303`, `cdc_acm`).

