"""
Main application window and state machine for Serial Patcher v2.0.
"""

import html
import os

from PyQt6.QtCore import QEasingCurve, QPropertyAnimation, QTimer, Qt
from PyQt6.QtGui import (
    QActionGroup,
    QIcon,
    QKeySequence,
    QShortcut,
    QTextBlockFormat,
    QTextCursor,
    QTextOption,
)
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSystemTrayIcon,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from constants import (
    APP_NAME,
    APP_VERSION,
    AUTOSTART_FILE,
    load_user_config,
    trim_memory,
)
from scanner import (
    check_port_lock,
    has_patched_module,
    list_serial_ports,
    get_port_metadata,
    read_driver_shield_state,
)
from styles import MAIN_WINDOW_STYLESHEET
from tray import make_status_dot_icon, make_tray_icon, write_autostart_entry
from widgets import (
    AnimatedToggle,
    ConfirmDialog,
    CustomTitleBar,
    DriverPill,
    FooterProgressBar,
    PortComboBox,
    PreferencesDialog,
    SmoothButton,
    StatusPill,
    WarningIcon,
    format_log_line,
    parse_step_progress,
    split_step_status,
)
from workers import BatchCommandWorker, CommandWorker, PortLockWorker, ResetWorker, UdevHotplugMonitor


class UARTShieldApp(QWidget):
    """
    @brief Ultra-compact modern minimalist control widget for serial DTR/RTS reset shield.
    """
    WINDOW_WIDTH = 580
    WINDOW_HEIGHT = 540

    SPINNER_FRAMES = ["⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏"]

    def __init__(self, start_minimized: bool = False):
        super().__init__()
        self.start_minimized = start_minimized
        self.devices: list[dict] = []
        self._last_raw_ports: list[str] | None = None
        self.is_operating = False
        self.is_port_locked = False
        self.current_protected = False
        self.current_param_exists = False
        self.active_task_label = ""
        self.spinner_idx = 0
        self._batch_total = 1
        self._batch_index = 0
        self.worker = None
        self._force_quit = False
        self._tray_last_state = ""
        self._tray_last_snapshot = None
        self._tray_switch_last_snapshot = None
        self.tray = None
        self._tray_icons: dict[str, QIcon] = {}
        self.config = load_user_config()
        self._last_tray_click_time = 0.0
        self._port_lock_req_id = 0
        self._port_lock_workers: list[PortLockWorker] = []
        self._last_checked_lock_port = ""

        self._setup_window()
        self._build_ui()
        self._setup_shortcuts()

        # Timers
        self.spinner_timer = QTimer(self)
        self.spinner_timer.timeout.connect(self._step_spinner)

        self.refresh_timer = QTimer(self)
        self.refresh_timer.timeout.connect(self.refresh_devices)
        self.refresh_timer.start(8000)

        self.hotplug_debounce_timer = QTimer(self)
        self.hotplug_debounce_timer.setSingleShot(True)
        self.hotplug_debounce_timer.timeout.connect(self._on_hotplug_debounced)

        self._footer_clear_timer = QTimer(self)
        self._footer_clear_timer.setSingleShot(True)
        self._footer_clear_timer.timeout.connect(self._clear_footer)

        self._copy_feedback_timer = QTimer(self)
        self._copy_feedback_timer.setSingleShot(True)
        self._copy_feedback_timer.timeout.connect(self._reset_copy_button)

        # Zero-latency kernel Netlink uevent monitor
        self.hotplug_monitor = UdevHotplugMonitor(self)
        self.hotplug_monitor.device_changed.connect(self._on_hotplug_event)
        self.hotplug_monitor.start()

        # Initial device scan first, then initialize tray with accurate state
        self.refresh_devices()
        self._setup_tray()

        if self.start_minimized:
            self.hide()
            self.refresh_timer.setInterval(12000)
            trim_memory()

    def _setup_window(self):
        """
        @brief Configure frameless window, fixed geometry, and unified Light Mode styling.
        """
        self.setObjectName("main_window")
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION}")
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(self.WINDOW_WIDTH, self.WINDOW_HEIGHT)
        self._center_on_screen()
        self.setStyleSheet(MAIN_WINDOW_STYLESHEET)

    def _center_on_screen(self):
        """
        @brief Center the main window on the primary display.
        """
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.WINDOW_WIDTH) // 2
            y = geo.y() + (geo.height() - self.WINDOW_HEIGHT) // 2
            self.move(x, y)

    def _setup_shortcuts(self):
        """
        @brief Register global keyboard shortcuts (Space, F5, Ctrl+T, Ctrl+,).
        """
        QShortcut(QKeySequence(Qt.Key.Key_Space), self).activated.connect(self._on_space_pressed)
        QShortcut(QKeySequence("F5"), self).activated.connect(self.refresh_devices)
        QShortcut(QKeySequence("Ctrl+T"), self).activated.connect(self.trigger_reset)
        QShortcut(QKeySequence("Ctrl+,"), self).activated.connect(self.open_preferences)

    def _build_ui(self):
        """
        @brief Construct unified 2-card layout (Custom Title Bar + Control Card + Log Card + Footer).
        """
        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)
        outer_layout.setSpacing(0)

        self.window_frame = QFrame(self)
        self.window_frame.setObjectName("window_frame")
        outer_layout.addWidget(self.window_frame)

        frame_layout = QVBoxLayout(self.window_frame)
        frame_layout.setContentsMargins(1, 1, 1, 1)
        frame_layout.setSpacing(0)

        self.title_bar = CustomTitleBar(f"{APP_NAME} {APP_VERSION}", self)
        frame_layout.addWidget(self.title_bar)

        body = QWidget(self.window_frame)
        body.setObjectName("window_body")
        root_layout = QVBoxLayout(body)
        root_layout.setContentsMargins(14, 12, 14, 12)
        root_layout.setSpacing(12)
        frame_layout.addWidget(body)

        # ----------------------------------------------------------------------
        # Block 1: Unified Control Card
        # ----------------------------------------------------------------------
        self.card = QFrame()
        self.card.setObjectName("control_card")
        self.card.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.card.customContextMenuRequested.connect(self._show_card_context_menu)
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(12)

        # 1a. Port Selector Dropdown & Scan Button
        port_row = QHBoxLayout()
        port_row.setSpacing(10)

        self.combo_ports = PortComboBox()
        self.combo_ports.setFixedHeight(34)
        self.combo_ports.currentIndexChanged.connect(self._on_device_selected)
        self.combo_ports.doubleClicked.connect(self._copy_port_to_clipboard)
        port_row.addWidget(self.combo_ports, stretch=1)

        self.btn_scan = SmoothButton("", icon_kind="refresh")
        self.btn_scan.setObjectName("btn_scan")
        self.btn_scan.setAccessibleName("Refresh devices")
        self.btn_scan.setToolTip("Scan serial ports (F5)")
        self.btn_scan.setFixedSize(34, 34)
        self.btn_scan.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_scan.clicked.connect(self.refresh_devices)
        port_row.addWidget(self.btn_scan)
        card_layout.addLayout(port_row)

        # 1b. Port In-Use Warning Banner (inside card, hidden by default)
        self.port_warning = QFrame()
        self.port_warning.setObjectName("port_warning")
        self.port_warning.setStyleSheet(
            "background-color: #fffbeb; border: 1px solid #fde68a; border-radius: 8px;"
        )
        pw_layout = QHBoxLayout(self.port_warning)
        pw_layout.setContentsMargins(10, 6, 10, 6)
        pw_layout.setSpacing(7)
        self.icon_port_warning = WarningIcon(self.port_warning)
        pw_layout.addWidget(self.icon_port_warning, alignment=Qt.AlignmentFlag.AlignVCenter)
        self.lbl_port_warning = QLabel("Port in use")
        self.lbl_port_warning.setStyleSheet(
            "color: #b45309; font-size: 11px; font-weight: 600; background: transparent; border: none;"
        )
        pw_layout.addWidget(self.lbl_port_warning, stretch=1)
        self._warning_opacity = QGraphicsOpacityEffect(self.port_warning)
        self.port_warning.setGraphicsEffect(self._warning_opacity)
        self._warning_anim = QPropertyAnimation(self._warning_opacity, b"opacity", self)
        self._warning_anim.setDuration(150)
        self._warning_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.port_warning.hide()
        card_layout.addWidget(self.port_warning)

        # 1c. Status Row: Soft-Tinted Status Box + Separate Driver Pill + Switch
        status_row = QHBoxLayout()
        status_row.setSpacing(10)

        self.lbl_pill = StatusPill("CHECKING", state="checking")
        self.lbl_pill.setObjectName("lbl_pill")
        status_row.addWidget(self.lbl_pill, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.lbl_driver_pill = DriverPill("")
        self.lbl_driver_pill.setObjectName("lbl_driver_pill")
        self.lbl_driver_pill.hide()
        status_row.addWidget(self.lbl_driver_pill, alignment=Qt.AlignmentFlag.AlignVCenter)

        status_row.addStretch()

        switch_group = QHBoxLayout()
        switch_group.setContentsMargins(0, 0, 0, 0)
        switch_group.setSpacing(8)

        self.lbl_switch = QLabel("Block Reset Pin")
        self.lbl_switch.setObjectName("lbl_switch")
        switch_group.addWidget(self.lbl_switch, alignment=Qt.AlignmentFlag.AlignVCenter)

        self.switch = AnimatedToggle()
        self.switch.toggled.connect(self._on_switch_toggled)
        switch_group.addWidget(self.switch, alignment=Qt.AlignmentFlag.AlignVCenter)

        status_row.addLayout(switch_group)
        card_layout.addLayout(status_row)

        # 1d. Action Row: Patch Driver (70%) + Restore (30%)
        actions = QHBoxLayout()
        actions.setSpacing(10)

        self.btn_patch = SmoothButton("Patch Driver")
        self.btn_patch.setObjectName("btn_patch")
        self.btn_patch.setFixedHeight(34)
        self.btn_patch.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_patch.clicked.connect(lambda: self.patch_driver(force=False))
        actions.addWidget(self.btn_patch, stretch=7)

        self.btn_restore = SmoothButton("Restore")
        self.btn_restore.setObjectName("btn_restore")
        self.btn_restore.setFixedHeight(34)
        self.btn_restore.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_restore.clicked.connect(self.restore_driver)
        actions.addWidget(self.btn_restore, stretch=3)
        card_layout.addLayout(actions)

        root_layout.addWidget(self.card)

        # ----------------------------------------------------------------------
        # Block 2: Unified Activity Log Panel
        # ----------------------------------------------------------------------
        self.log_card = QFrame()
        self.log_card.setObjectName("log_card")
        log_layout = QVBoxLayout(self.log_card)
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(0)

        log_header = QFrame()
        log_header.setObjectName("log_header")
        log_hdr_layout = QHBoxLayout(log_header)
        log_hdr_layout.setContentsMargins(14, 7, 10, 7)
        log_hdr_layout.setSpacing(4)

        lbl_log_title = QLabel("ACTIVITY LOG")
        lbl_log_title.setObjectName("lbl_log_title")
        log_hdr_layout.addWidget(lbl_log_title)
        log_hdr_layout.addStretch()

        self.btn_copy_log = QPushButton("Copy")
        self.btn_copy_log.setObjectName("btn_log_action")
        self.btn_copy_log.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_copy_log.clicked.connect(self._copy_log_to_clipboard)
        log_hdr_layout.addWidget(self.btn_copy_log)

        self.txt_log = QTextEdit()
        self.txt_log.setObjectName("txt_log")
        self.txt_log.setReadOnly(True)
        self.txt_log.document().setMaximumBlockCount(1000)
        self.txt_log.textChanged.connect(self._update_log_actions)

        self.btn_clear = QPushButton("Clear")
        self.btn_clear.setObjectName("btn_log_action")
        self.btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_clear.clicked.connect(self._clear_log)
        log_hdr_layout.addWidget(self.btn_clear)

        log_layout.addWidget(log_header)
        log_layout.addWidget(self.txt_log)
        self._update_log_actions()

        root_layout.addWidget(self.log_card, stretch=1)

        # ----------------------------------------------------------------------
        # Footer Row (Transient status + progress bar on left, actions on right)
        # ----------------------------------------------------------------------
        ftr = QHBoxLayout()
        ftr.setContentsMargins(0, 0, 0, 0)
        ftr.setSpacing(10)

        footer_status = QVBoxLayout()
        footer_status.setContentsMargins(0, 0, 0, 0)
        footer_status.setSpacing(4)
        self.lbl_footer = QLabel("")
        self.lbl_footer.setObjectName("lbl_footer")
        self.lbl_footer.setStyleSheet("color: #334155; font-size: 11px;")
        footer_status.addWidget(self.lbl_footer)

        self.footer_progress = FooterProgressBar(self)
        self.footer_progress.setObjectName("footer_progress")
        self.footer_progress.hide()
        footer_status.addWidget(self.footer_progress)

        ftr.addLayout(footer_status)
        ftr.setAlignment(footer_status, Qt.AlignmentFlag.AlignVCenter)
        ftr.addStretch()

        self.btn_reset = SmoothButton("Reset Device", icon_kind="reset")
        self.btn_reset.setObjectName("btn_reset")
        self.btn_reset.setFixedHeight(28)
        self.btn_reset.setToolTip("Pulse DTR/RTS lines to trigger hardware reset on target MCU (Ctrl+T)")
        self.btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset.clicked.connect(self.trigger_reset)
        ftr.addWidget(self.btn_reset)

        self.btn_settings = SmoothButton("Settings", icon_kind="settings")
        self.btn_settings.setObjectName("btn_settings")
        self.btn_settings.setFixedHeight(28)
        self.btn_settings.setToolTip("Hardware Pin Mapping (DTR/RTS) and Preferences (Ctrl+,)")
        self.btn_settings.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_settings.clicked.connect(self.open_preferences)
        ftr.addWidget(self.btn_settings)

        root_layout.addLayout(ftr)

    def _set_warning_visible(self, visible: bool):
        """
        @brief Smoothly show or hide the port-in-use warning banner.
        @param visible Desired visibility.
        """
        if visible:
            if not self.port_warning.isVisible():
                self._warning_opacity.setOpacity(0.0)
                self.port_warning.show()
                self._warning_anim.stop()
                self._warning_anim.setStartValue(0.0)
                self._warning_anim.setEndValue(1.0)
                self._warning_anim.start()
        else:
            self.port_warning.hide()

    def _copy_port_to_clipboard(self):
        """
        @brief Copy currently selected port name to system clipboard.
        """
        port = self._get_current_port()
        if port:
            clipboard = QApplication.clipboard()
            if clipboard:
                clipboard.setText(port)
            self._flash_footer(f"Copied {port} to clipboard")

    def _update_log_actions(self):
        """
        @brief Enable Copy and Clear buttons only when the activity log has content.
        """
        has_content = bool(self.txt_log.toPlainText().strip())
        self.btn_copy_log.setEnabled(has_content)
        self.btn_clear.setEnabled(has_content)

    def _clear_log(self):
        """
        @brief Clear the activity log and reset any transient Copy button feedback.
        """
        self._copy_feedback_timer.stop()
        self._reset_copy_button()
        self.txt_log.clear()

    def _reset_copy_button(self):
        """
        @brief Restore the Copy button label and default styling after feedback timeout.
        """
        self.btn_copy_log.setText("Copy")
        self.btn_copy_log.setProperty("copied", "false")
        style = self.btn_copy_log.style()
        if style is not None:
            style.unpolish(self.btn_copy_log)
            style.polish(self.btn_copy_log)

    def _copy_log_to_clipboard(self):
        """
        @brief Copy entire activity log text to system clipboard.
        """
        text = self.txt_log.toPlainText().strip()
        if not text:
            self._flash_footer("Activity log is empty")
            return
        clipboard = QApplication.clipboard()
        if clipboard:
            clipboard.setText(text)
        self.btn_copy_log.setText("Copied")
        self.btn_copy_log.setProperty("copied", "true")
        style = self.btn_copy_log.style()
        if style is not None:
            style.unpolish(self.btn_copy_log)
            style.polish(self.btn_copy_log)
        self._copy_feedback_timer.start(1500)
        self._flash_footer("Log copied to clipboard")

    def _clear_footer(self):
        """
        @brief Clear transient footer message when idle.
        """
        if not self.is_operating:
            self.lbl_footer.setText("")

    def _flash_footer(self, message: str, delay_ms: int = 2500):
        """
        @brief Temporarily display toast message in the footer bar.
        @param message Text to display.
        @param delay_ms Duration in milliseconds.
        """
        self.lbl_footer.setText(message)
        self.lbl_footer.setStyleSheet("color: #059669; font-size: 11px; font-weight: 600;")
        self._footer_clear_timer.start(delay_ms)

    def _on_space_pressed(self):
        """
        @brief Handle Space key press to toggle switch.
        """
        if not self.is_operating and self.switch._enabled:
            new_state = not self.switch.isChecked()
            self.switch.setChecked(new_state, animated=True)
            self._on_switch_toggled(new_state)

    def log(self, message: str):
        """
        @brief Append message to activity log with semantic color coding.
        @param message Raw text string.
        """
        lines = message.splitlines()
        if not lines:
            self.txt_log.append('<div style="height: 4px;"></div>')
            return

        doc = self.txt_log.document()
        sb = self.txt_log.verticalScrollBar()
        vp_w = self.txt_log.viewport().width()
        if vp_w >= 200:
            sb_reserve = 0 if sb.isVisible() else sb.sizeHint().width()
            stable_vp_w = vp_w - sb_reserve
        else:
            stable_vp_w = self.WINDOW_WIDTH - 64
        tab_x = max(200, stable_vp_w - int(doc.documentMargin() * 2) - 8)
        cursor = self.txt_log.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        for line in lines:
            bf_base = QTextBlockFormat()
            bf_base.setLineHeight(135, QTextBlockFormat.LineHeightTypes.ProportionalHeight.value)
            if not doc.isEmpty():
                cursor.insertBlock(bf_base)
            step = split_step_status(line)
            if step is not None:
                left_html, badge, badge_color = step
                bf = QTextBlockFormat(bf_base)
                bf.setTabPositions([QTextOption.Tab(tab_x, QTextOption.TabType.RightTab)])
                cursor.insertHtml(left_html)
                cursor.insertText("\t")
                cursor.insertHtml(
                    f'<span style="color: {badge_color}; font-weight: bold;">{badge}</span>'
                )
                cursor.setBlockFormat(bf)
            else:
                cursor.insertHtml(format_log_line(line))
                cursor.setBlockFormat(bf_base)

        scrollbar = self.txt_log.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def set_operating(self, operating: bool, task_name: str = ""):
        """
        @brief Set UI controls busy/interactive state.
        @param operating True if busy running a background command.
        @param task_name Label for spinner.
        """
        self.is_operating = operating
        self.active_task_label = task_name

        self.btn_scan.setEnabled(not operating)
        self.btn_reset.setEnabled(not operating and bool(self.devices))
        self.btn_settings.setEnabled(not operating)
        self.btn_patch.setEnabled(
            not operating and not self.is_port_locked and not self.current_param_exists
        )
        self.btn_restore.setEnabled(
            not operating and not self.is_port_locked and self.current_param_exists
        )
        self.combo_ports.setEnabled(not operating)
        self._set_switch_enabled(not operating and self.current_param_exists)

        if operating:
            self._footer_clear_timer.stop()
            self.lbl_footer.setStyleSheet("color: #1e293b; font-size: 11px; font-weight: 600;")
            self.spinner_idx = 0
            self._step_spinner()
            self.spinner_timer.start(100)
            self.footer_progress.show()
            self.footer_progress.start()
        else:
            self.spinner_timer.stop()
            self.footer_progress.stop()
            self.footer_progress.hide()
            self._batch_total = 1
            self._batch_index = 0
            if task_name:
                self._flash_footer(task_name)
            else:
                self.lbl_footer.setText("")

        self._update_tray()

    def _step_spinner(self):
        """
        @brief Cycle ASCII spinner frame in footer.
        """
        if self.is_operating:
            frame = self.SPINNER_FRAMES[self.spinner_idx % len(self.SPINNER_FRAMES)]
            self.spinner_idx += 1
            label = self.active_task_label or "Working"
            self.lbl_footer.setText(f"{frame}  {label}...")

    def _on_worker_log(self, message: str):
        """
        @brief Forward worker log output and update footer progress bar from step markers.
        @param message Raw text emitted by active worker.
        """
        self.log(message)
        if not self.is_operating:
            return

        for raw_line in message.splitlines():
            clean = raw_line.strip()
            if clean.startswith("[RUN]") and self._batch_total > 1:
                self._batch_index = min(self._batch_total - 1, self._batch_index + 1)
                continue
            step = parse_step_progress(clean)
            if step is not None:
                cur, total = step
                if self._batch_total > 1:
                    idx = max(0, self._batch_index)
                    fraction = (idx + (cur / total)) / self._batch_total
                else:
                    fraction = cur / total
                self.footer_progress.set_progress(fraction)

    # --------------------------------------------------------------------------
    # Device Scanning & State Resolution
    # --------------------------------------------------------------------------

    @staticmethod
    def _get_port_metadata(port_name: str) -> tuple[str, str]:
        return get_port_metadata(port_name)

    def _on_hotplug_event(self, action: str, dev_name: str):
        self.hotplug_debounce_timer.start(150)

    def _on_hotplug_debounced(self):
        self.refresh_devices()

    def refresh_devices(self):
        """
        @brief Scan available serial ports and query driver parameters with change detection.
        """
        if self.is_operating:
            return

        try:
            raw_ports = list_serial_ports("/dev", self.config.get("port_filters"))
        except Exception as exc:
            self.log(f"[ERR] Scan /dev failed: {exc}")
            raw_ports = []

        ports_changed = raw_ports != self._last_raw_ports

        if ports_changed:
            self._last_raw_ports = raw_ports
            scanned = []
            for port_name in raw_ports:
                driver, desc = self._get_port_metadata(port_name)
                scanned.append({
                    "port": f"/dev/{port_name}",
                    "driver": driver,
                    "desc": desc,
                })

            self.devices = scanned
            current_selection = self.combo_ports.currentText()
            self.combo_ports.blockSignals(True)
            self.combo_ports.clear()

            values = [
                f"{d['port']} ({d['driver']}) — {d['desc']}" if d.get("desc") else f"{d['port']} ({d['driver']})"
                for d in self.devices
            ]
            self.combo_ports.addItems(values)

            if values:
                if current_selection in values:
                    self.combo_ports.setCurrentText(current_selection)
                else:
                    self.combo_ports.setCurrentIndex(0)
            else:
                self.combo_ports.addItem("No serial ports detected")
            self.combo_ports.blockSignals(False)

        if self.devices:
            self._update_selected_info()
        else:
            self._set_no_device_state()

    def _check_port_lock(self, port_path: str):
        if not self.isVisible():
            return None, None
        return check_port_lock(port_path)

    def _apply_port_lock_state(self, lock_pid, lock_name):
        """
        @brief Apply port-in-use banner and Patch/Restore gating from lock check result.
        @param lock_pid Holding process PID string or None.
        @param lock_name Holding process name or None.
        """
        if lock_pid:
            self.is_port_locked = True
            lock_msg = f"Port is in use by {lock_name} (PID {lock_pid}). Close the application first."
            self.lbl_port_warning.setText(f"Port in use: {lock_name} (PID {lock_pid})")
            self._set_warning_visible(True)
            self.btn_patch.setEnabled(False)
            self.btn_patch.setToolTip(lock_msg)
            self.btn_restore.setEnabled(False)
            self.btn_restore.setToolTip(lock_msg)
        else:
            self.is_port_locked = False
            self._set_warning_visible(False)
            self.btn_patch.setToolTip("")
            driver = self._get_current_driver() if self.devices else ""
            if self.current_param_exists and driver:
                self.btn_restore.setToolTip(f"Restore stock kernel driver for '{driver}'")
            else:
                self.btn_restore.setToolTip("")

            if self.devices and not self.is_operating:
                self.btn_patch.setEnabled(not self.current_param_exists)
                self.btn_restore.setEnabled(self.current_param_exists)
            else:
                self.btn_patch.setEnabled(False)
                self.btn_restore.setEnabled(False)

    def _start_port_lock_check(self, port_path: str):
        """
        @brief Run check_port_lock asynchronously without blocking the Qt UI event loop.
        @param port_path Serial device path to probe.
        """
        self._port_lock_req_id += 1
        req_id = self._port_lock_req_id
        if not self.isVisible() or not port_path:
            self._apply_port_lock_state(None, None)
            return

        worker = PortLockWorker(req_id, port_path, checker=check_port_lock, parent=self)
        self._port_lock_workers.append(worker)
        worker.result_ready.connect(self._on_port_lock_result)
        worker.finished.connect(lambda w=worker: self._cleanup_port_lock_worker(w))
        worker.start()

    def _on_port_lock_result(self, req_id: int, port_path: str, lock_pid, lock_name):
        """
        @brief Handle async port lock check completion while dropping stale responses.
        @param req_id Request ID of the finished check.
        @param port_path Device path that was checked.
        @param lock_pid Process ID holding the port or None.
        @param lock_name Process command name holding the port or None.
        """
        if req_id != self._port_lock_req_id or not self.isVisible():
            return
        if self._get_current_port() != port_path:
            return
        self._apply_port_lock_state(lock_pid, lock_name)

    def _cleanup_port_lock_worker(self, worker: PortLockWorker):
        """
        @brief Release completed PortLockWorker reference.
        @param worker Finished PortLockWorker instance.
        """
        if worker in self._port_lock_workers:
            self._port_lock_workers.remove(worker)
        worker.deleteLater()

    def _on_device_selected(self):
        self._update_selected_info()

    def _update_selected_info(self):
        """
        @brief Refresh status badge, driver pill, toggle switch, and port lock warning.
        """
        idx = self.combo_ports.currentIndex()
        if idx < 0 or idx >= len(self.devices):
            return

        self.btn_reset.setEnabled(not self.is_operating)

        dev = self.devices[idx]
        driver = dev["driver"]
        port = dev["port"]

        self.lbl_driver_pill.setText(self._format_driver_name(driver))
        self.lbl_driver_pill.show()

        if port != self._last_checked_lock_port:
            self._last_checked_lock_port = port
            self.is_port_locked = False
            self._set_warning_visible(False)
            self.btn_patch.setToolTip("")
            self.btn_restore.setToolTip("")

        param_exists, is_protected = read_driver_shield_state(driver)

        if param_exists:
            self.current_param_exists = True
            if is_protected:
                self.current_protected = True
                self.lbl_pill.setText("PATCH ACTIVE")
                self.lbl_pill.set_state("active")
                self.switch.setChecked(True)
                self._set_switch_enabled(not self.is_operating)
            else:
                self.current_protected = False
                self.lbl_pill.setText("PATCH INACTIVE")
                self.lbl_pill.set_state("inactive")
                self.switch.setChecked(False)
                self._set_switch_enabled(not self.is_operating)

            self._set_patch_btn_mode(True)
            self.btn_patch.setText("Patch Driver")
            self.btn_patch.setEnabled(False)
            self.btn_restore.setText("Restore")
            if not self.is_port_locked:
                self.btn_restore.setToolTip(f"Restore stock kernel driver for '{driver}'")
        else:
            self._set_stock_state(driver)

        if self.is_port_locked or self.is_operating:
            self.btn_patch.setEnabled(False)
            self.btn_restore.setEnabled(False)
        else:
            if self.current_param_exists:
                self.btn_restore.setEnabled(True)
            else:
                self.btn_patch.setEnabled(True)

        self._update_tray()
        self._start_port_lock_check(port)

    def _set_switch_enabled(self, enabled: bool):
        """
        @brief Keep toggle switch and its companion label enabled state synchronized.
        @param enabled Whether the protection switch can be toggled.
        """
        self.switch.setEnabled(enabled)
        self.lbl_switch.setEnabled(enabled)

    def _set_patch_btn_mode(self, is_secondary: bool):
        self.btn_patch.setProperty("secondary", is_secondary)
        self.btn_patch.style().unpolish(self.btn_patch)
        self.btn_patch.style().polish(self.btn_patch)

    def _set_stock_state(self, driver: str):
        """
        @brief Update UI when stock (unpatched) driver is in use.
        @param driver Driver module name.
        """
        self.current_param_exists = False
        self.current_protected = False
        self.lbl_pill.setText("SYSTEM DEFAULT")
        self.lbl_pill.set_state("stock")
        self.lbl_driver_pill.setText(self._format_driver_name(driver))
        self.lbl_driver_pill.show()
        self.switch.setChecked(False, animated=False)
        self._set_switch_enabled(False)

        self._set_patch_btn_mode(False)
        self.btn_patch.setText("Patch Driver")
        self.btn_patch.setEnabled(not self.is_port_locked and not self.is_operating)

        self.btn_restore.setText("Restore")
        self.btn_restore.setEnabled(False)
        self.btn_restore.setToolTip("Cannot restore: driver is already the original factory driver.")

        self._update_tray()

    def _set_no_device_state(self):
        """
        @brief Update UI when no serial hardware is connected.
        """
        self._port_lock_req_id += 1
        self._last_checked_lock_port = ""
        self.current_param_exists = False
        self.current_protected = False
        self.is_port_locked = False
        self._set_warning_visible(False)
        self.btn_reset.setEnabled(False)
        self.lbl_pill.setText("NO DEVICE")
        self.lbl_pill.set_state("none")
        self.lbl_driver_pill.hide()
        self.switch.setChecked(False, animated=False)
        self._set_switch_enabled(False)

        self._set_patch_btn_mode(True)
        self.btn_patch.setText("Patch Driver")
        self.btn_patch.setEnabled(False)

        self.btn_restore.setText("Restore")
        self.btn_restore.setEnabled(False)
        self.btn_restore.setToolTip("")

        self._update_tray()

    def _get_current_driver(self) -> str:
        idx = self.combo_ports.currentIndex()
        if 0 <= idx < len(self.devices):
            return self.devices[idx]["driver"]
        return "cp210x"

    def _get_current_port(self) -> str:
        idx = self.combo_ports.currentIndex()
        if 0 <= idx < len(self.devices):
            return self.devices[idx]["port"]
        return ""

    # --------------------------------------------------------------------------
    # Asynchronous Execution via Core Script
    # --------------------------------------------------------------------------

    def _run_core_command(self, args: list[str], task_name: str):
        if self.is_operating:
            return

        self._batch_total = 1
        self._batch_index = 0
        self.set_operating(True, task_name)
        self.log(f"\n[RUN] {task_name}")

        self.worker = CommandWorker(args, task_name)
        self.worker.log_signal.connect(self._on_worker_log)
        self.worker.finished_signal.connect(self._on_command_finished)
        self.worker.start()

    def _run_batch_commands(self, commands: list[tuple[list[str], str]], task_name: str):
        if self.is_operating or not commands:
            return

        self._batch_total = len(commands)
        self._batch_index = -1
        self.set_operating(True, task_name)
        self.worker = BatchCommandWorker(commands, task_name)
        self.worker.log_signal.connect(self._on_worker_log)
        self.worker.finished_signal.connect(self._on_command_finished)
        self.worker.start()

    def _on_command_finished(self, success: bool, msg: str):
        self.set_operating(False, msg)
        self.refresh_devices()

    # --------------------------------------------------------------------------
    # System Tray & Autostart Companion
    # --------------------------------------------------------------------------

    def _setup_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = None
            return

        self._tray_icons = {
            "active": make_tray_icon("active"),
            "inactive": make_tray_icon("inactive"),
            "default": make_tray_icon("default"),
            "none": make_tray_icon("none"),
        }
        self._tray_status_icons = {
            "active": make_status_dot_icon("active"),
            "inactive": make_status_dot_icon("inactive"),
            "default": make_status_dot_icon("default"),
        }

        self.tray = QSystemTrayIcon(self)
        self.tray_menu = QMenu()

        act_open = self.tray_menu.addAction("Open Control Panel")
        font_bold = act_open.font()
        font_bold.setBold(True)
        act_open.setFont(font_bold)
        act_open.triggered.connect(self._show_window)

        self.tray_menu.addSeparator()

        self.tray_switch_menu = self.tray_menu.addMenu("Switch Port")
        self.tray_switch_action = self.tray_switch_menu.menuAction()
        self.tray_switch_action.setVisible(False)

        self.tray_switch_separator = self.tray_menu.addSeparator()
        self.tray_switch_separator.setVisible(False)

        self.tray_act_device = self.tray_menu.addAction("No Device Connected")
        self.tray_act_device.setEnabled(False)

        self.tray_act_status = self.tray_menu.addAction("")
        self.tray_act_status.setEnabled(False)
        self.tray_act_status.setVisible(False)

        self.tray_act_toggle = self.tray_menu.addAction("Block Reset Pin")
        self.tray_act_toggle.setCheckable(True)
        self.tray_act_toggle.setEnabled(False)
        self.tray_act_toggle.triggered.connect(self._on_tray_toggle)

        self.tray_menu.addSeparator()

        self.tray_act_reset = self.tray_menu.addAction("Trigger Reset")
        self.tray_act_reset.setEnabled(False)
        self.tray_act_reset.triggered.connect(self.trigger_reset)

        self.tray_menu.addSeparator()

        act_quit = self.tray_menu.addAction("Quit")
        act_quit.triggered.connect(self._quit_app)

        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(self._on_tray_activated)

        self._tray_last_state = ""
        self._tray_last_snapshot = None
        self._tray_switch_last_snapshot = None
        self._update_tray()
        self.tray.show()

    def _update_tray_switch_menu(self):
        """
        @brief Populate the Switch Port tray submenu only when entries or state changed.
        """
        if not hasattr(self, "tray_switch_menu"):
            return

        if len(self.devices) <= 1:
            switch_snapshot = ("hidden",)
            if switch_snapshot == self._tray_switch_last_snapshot:
                return
            self._tray_switch_last_snapshot = switch_snapshot
            self.tray_switch_menu.clear()
            self.tray_switch_action.setVisible(False)
            if hasattr(self, "tray_switch_separator"):
                self.tray_switch_separator.setVisible(False)
            return

        current_idx = self.combo_ports.currentIndex()
        state_cache: dict[str, str] = {}
        entries: list[tuple[int, str, str, str, bool]] = []

        for idx, dev in enumerate(self.devices):
            driver = dev["driver"]
            status_text = state_cache.get(driver)
            if status_text is None:
                param_exists, is_protected = read_driver_shield_state(driver)
                if not param_exists:
                    status_text = "SYSTEM DEFAULT"
                elif is_protected:
                    status_text = "PATCH ACTIVE"
                else:
                    status_text = "PATCH INACTIVE"
                state_cache[driver] = status_text

            driver_label = self._format_driver_name(driver)
            entries.append((idx, dev["port"], driver_label, status_text, idx == current_idx))

        switch_snapshot = ("visible", not self.is_operating, tuple(entries))
        if switch_snapshot == self._tray_switch_last_snapshot:
            return
        self._tray_switch_last_snapshot = switch_snapshot

        self.tray_switch_menu.clear()
        self.tray_switch_action.setVisible(True)
        if hasattr(self, "tray_switch_separator"):
            self.tray_switch_separator.setVisible(True)
        self.tray_switch_menu.setEnabled(not self.is_operating)
        group = QActionGroup(self.tray_switch_menu)
        group.setExclusive(True)

        for idx, dev_port, driver_label, status_text, checked in entries:
            act = self.tray_switch_menu.addAction(f"{dev_port} ({driver_label}) · {status_text}")
            act.setCheckable(True)
            act.setChecked(checked)
            act.triggered.connect(lambda _checked=False, target_idx=idx: self.combo_ports.setCurrentIndex(target_idx))
            group.addAction(act)

    @staticmethod
    def _format_driver_name(driver: str) -> str:
        """
        @brief Format kernel module driver name for UI display (e.g. cp210x -> CP210x).
        @param driver Raw driver module name.
        @return Formatted driver label.
        """
        return driver.upper().replace("X", "x")

    def _update_tray(self):
        if not hasattr(self, "tray") or self.tray is None:
            return

        driver = self._get_current_driver()
        driver_label = self._format_driver_name(driver) if driver else ""
        port = self._get_current_port()

        if not self.devices:
            state = "none"
            port_label = "No Device Connected"
            status_label = ""
            tooltip = f"{APP_NAME} - No device"
            toggle_checked = False
            toggle_enabled = False
        elif not self.current_param_exists:
            state = "default"
            port_label = port
            status_label = f"{driver_label} · SYSTEM DEFAULT"
            tooltip = f"{APP_NAME}\n{port} ({driver_label}) · SYSTEM DEFAULT (unpatched)"
            toggle_checked = False
            toggle_enabled = False
        elif self.current_protected:
            state = "active"
            port_label = port
            status_label = f"{driver_label} · PATCH ACTIVE"
            tooltip = f"{APP_NAME}\n{port} ({driver_label}) · PATCH ACTIVE (Resets blocked)"
            toggle_checked = True
            toggle_enabled = True
        else:
            state = "inactive"
            port_label = port
            status_label = f"{driver_label} · PATCH INACTIVE"
            tooltip = f"{APP_NAME}\n{port} ({driver_label}) · PATCH INACTIVE (DTR asserts on connect)"
            toggle_checked = False
            toggle_enabled = True

        toggle_final_enabled = toggle_enabled and not self.is_operating
        reset_final_enabled = bool(port and self.devices and not self.is_operating)
        tray_snapshot = (
            state,
            port_label,
            status_label,
            tooltip,
            toggle_checked,
            toggle_final_enabled,
            reset_final_enabled,
        )

        if tray_snapshot != self._tray_last_snapshot:
            self._tray_last_snapshot = tray_snapshot

            if state != self._tray_last_state:
                cached_icon = self._tray_icons.get(state)
                if cached_icon is None:
                    cached_icon = make_tray_icon(state)
                    self._tray_icons[state] = cached_icon
                self.tray.setIcon(cached_icon)
                self._tray_last_state = state

            self.tray.setToolTip(tooltip)
            self.tray_act_device.setText(port_label)
            self.tray_act_device.setIcon(QIcon())
            if status_label:
                status_icon = self._tray_status_icons.get(state)
                if status_icon is None:
                    status_icon = make_status_dot_icon(state)
                    self._tray_status_icons[state] = status_icon
                self.tray_act_status.setText(status_label)
                self.tray_act_status.setIcon(status_icon)
                self.tray_act_status.setVisible(True)
            else:
                self.tray_act_status.setIcon(QIcon())
                self.tray_act_status.setVisible(False)
            self.tray_act_toggle.setChecked(toggle_checked)
            self.tray_act_toggle.setEnabled(toggle_final_enabled)
            self.tray_act_reset.setEnabled(reset_final_enabled)

        self._update_tray_switch_menu()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason):
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._show_window()

    def _on_tray_toggle(self, checked: bool):
        if not self.current_param_exists or self.is_operating:
            self.tray_act_toggle.setChecked(self.current_protected)
            return

        self.switch.setChecked(checked, animated=False)
        self._on_switch_toggled(checked)

    def _is_autostart_enabled(self) -> bool:
        return os.path.isfile(AUTOSTART_FILE)

    def _on_autostart_toggled(self, enabled: bool):
        try:
            entry_script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
            write_autostart_entry(enabled, entry_script=entry_script)
            if enabled:
                self.log("[OK] Autostart enabled")
                self._flash_footer("Autostart on boot enabled")
            else:
                self.log("[INFO] Autostart disabled")
                self._flash_footer("Autostart disabled")
        except Exception as exc:
            self.log(f"[ERR] Autostart failed: {exc}")

    def _show_window(self):
        self.refresh_timer.setInterval(8000)
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized | Qt.WindowState.WindowActive)
        self.show()
        self.raise_()
        self.activateWindow()
        self.refresh_devices()

    def _quit_app(self):
        self._force_quit = True
        if self.tray:
            self.tray.hide()
        QApplication.quit()

    def closeEvent(self, event):
        if not self._force_quit and self.tray is not None and self.tray.isVisible():
            event.ignore()
            self.hide()
            self.refresh_timer.setInterval(12000)
            trim_memory()
        else:
            self._port_lock_req_id += 1
            for w in list(getattr(self, "_port_lock_workers", [])):
                if w.isRunning():
                    w.wait(1500)
            if hasattr(self, "spinner_timer"):
                self.spinner_timer.stop()
            if hasattr(self, "footer_progress"):
                self.footer_progress.stop()
            if hasattr(self, "hotplug_monitor"):
                self.hotplug_monitor.stop()
            event.accept()

    # --------------------------------------------------------------------------
    # Driver & Hardware Operations
    # --------------------------------------------------------------------------

    def _on_switch_toggled(self, new_state: bool):
        """
        @brief Handle switch toggle event: try direct sysfs write first, fallback to pkexec.
        @param new_state True for ON, False for OFF.
        """
        driver = self._get_current_driver()
        param_file = f"/sys/module/{driver}/parameters/disable_dtr_rts"

        if not os.path.isfile(param_file):
            self.patch_driver()
            return

        label = "PATCH ACTIVE" if new_state else "PATCH INACTIVE"
        val_str = "Y" if new_state else "N"

        try:
            with open(param_file, "w", encoding="utf-8") as f:
                f.write(val_str)
            self.log(f"[OK] {driver}: {label}")
            self._update_selected_info()
            self._flash_footer(label)
            return
        except PermissionError:
            pass
        except Exception as e:
            self.log(f"[WARN] Sysfs write failed: {e}")

        val_arg = "1" if new_state else "0"
        self._run_core_command(["toggle", driver, val_arg], f"{driver}: {label}")

    def patch_driver(self, force: bool = False):
        driver = self._get_current_driver()
        port = self._get_current_port()
        safe_drv = html.escape(driver)
        safe_port = html.escape(port)
        title = "Rebuild Patch" if force else "Install Patch"
        confirm_text = "Rebuild" if force else "Patch"
        msg = (
            f"Rebuild DTR/RTS shield for <b>{safe_drv}</b> "
            f"<span style='white-space: nowrap;'>({safe_port})</span>?"
            if force
            else f"Install DTR/RTS shield for <b>{safe_drv}</b> "
            f"<span style='white-space: nowrap;'>({safe_port})</span>?"
        )
        if not ConfirmDialog.ask(
            self,
            title=title,
            message=msg,
            confirm_text=confirm_text,
            default_confirm=True,
        ):
            return

        task_label = f"Rebuild {driver}" if force else f"Patch {driver}"
        self._run_core_command(["patch", driver, "-y"], task_label)

    def patch_all_connected(self):
        """
        @brief Batch-patch all distinct connected unpatched drivers.
        """
        drivers = []
        for dev in self.devices:
            drv = dev.get("driver", "")
            if drv and drv != "unknown" and drv not in drivers:
                param_exists, _ = read_driver_shield_state(drv)
                if not param_exists:
                    drivers.append(drv)
        if not drivers:
            self._flash_footer("All connected drivers are already patched")
            return
        commands = [(["patch", drv, "-y"], f"Patch {drv}") for drv in drivers]
        self._run_batch_commands(commands, f"Patch {len(drivers)} driver(s)")

    def _show_card_context_menu(self, pos):
        driver = self._get_current_driver()
        if not self.devices or self.is_operating:
            return

        menu = QMenu(self)
        action_rebuild = None
        if driver and self.current_param_exists:
            action_rebuild = menu.addAction(f"Force Rebuild Driver ({driver})")
            action_rebuild.setEnabled(not self.is_port_locked and not self.is_operating)

        distinct_unpatched = {
            d["driver"]
            for d in self.devices
            if d.get("driver") and d["driver"] != "unknown" and not read_driver_shield_state(d["driver"])[0]
        }
        action_patch_all = None
        if len(distinct_unpatched) > 1:
            action_patch_all = menu.addAction(f"Patch All Connected ({len(distinct_unpatched)} drivers)")

        if not menu.actions():
            return

        chosen = menu.exec(self.card.mapToGlobal(pos))
        if chosen is not None:
            if chosen == action_rebuild:
                self.patch_driver(force=True)
            elif chosen == action_patch_all:
                self.patch_all_connected()

    def _has_driver_backup(self, driver: str) -> bool:
        return has_patched_module(driver)

    def restore_driver(self):
        driver = self._get_current_driver()
        port = self._get_current_port()
        safe_drv = html.escape(driver)
        safe_port = html.escape(port)

        if not ConfirmDialog.ask(
            self,
            title="Restore Original Driver",
            message=(
                f"Restore original driver for <b>{safe_drv}</b> "
                f"<span style='white-space: nowrap;'>({safe_port})</span>?"
            ),
            confirm_text="Restore",
            default_confirm=False,
        ):
            return

        self._run_core_command(["restore", driver, "-y"], f"Restore {driver}")

    def trigger_reset(self):
        if self.is_operating:
            return

        port = self._get_current_port()
        driver = self._get_current_driver()
        if not port or not os.path.exists(port):
            self.log("[WARN] No valid serial port")
            return

        _, was_patch_active = read_driver_shield_state(driver) if driver else (False, False)

        dtr_role = self.config.get("dtr_role", "Reset")
        rts_role = self.config.get("rts_role", "Boot")

        self._batch_total = 1
        self._batch_index = 0
        self.set_operating(True, f"Resetting {port}")
        self.worker = ResetWorker(
            port,
            driver,
            was_patch_active,
            dtr_role=dtr_role,
            rts_role=rts_role,
        )
        self.worker.log_signal.connect(self._on_worker_log)
        self.worker.finished_signal.connect(self._on_reset_finished)
        self.worker.start()

    def open_preferences(self):
        dialog = PreferencesDialog(
            parent=self,
            config=self.config,
            current_driver=self._get_current_driver(),
            current_port=self._get_current_port(),
        )
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.saved:
            self.config = dialog.config
            filters = self.config.get("port_filters", {})
            active_filters = [
                label
                for key, label in (("usb", "USB"), ("acm", "ACM"), ("serial", "Serial"))
                if filters.get(key)
            ]
            filter_str = ",".join(active_filters) if active_filters else "None"
            self.log(
                f"[INFO] Settings: DTR={self.config.get('dtr_role')}, "
                f"RTS={self.config.get('rts_role')}, "
                f"Filter={filter_str}"
            )
            self._last_raw_ports = None
            self.refresh_devices()
            self._flash_footer("Settings saved")

    def _on_reset_finished(self, success: bool, msg: str):
        self.set_operating(False, msg)
        self._update_selected_info()
