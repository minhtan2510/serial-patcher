"""
Reusable custom PyQt6 widgets, preferences dialog, and log HTML formatter.
"""

import html
import re

from PyQt6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QVBoxLayout,
    QWidget,
)

from constants import DEFAULT_CONFIG, save_user_config
from styles import CONFIRM_DIALOG_STYLESHEET, PREFERENCES_DIALOG_STYLESHEET


def split_step_status(line: str) -> tuple[str, str, str] | None:
    """
    @brief Split a numbered step log line into left HTML, badge text, and badge color.
    @param line Raw text string.
    @return Tuple of (left_html, badge, badge_color) or None if not a step status line.
    """
    line_clean = line.strip("\r\n")
    indent_match = re.match(r"^(\s+)", line_clean)
    indent_spaces = len(indent_match.group(1)) if indent_match else 0
    indent_prefix = "&nbsp;" * indent_spaces
    body = line_clean.lstrip()

    for pattern, badge, color in (
        (r"^(\[\d+/\d+\].*?)(?:✓\s*)?\[(?:OK|DONE)\]$", "[OK]", "#15803d"),
        (r"^(\[\d+/\d+\].*?)(?:✗\s*)?\[(?:ERR|FAIL)\]$", "[ERR]", "#dc2626"),
    ):
        match = re.match(pattern, body)
        if match:
            step_desc = html.escape(match.group(1).rstrip())
            left_html = f'{indent_prefix}<span style="color: #334155;">{step_desc}</span>'
            return left_html, badge, color
    return None


def _format_step_status(
    indent_prefix: str,
    indent_spaces: int,
    raw_desc: str,
    badge: str,
    badge_color: str,
    width_cols: int,
) -> str:
    """
    @brief Format a numbered step line with right-aligned status badge.
    @param indent_prefix HTML non-breaking spaces for leading indentation.
    @param indent_spaces Number of leading space characters.
    @param raw_desc Step description text before the status tag.
    @param badge Status label such as '[OK]' or '[ERR]'.
    @param badge_color Hex color string for the status label.
    @param width_cols Target monospace column width for right alignment.
    @return Styled HTML snippet.
    """
    step_raw = raw_desc.rstrip()
    step_desc = html.escape(step_raw)
    pad_len = max(1, width_cols - indent_spaces - len(step_raw) - len(badge))
    padding = "&nbsp;" * pad_len
    return (
        f'{indent_prefix}<span style="color: #334155;">{step_desc}</span>'
        f'{padding}<span style="color: {badge_color}; font-weight: bold;">{badge}</span>'
    )


def format_log_line(line: str, width_cols: int = 64) -> str:
    """
    @brief Convert a plain text log line into styled HTML with semantic colors.
    @param line Raw text string.
    @param width_cols Target monospace column width for right-aligned badges.
    @return Styled HTML snippet.
    """
    line_clean = line.strip("\r\n")
    if not line_clean.strip():
        return '<div style="height: 4px;"></div>'

    indent_match = re.match(r"^(\s+)", line_clean)
    indent_spaces = len(indent_match.group(1)) if indent_match else 0
    indent_prefix = "&nbsp;" * indent_spaces
    body = line_clean.lstrip()
    escaped_body = html.escape(body)

    if re.match(r"^\[ACTION\]", body):
        return (
            '<div style="margin-top: 4px; margin-bottom: 2px; '
            f'color: #1d4ed8; font-weight: bold;">▶ {escaped_body}</div>'
        )

    if re.match(r"^\[(DONE|SUCCESS)\]", body):
        return (
            f'{indent_prefix}<span style="color: #15803d; font-weight: bold;">'
            f"{escaped_body}</span>"
        )

    if re.match(r"^(\[(FAIL|ERROR)\]|Error\b)", body):
        return (
            f'{indent_prefix}<span style="color: #dc2626; font-weight: bold;">'
            f"✗ {escaped_body}</span>"
        )

    if re.match(r"^\[CANCEL\]", body):
        return (
            f'{indent_prefix}<span style="color: #475569; font-weight: bold;">'
            f"⊘ {escaped_body}</span>"
        )

    m_step_ok = re.match(r"^(\[\d+/\d+\].*?)(?:✓\s*)?\[(?:OK|DONE)\]$", body)
    if m_step_ok:
        return _format_step_status(
            indent_prefix, indent_spaces, m_step_ok.group(1), "[OK]", "#15803d", width_cols
        )

    m_step_err = re.match(r"^(\[\d+/\d+\].*?)(?:✗\s*)?\[(?:ERR|FAIL)\]$", body)
    if m_step_err:
        return _format_step_status(
            indent_prefix, indent_spaces, m_step_err.group(1), "[ERR]", "#dc2626", width_cols
        )

    if re.match(r"^\[OK\]", body):
        return (
            f'{indent_prefix}<span style="color: #16a34a; font-weight: bold;">'
            f"{escaped_body}</span>"
        )

    if re.match(r"^\[ERR\]", body):
        return (
            f'{indent_prefix}<span style="color: #dc2626; font-weight: bold;">'
            f"✗ {escaped_body}</span>"
        )

    if re.match(r"^(\[WARN\]|\[\!\!\])", body):
        return (
            f'{indent_prefix}<span style="color: #b45309; font-weight: bold;">'
            f"⚠ {escaped_body}</span>"
        )

    if re.match(r"^\[INFO\]", body):
        return (
            f'{indent_prefix}<span style="color: #0369a1;">'
            f"{escaped_body}</span>"
        )

    if re.match(r"^\[RESET\]", body):
        return (
            f'{indent_prefix}<span style="color: #475569; font-weight: bold;">'
            f"↺ {escaped_body}</span>"
        )

    if re.match(r"^\[FLASH\]", body):
        return (
            f'{indent_prefix}<span style="color: #0d9488; font-weight: bold;">'
            f"⚡ {escaped_body}</span>"
        )

    if indent_spaces > 0:
        return f'{indent_prefix}<span style="color: #334155;">{escaped_body}</span>'
    return f'<span style="color: #0f172a;">{escaped_body}</span>'


class AnimatedToggle(QWidget):
    """
    @brief Hardware-accelerated modern pill toggle switch with 60fps sliding animation.
    """
    toggled = pyqtSignal(bool)

    def __init__(self, parent=None, checked: bool = False):
        super().__init__(parent)
        self.setFixedSize(48, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._checked = checked
        self._position = 1.0 if checked else 0.0
        self._enabled = True

        self.anim = QPropertyAnimation(self, b"thumbPosition", self)
        self.anim.setDuration(160)
        self.anim.setEasingCurve(QEasingCurve.Type.InOutCubic)

    @pyqtProperty(float)
    def thumbPosition(self) -> float:
        return self._position

    @thumbPosition.setter
    def thumbPosition(self, pos: float):
        self._position = pos
        self.update()

    def isChecked(self) -> bool:
        return self._checked

    def setChecked(self, checked: bool, animated: bool = True):
        """
        @brief Set the toggle state with optional smooth animation.
        @param checked Desired state.
        @param animated If True, animate transition.
        """
        if self._checked != checked:
            self._checked = checked
            if animated and self.isVisible():
                self.anim.stop()
                self.anim.setStartValue(self._position)
                self.anim.setEndValue(1.0 if checked else 0.0)
                self.anim.start()
            else:
                self._position = 1.0 if checked else 0.0
                self.update()

    def setEnabled(self, enabled: bool):
        """
        @brief Enable or lock the switch.
        @param enabled If False, gray out and ignore mouse clicks.
        """
        self._enabled = enabled
        self.setCursor(Qt.CursorShape.PointingHandCursor if enabled else Qt.CursorShape.ArrowCursor)
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self._enabled:
            new_state = not self._checked
            self.setChecked(new_state, animated=True)
            self.toggled.emit(new_state)

    def paintEvent(self, event):
        """
        @brief Paint anti-aliased pill body and thumb circle with subpixel precision.
        """
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        h = float(self.height())
        w = float(self.width())
        r = h / 2.0

        if not self._enabled:
            bg = QColor("#e2e8f0")
            border = QColor("#cbd5e1")
            thumb = QColor("#94a3b8")
        elif self._checked:
            bg = QColor("#10b981")
            border = QColor("#059669")
            thumb = QColor("#ffffff")
        else:
            bg = QColor("#e2e8f0")
            border = QColor("#cbd5e1")
            thumb = QColor("#ffffff")

        p.setPen(QPen(border, 1.2))
        p.setBrush(QBrush(bg))
        p.drawRoundedRect(1, 1, int(w - 2), int(h - 2), r, r)

        pad = 3.0
        tr = r - pad
        x_left = pad + tr
        x_right = w - pad - tr
        cx = x_left + (x_right - x_left) * self._position
        cy = r

        p.setPen(QPen(QColor(0, 0, 0, 35), 1.0))
        p.setBrush(QBrush(thumb))
        p.drawEllipse(int(cx - tr), int(cy - tr), int(tr * 2), int(tr * 2))


class PortItemDelegate(QStyledItemDelegate):
    """
    @brief Item delegate that renders smooth full-row background highlight.
    """
    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), max(size.height(), 32))

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)

        is_selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        is_hover = bool(opt.state & QStyle.StateFlag.State_MouseOver)

        rect = opt.rect
        row_rect = rect.adjusted(4, 2, -4, -2)

        if is_selected or is_hover:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#e2e8f0"))
            painter.drawRoundedRect(row_rect, 6.0, 6.0)

        painter.setFont(opt.font)
        painter.setPen(QColor("#0f172a"))
        text_rect = rect.adjusted(12, 0, -12, 0)
        painter.drawText(
            text_rect,
            int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft),
            str(index.data() or ""),
        )
        painter.restore()


class PortComboBox(QComboBox):
    """
    @brief Custom ComboBox that copies active port path on double-click and renders vector chevron.
    """
    doubleClicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setItemDelegate(PortItemDelegate(self))
        self.view().setMouseTracking(True)

        self.view().setStyleSheet("""
            QListView {
                background-color: #ffffff;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                padding: 4px;
                outline: 0px;
                selection-background-color: transparent;
            }
        """)

        container = self.view().parentWidget()
        if container:
            container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            container.setWindowFlags(Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint)
            container.setStyleSheet("background: transparent; border: none;")

    def showPopup(self):
        container = self.view().parentWidget()
        if container:
            container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            container.setStyleSheet("background: transparent; border: none;")
        super().showPopup()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(
            QPen(
                QColor("#64748b"),
                1.8,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )

        x = self.width() - 18
        y = self.height() / 2 - 2
        path = QPainterPath()
        path.moveTo(x - 4, y)
        path.lineTo(x, y + 4)
        path.lineTo(x + 4, y)
        p.drawPath(path)


class SettingCheckBox(QCheckBox):
    """
    @brief Clean custom checkbox with smooth rounded corners and crisp vector checkmark.
    """
    def sizeHint(self):
        base = super().sizeHint()
        fm = self.fontMetrics()
        text_width = fm.horizontalAdvance(self.text())
        # Add generous padding because QSS bold 12px font may be wider than unstyled metrics
        return QSize(max(base.width(), 20 + 10 + int(text_width * 1.12) + 12), max(base.height(), 24))

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        box_size = 16.0
        left = 1.5
        top = round((self.height() - box_size) / 2.0) + 0.5
        box_rect = QRectF(left, top, box_size, box_size)

        is_checked = self.isChecked()
        is_enabled = self.isEnabled()
        is_hover = is_enabled and self.underMouse()

        if is_checked:
            fill_rect = box_rect.adjusted(-0.5, -0.5, 0.5, 0.5)
            p.setPen(Qt.PenStyle.NoPen)
            if not is_enabled:
                fill_color = QColor("#93c5fd")
            elif is_hover:
                fill_color = QColor("#1d4ed8")
            else:
                fill_color = QColor("#2563eb")
            p.setBrush(fill_color)
            p.drawRoundedRect(fill_rect, 4.0, 4.0)

            pen = QPen(
                QColor("#ffffff"),
                2.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            p.setPen(pen)
            path = QPainterPath()
            path.moveTo(fill_rect.left() + 4.2, fill_rect.top() + 8.8)
            path.lineTo(fill_rect.left() + 7.2, fill_rect.top() + 12.0)
            path.lineTo(fill_rect.left() + 12.8, fill_rect.top() + 5.2)
            p.drawPath(path)
        else:
            if not is_enabled:
                border_color = QColor("#cbd5e1")
                bg_color = QColor("#f8fafc")
            else:
                border_color = QColor("#2563eb") if is_hover else QColor("#94a3b8")
                bg_color = QColor("#ffffff")
            p.setPen(QPen(border_color, 1.5))
            p.setBrush(bg_color)
            p.drawRoundedRect(box_rect, 4.0, 4.0)

        text_x = int(left + box_size + 10)
        text_rect = QRectF(text_x, 0, self.width() - text_x, self.height())
        p.setFont(self.font())
        p.setPen(QColor("#0f172a") if is_enabled else QColor("#94a3b8"))
        p.drawText(text_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), self.text())


class PreferencesDialog(QDialog):
    """
    @brief Modal preferences dialog for Hardware Pin Mapping, Port Filter, and System Startup.
    """
    def __init__(self, parent=None, config=None, current_driver="", current_port=""):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        raw_cfg = dict(config or DEFAULT_CONFIG)
        raw_filters = raw_cfg.get("port_filters")
        merged_filters = dict(DEFAULT_CONFIG["port_filters"])
        if isinstance(raw_filters, dict):
            for key in merged_filters:
                if key in raw_filters:
                    merged_filters[key] = bool(raw_filters[key])
        if not any(merged_filters.values()):
            merged_filters["usb"] = True
        raw_cfg["port_filters"] = merged_filters
        self.config = raw_cfg
        self.current_driver = current_driver
        self.current_port = current_port
        self.saved = False

        self.setStyleSheet(PREFERENCES_DIALOG_STYLESHEET)
        self._build_ui()
        self.layout().activate()
        hint = self.sizeHint()
        self.setFixedSize(max(490, hint.width()), hint.height())

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        grp_pins = QGroupBox("Hardware Pin Role Mapping")
        pin_layout = QFormLayout(grp_pins)
        pin_layout.setContentsMargins(14, 12, 14, 12)
        pin_layout.setSpacing(10)
        pin_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        self.cmb_dtr = PortComboBox(self)
        self.cmb_dtr.setFixedWidth(110)
        self.cmb_dtr.addItems(["Reset", "Boot"])

        self.cmb_rts = PortComboBox(self)
        self.cmb_rts.setFixedWidth(110)
        self.cmb_rts.addItems(["Boot", "Reset"])

        if self.config.get("dtr_role") == "Boot":
            self.cmb_dtr.setCurrentIndex(1)
            self.cmb_rts.setCurrentIndex(1)
        else:
            self.cmb_dtr.setCurrentIndex(0)
            self.cmb_rts.setCurrentIndex(0)

        self.cmb_dtr.currentIndexChanged.connect(self._on_dtr_changed)
        self.cmb_rts.currentIndexChanged.connect(self._on_rts_changed)

        pin_layout.addRow("DTR Line:", self.cmb_dtr)
        pin_layout.addRow("RTS Line:", self.cmb_rts)
        layout.addWidget(grp_pins)

        grp_filter = QGroupBox("Port Filter")
        filter_layout = QHBoxLayout(grp_filter)
        filter_layout.setContentsMargins(14, 12, 14, 12)
        filter_layout.setSpacing(14)

        port_filters = self.config.get("port_filters", DEFAULT_CONFIG["port_filters"])

        self.chk_filter_usb = SettingCheckBox("USB (ttyUSB*)")
        self.chk_filter_usb.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_filter_usb.setFixedHeight(24)
        self.chk_filter_usb.setChecked(bool(port_filters.get("usb", True)))
        self.chk_filter_usb.toggled.connect(
            lambda checked: self._on_filter_toggled(self.chk_filter_usb, checked)
        )
        filter_layout.addWidget(self.chk_filter_usb)

        self.chk_filter_acm = SettingCheckBox("ACM (ttyACM*)")
        self.chk_filter_acm.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_filter_acm.setFixedHeight(24)
        self.chk_filter_acm.setChecked(bool(port_filters.get("acm", False)))
        self.chk_filter_acm.toggled.connect(
            lambda checked: self._on_filter_toggled(self.chk_filter_acm, checked)
        )
        filter_layout.addWidget(self.chk_filter_acm)

        self.chk_filter_serial = SettingCheckBox("Serial (ttyS*)")
        self.chk_filter_serial.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_filter_serial.setFixedHeight(24)
        self.chk_filter_serial.setChecked(bool(port_filters.get("serial", False)))
        self.chk_filter_serial.toggled.connect(
            lambda checked: self._on_filter_toggled(self.chk_filter_serial, checked)
        )
        filter_layout.addWidget(self.chk_filter_serial)
        filter_layout.addStretch()
        self._sync_filter_checkbox_states()

        layout.addWidget(grp_filter)

        grp_startup = QGroupBox("System Startup")
        startup_layout = QVBoxLayout(grp_startup)
        startup_layout.setContentsMargins(14, 12, 14, 12)
        startup_layout.setSpacing(4)

        self.chk_autostart = SettingCheckBox("Start Minimized on Boot")
        self.chk_autostart.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_autostart.setFixedHeight(24)
        initial_autostart = False
        if self.parent() and hasattr(self.parent(), "_is_autostart_enabled"):
            initial_autostart = self.parent()._is_autostart_enabled()
        self.chk_autostart.setChecked(initial_autostart)
        startup_layout.addWidget(self.chk_autostart)
        layout.addWidget(grp_startup)

        act_row = QHBoxLayout()
        act_row.setSpacing(8)
        act_row.addStretch()

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setStyleSheet(
            "background: transparent; color: #334155; font-size: 12px; font-weight: normal; "
            "border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 12px;"
        )
        self.btn_cancel.clicked.connect(self.reject)
        act_row.addWidget(self.btn_cancel)

        self.btn_save = QPushButton("Save Settings")
        self.btn_save.setStyleSheet(
            "background-color: #2563eb; color: #ffffff; font-weight: bold; "
            "font-size: 12px; border: none; border-radius: 6px; padding: 5px 14px;"
        )
        self.btn_save.clicked.connect(self._save_and_accept)
        act_row.addWidget(self.btn_save)

        layout.addLayout(act_row)

    def _on_dtr_changed(self, idx: int):
        self.cmb_rts.blockSignals(True)
        self.cmb_rts.setCurrentIndex(idx)
        self.cmb_rts.blockSignals(False)

    def _on_rts_changed(self, idx: int):
        self.cmb_dtr.blockSignals(True)
        self.cmb_dtr.setCurrentIndex(idx)
        self.cmb_dtr.blockSignals(False)

    def _sync_filter_checkbox_states(self):
        """
        @brief Disable the sole remaining checked filter checkbox so the user sees it cannot be unchecked.
        """
        filter_boxes = (self.chk_filter_usb, self.chk_filter_acm, self.chk_filter_serial)
        checked_boxes = [box for box in filter_boxes if box.isChecked()]
        sole_checked = checked_boxes[0] if len(checked_boxes) == 1 else None
        for box in filter_boxes:
            is_locked = box is sole_checked
            box.setEnabled(not is_locked)
            box.setCursor(Qt.CursorShape.ArrowCursor if is_locked else Qt.CursorShape.PointingHandCursor)
            box.setToolTip("At least one port filter must remain enabled" if is_locked else "")

    def _on_filter_toggled(self, checkbox: QCheckBox, checked: bool):
        if not checked and not any(
            c.isChecked() for c in (self.chk_filter_usb, self.chk_filter_acm, self.chk_filter_serial)
        ):
            checkbox.blockSignals(True)
            checkbox.setChecked(True)
            checkbox.blockSignals(False)
        self._sync_filter_checkbox_states()

    def _save_and_accept(self):
        self.config["dtr_role"] = "Reset" if self.cmb_dtr.currentIndex() == 0 else "Boot"
        self.config["rts_role"] = "Boot" if self.cmb_rts.currentIndex() == 0 else "Reset"
        self.config["port_filters"] = {
            "usb": self.chk_filter_usb.isChecked(),
            "acm": self.chk_filter_acm.isChecked(),
            "serial": self.chk_filter_serial.isChecked(),
        }
        if self.parent() and hasattr(self.parent(), "_on_autostart_toggled"):
            cur_autostart = self.parent()._is_autostart_enabled()
            if self.chk_autostart.isChecked() != cur_autostart:
                self.parent()._on_autostart_toggled(self.chk_autostart.isChecked())
        save_user_config(self.config)
        self.saved = True
        self.accept()


class CustomTitleBar(QFrame):
    """
    @brief Minimalist frameless title bar with Close button only.
    """

    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setObjectName("title_bar")
        self.setFixedHeight(34)
        self._drag_pos = None

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 0, 8, 0)
        layout.setSpacing(4)

        self.lbl_title = QLabel(title, self)
        self.lbl_title.setObjectName("lbl_window_title")
        layout.addWidget(self.lbl_title)
        layout.addStretch()

        self.btn_close = QPushButton("✕", self)
        self.btn_close.setObjectName("btn_win_close")
        self.btn_close.setFixedSize(26, 26)
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_close.setToolTip("Close")
        if parent is not None:
            self.btn_close.clicked.connect(parent.close)
        layout.addWidget(self.btn_close)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            win = self.window()
            handle = win.windowHandle() if win is not None else None
            if handle is not None and handle.startSystemMove():
                return
            self._drag_pos = event.globalPosition().toPoint() - win.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            self.window().move(event.globalPosition().toPoint() - self._drag_pos)
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        super().mouseReleaseEvent(event)


class _BackdropOverlay(QWidget):
    """
    @brief Semi-transparent dimmed backdrop widget covering the parent's client area.
    """

    def __init__(self, parent, on_click):
        super().__init__(parent)
        self._on_click = on_click
        self.setGeometry(parent.rect())
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(15, 23, 42, 90))
        p.drawRoundedRect(QRectF(self.rect()), 12.0, 12.0)

    def mousePressEvent(self, event):
        if self._on_click:
            self._on_click()


class ConfirmDialog(QDialog):
    """
    @brief Minimalist frameless confirmation dialog with dimmed parent overlay.
    """

    def __init__(
        self,
        parent=None,
        title: str = "",
        message: str = "",
        confirm_text: str = "Confirm",
        cancel_text: str = "Cancel",
        default_confirm: bool = True,
    ):
        super().__init__(parent)
        self._overlay = _BackdropOverlay(parent, self.reject) if parent is not None else None
        self.setWindowTitle(title)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)
        self.setStyleSheet(CONFIRM_DIALOG_STYLESHEET)

        self._build_ui(title, message, confirm_text, cancel_text, default_confirm)
        self.adjustSize()

        if parent is not None:
            center = parent.mapToGlobal(parent.rect().center())
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)

    def _build_ui(
        self,
        title: str,
        message: str,
        confirm_text: str,
        cancel_text: str,
        default_confirm: bool,
    ):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame(self)
        self.card.setObjectName("confirm_card")
        self.card.setFixedWidth(380)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(15, 23, 42, 45))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(22, 20, 22, 18)
        card_layout.setSpacing(8)

        self.lbl_title = QLabel(title, self.card)
        self.lbl_title.setObjectName("confirm_title")
        self.lbl_title.setWordWrap(True)
        card_layout.addWidget(self.lbl_title)

        self.lbl_message = QLabel(message, self.card)
        self.lbl_message.setObjectName("confirm_message")
        self.lbl_message.setWordWrap(True)
        self.lbl_message.setTextFormat(Qt.TextFormat.RichText)
        card_layout.addWidget(self.lbl_message)

        card_layout.addSpacing(10)

        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        btn_row.setSpacing(8)
        btn_row.addStretch()

        self.btn_cancel = QPushButton(cancel_text, self.card)
        self.btn_cancel.setObjectName("btn_dialog_cancel")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_confirm = QPushButton(confirm_text, self.card)
        self.btn_confirm.setObjectName("btn_dialog_confirm")
        self.btn_confirm.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_confirm.clicked.connect(self.accept)
        btn_row.addWidget(self.btn_confirm)

        if default_confirm:
            self.btn_confirm.setDefault(True)
            self.btn_confirm.setAutoDefault(True)
            self.btn_confirm.setFocus()
        else:
            self.btn_cancel.setDefault(True)
            self.btn_cancel.setAutoDefault(True)
            self.btn_cancel.setFocus()

        card_layout.addLayout(btn_row)
        outer.addWidget(self.card)

    def showEvent(self, event):
        if self._overlay is not None and self.parent() is not None:
            self._overlay.setGeometry(self.parent().rect())
            self._overlay.show()
            self._overlay.raise_()
        super().showEvent(event)

    def done(self, result: int):
        if self._overlay is not None:
            self._overlay.hide()
            self._overlay.deleteLater()
            self._overlay = None
        super().done(result)

    def mousePressEvent(self, event):
        if not self.card.geometry().contains(event.pos()):
            self.reject()
            return
        super().mousePressEvent(event)

    @staticmethod
    def ask(
        parent,
        title: str,
        message: str,
        confirm_text: str = "Confirm",
        cancel_text: str = "Cancel",
        default_confirm: bool = True,
    ) -> bool:
        """
        @brief Show a modal confirmation dialog and return True if accepted.
        """
        dlg = ConfirmDialog(
            parent=parent,
            title=title,
            message=message,
            confirm_text=confirm_text,
            cancel_text=cancel_text,
            default_confirm=default_confirm,
        )
        return dlg.exec() == QDialog.DialogCode.Accepted
