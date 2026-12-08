"""
Reusable custom PyQt6 widgets, preferences dialog, and log HTML formatter.
"""

import html
import re

from PyQt6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGraphicsDropShadowEffect,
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
from styles import (
    CONFIRM_DIALOG_STYLESHEET,
    PREFERENCES_DIALOG_STYLESHEET,
    STATUS_BOX_BASE,
    status_badge_palette,
)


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


def parse_step_progress(line: str) -> tuple[int, int] | None:
    """
    @brief Extract numbered step progress (current, total) from a worker log line.
    @param line Raw log line text.
    @return Tuple of (current_step, total_steps) or None if no valid step marker exists.
    """
    body = line.strip("\r\n").lstrip()
    if re.search(r"\[(?:ERR|FAIL)\]\s*$", body):
        return None
    match = re.match(r"^\[(\d+)/(\d+)\]", body)
    if not match:
        return None
    current = int(match.group(1))
    total = int(match.group(2))
    if total <= 0 or current < 0 or current > total:
        return None
    return current, total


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


_LOG_TAG_RULES = (
    (r"^(\[(?:DONE|SUCCESS|OK)\])(.*)$", "#15803d"),
    (r"^(\[(?:FAIL|ERROR|ERR)\])(.*)$", "#dc2626"),
    (r"^(\[CANCEL\])(.*)$", "#475569"),
    (r"^(\[(?:WARN|!!)\])(.*)$", "#b45309"),
    (r"^(\[INFO\])(.*)$", "#0369a1"),
    (r"^(\[RESET\])(.*)$", "#475569"),
    (r"^(\[FLASH\])(.*)$", "#0d9488"),
)


def format_log_line(line: str, width_cols: int = 64) -> str:
    """
    @brief Convert a plain text log line into styled HTML with semantic tag colors.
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
    text_color = "#334155" if indent_spaces > 0 else "#0f172a"

    m_run = re.match(r"^(\[(?:RUN|ACTION)\])(.*)$", body)
    if m_run:
        tag = html.escape(m_run.group(1))
        rest = html.escape(m_run.group(2))
        return (
            '<div style="margin-top: 4px; margin-bottom: 2px;">'
            f'{indent_prefix}<span style="color: #1d4ed8; font-weight: bold;">{tag}</span>'
            f'<span style="color: {text_color};">{rest}</span></div>'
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

    m_err_colon = re.match(r"^Error:\s*(.+)$", body)
    if m_err_colon:
        rest = html.escape(f" {m_err_colon.group(1)}")
        return (
            f'{indent_prefix}<span style="color: #dc2626; font-weight: bold;">[ERR]</span>'
            f'<span style="color: {text_color};">{rest}</span>'
        )

    if re.match(r"^Error\b", body):
        rest = "" if body == "Error" else html.escape(f" {body}")
        return (
            f'{indent_prefix}<span style="color: #dc2626; font-weight: bold;">[ERR]</span>'
            f'<span style="color: {text_color};">{rest}</span>'
        )

    for pattern, tag_color in _LOG_TAG_RULES:
        m_tag = re.match(pattern, body)
        if m_tag:
            tag = html.escape(m_tag.group(1))
            rest = html.escape(m_tag.group(2))
            return (
                f'{indent_prefix}<span style="color: {tag_color}; font-weight: bold;">{tag}</span>'
                f'<span style="color: {text_color};">{rest}</span>'
            )

    escaped_body = html.escape(body)
    return f'{indent_prefix}<span style="color: {text_color};">{escaped_body}</span>'


def draw_vector_icon(
    painter: QPainter,
    kind: str,
    rect: QRectF,
    color: QColor,
) -> None:
    """
    @brief Draw a crisp, anti-aliased minimalist vector icon within the given bounding rectangle.
    @param painter Active QPainter instance.
    @param kind Icon identifier ('shield', 'close', 'refresh', 'warning', 'reset', 'settings').
    @param rect Target square bounding rectangle in logical pixels.
    @param color Stroke/fill color.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    cx = rect.center().x()
    cy = rect.center().y()
    size = min(rect.width(), rect.height())
    s = size / 16.0  # Normalized 16x16 coordinate grid

    pen = QPen(
        color,
        max(1.2, 1.5 * s),
        Qt.PenStyle.SolidLine,
        Qt.PenCapStyle.RoundCap,
        Qt.PenJoinStyle.RoundJoin,
    )
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    def pt(gx: float, gy: float) -> tuple[float, float]:
        return cx + (gx - 8.0) * s, cy + (gy - 8.0) * s

    if kind == "shield":
        path = QPainterPath()
        path.moveTo(*pt(8.0, 2.0))
        path.lineTo(*pt(13.0, 4.0))
        path.lineTo(*pt(13.0, 8.2))
        path.quadTo(*pt(13.0, 12.2), *pt(8.0, 14.2))
        path.quadTo(*pt(3.0, 12.2), *pt(3.0, 8.2))
        path.lineTo(*pt(3.0, 4.0))
        path.closeSubpath()
        painter.drawPath(path)

        check = QPainterPath()
        check.moveTo(*pt(5.8, 8.2))
        check.lineTo(*pt(7.3, 9.8))
        check.lineTo(*pt(10.5, 6.4))
        painter.drawPath(check)

    elif kind == "close":
        painter.drawLine(QPointF(*pt(4.5, 4.5)), QPointF(*pt(11.5, 11.5)))
        painter.drawLine(QPointF(*pt(11.5, 4.5)), QPointF(*pt(4.5, 11.5)))

    elif kind == "refresh":
        arc_rect = QRectF(cx - 5.0 * s, cy - 5.0 * s, 10.0 * s, 10.0 * s)
        painter.drawArc(arc_rect, 40 * 16, 285 * 16)
        arrow = QPainterPath()
        arrow.moveTo(*pt(10.4, 2.6))
        arrow.lineTo(*pt(12.6, 4.8))
        arrow.lineTo(*pt(9.6, 5.2))
        painter.drawPath(arrow)

    elif kind == "warning":
        tri = QPainterPath()
        tri.moveTo(*pt(8.0, 2.3))
        tri.lineTo(*pt(14.0, 13.0))
        tri.lineTo(*pt(2.0, 13.0))
        tri.closeSubpath()
        painter.drawPath(tri)
        painter.drawLine(QPointF(*pt(8.0, 6.2)), QPointF(*pt(8.0, 9.4)))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        dot_r = max(0.85, 0.9 * s)
        dx, dy = pt(8.0, 11.3)
        painter.drawEllipse(QRectF(dx - dot_r, dy - dot_r, dot_r * 2.0, dot_r * 2.0))

    elif kind == "reset":
        # Minimalist outline lightning bolt glyph
        bolt = QPainterPath()
        bolt.moveTo(*pt(9.0, 2.0))
        bolt.lineTo(*pt(3.8, 9.0))
        bolt.lineTo(*pt(7.8, 9.0))
        bolt.lineTo(*pt(7.0, 14.0))
        bolt.lineTo(*pt(12.2, 7.0))
        bolt.lineTo(*pt(8.2, 7.0))
        bolt.closeSubpath()
        painter.drawPath(bolt)

    elif kind == "settings":
        painter.drawLine(QPointF(*pt(2.5, 5.2)), QPointF(*pt(13.5, 5.2)))
        painter.drawLine(QPointF(*pt(2.5, 10.8)), QPointF(*pt(13.5, 10.8)))
        knob_r = 1.65 * s
        painter.setBrush(QBrush(QColor("#ffffff")))
        k1x, k1y = pt(5.6, 5.2)
        painter.drawEllipse(QRectF(k1x - knob_r, k1y - knob_r, knob_r * 2.0, knob_r * 2.0))
        k2x, k2y = pt(10.4, 10.8)
        painter.drawEllipse(QRectF(k2x - knob_r, k2y - knob_r, knob_r * 2.0, knob_r * 2.0))

    painter.restore()


def paint_rounded_surface(
    painter: QPainter,
    rect: QRect,
    radius: float,
    fill: QColor,
    border: QColor | None = None,
    border_width: float = 1.0,
) -> None:
    """
    @brief Paint a subpixel-aligned, anti-aliased rounded rectangle surface and optional border.
    @param painter Active QPainter instance.
    @param rect Widget bounding rectangle.
    @param radius Corner radius in logical pixels.
    @param fill Background fill color (transparent skips fill).
    @param border Optional border color.
    @param border_width Stroke width in logical pixels.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    brush = QBrush(fill) if fill.alpha() > 0 else Qt.BrushStyle.NoBrush
    if border is not None and border_width > 0.0:
        inset = max(0.75, border_width / 2.0 + 0.25)
        adj_radius = max(1.0, radius - (inset - 0.5))
        box = QRectF(
            rect.left() + inset,
            rect.top() + inset,
            rect.width() - 2.0 * inset,
            rect.height() - 2.0 * inset,
        )
        pen = QPen(
            border,
            border_width,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.setBrush(brush)
        painter.drawRoundedRect(box, adj_radius, adj_radius)
    elif fill.alpha() > 0:
        inset = 0.5
        box = QRectF(
            rect.left() + inset,
            rect.top() + inset,
            rect.width() - 2.0 * inset,
            rect.height() - 2.0 * inset,
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(brush)
        painter.drawRoundedRect(box, radius, radius)
    painter.restore()


class SmoothButton(QPushButton):
    """
    @brief QPushButton subclass that paints subpixel anti-aliased rounded surfaces, borders, and optional vector icons.
    """

    def __init__(self, text: str = "", parent=None, icon_kind: str = ""):
        super().__init__(text, parent)
        self._hovered = False
        self._icon_kind = icon_kind
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self):
        base = super().sizeHint()
        if self._icon_kind and self.text():
            return QSize(base.width() + 18, max(base.height(), 28))
        return base

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._hovered = False
        super().hideEvent(event)

    def _resolve_surface_style(self) -> tuple[float, QColor, QColor | None, float]:
        """
        @brief Resolve corner radius, background fill, border color, and stroke width by button state.
        @return Tuple of (radius, fill_color, border_color, border_width).
        """
        name = self.objectName()
        enabled = self.isEnabled()
        hovered = enabled and (self._hovered or self.underMouse())
        pressed = enabled and self.isDown()
        focused = enabled and self.hasFocus()

        if name == "btn_scan":
            if not enabled:
                return 8.0, QColor("#f8fafc"), QColor("#e2e8f0"), 1.0
            if hovered or pressed:
                return 8.0, QColor("#f1f5f9"), QColor("#94a3b8"), 1.0
            return 8.0, QColor("#f8fafc"), QColor("#cbd5e1"), 1.0

        if name == "btn_patch":
            if not enabled:
                return 8.0, QColor("#f8fafc"), QColor("#e2e8f0"), 1.0
            if str(self.property("secondary")).lower() == "true":
                if hovered or pressed:
                    return 8.0, QColor("#f1f5f9"), QColor("#94a3b8"), 1.0
                return 8.0, QColor("#ffffff"), QColor("#cbd5e1"), 1.0
            if pressed:
                return 8.0, QColor("#1e40af"), None, 0.0
            if hovered:
                return 8.0, QColor("#1d4ed8"), None, 0.0
            return 8.0, QColor("#2563eb"), None, 0.0

        if name == "btn_restore":
            if not enabled:
                return 8.0, QColor("#f8fafc"), QColor("#e2e8f0"), 1.0
            if hovered or pressed:
                return 8.0, QColor("#f1f5f9"), QColor("#cbd5e1"), 1.0
            return 8.0, QColor("#ffffff"), QColor("#cbd5e1"), 1.0

        if name in ("btn_reset", "btn_settings"):
            if not enabled:
                return 7.0, QColor(255, 255, 255, 140), QColor("#e2e8f0"), 1.0
            if hovered or pressed:
                return 7.0, QColor("#f8fafc"), QColor("#94a3b8"), 1.0
            return 7.0, QColor("#ffffff"), QColor("#dce3ec"), 1.0

        if name == "btn_dialog_cancel":
            if not enabled:
                return 8.0, QColor("#f8fafc"), QColor("#e2e8f0"), 1.0
            if hovered or pressed or focused:
                fill = QColor("#f8fafc") if (hovered or pressed) else QColor("#ffffff")
                return 8.0, fill, QColor("#94a3b8"), 1.0
            return 8.0, QColor("#ffffff"), QColor("#cbd5e1"), 1.0

        if name == "btn_dialog_confirm":
            if not enabled:
                return 8.0, QColor("#f8fafc"), QColor("#e2e8f0"), 1.0
            if pressed:
                return 8.0, QColor("#1e40af"), None, 0.0
            if hovered or focused:
                return 8.0, QColor("#1d4ed8"), None, 0.0
            return 8.0, QColor("#2563eb"), None, 0.0

        return 8.0, QColor("#ffffff"), QColor("#cbd5e1"), 1.0

    def _resolve_foreground_color(self) -> QColor:
        """
        @brief Resolve text and icon color matching the current button interaction state.
        @return Foreground QColor.
        """
        if not self.isEnabled():
            return QColor("#94a3b8")
        if self._hovered or self.underMouse() or self.isDown():
            return QColor("#0f172a")
        return QColor("#475569")

    def paintEvent(self, event):
        radius, fill, border, border_width = self._resolve_surface_style()
        painter = QPainter(self)
        paint_rounded_surface(painter, self.rect(), radius, fill, border, border_width)
        if self._icon_kind:
            fg = self._resolve_foreground_color()
            text = self.text()
            if not text:
                icon_size = 15.0
                icon_rect = QRectF(
                    (self.width() - icon_size) / 2.0,
                    (self.height() - icon_size) / 2.0,
                    icon_size,
                    icon_size,
                )
                draw_vector_icon(painter, self._icon_kind, icon_rect, fg)
                painter.end()
                return
            icon_size = 13.0
            gap = 6.0
            painter.setFont(self.font())
            fm = painter.fontMetrics()
            text_w = fm.horizontalAdvance(text)
            total_w = icon_size + gap + text_w
            start_x = (self.width() - total_w) / 2.0
            icon_rect = QRectF(
                start_x,
                (self.height() - icon_size) / 2.0,
                icon_size,
                icon_size,
            )
            draw_vector_icon(painter, self._icon_kind, icon_rect, fg)
            text_rect = QRectF(start_x + icon_size + gap, 0.0, text_w + 2.0, float(self.height()))
            painter.setPen(fg)
            painter.drawText(text_rect, int(Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft), text)
            painter.end()
            return
        painter.end()
        super().paintEvent(event)


class DriverPill(QLabel):
    """
    @brief QLabel driver badge that paints an anti-aliased thin rounded surface and border.
    """

    BORDER_WIDTH = 0.75
    CORNER_RADIUS = 7.0

    def __init__(self, text: str = "", parent=None):
        """
        @brief Initialize the driver pill widget.
        @param text Initial driver text.
        @param parent Optional parent widget.
        """
        super().__init__(text, parent)
        self.setStyleSheet(
            "background-color: transparent; border: 1px solid transparent; "
            "color: #475569; padding: 4px 9px; font-size: 10.5px; font-weight: 600;"
        )

    def paintEvent(self, event):
        """
        @brief Paint anti-aliased pill background and thin border before driver label text.
        @param event Qt paint event.
        """
        painter = QPainter(self)
        paint_rounded_surface(
            painter,
            self.rect(),
            self.CORNER_RADIUS,
            QColor("#f8fafc"),
            QColor("#e2e8f0"),
            self.BORDER_WIDTH,
        )
        painter.end()
        super().paintEvent(event)


class WarningIcon(QWidget):
    """
    @brief Compact anti-aliased vector warning triangle widget.
    """

    def __init__(self, parent=None, color: str = "#b45309"):
        super().__init__(parent)
        self._color = QColor(color)
        self.setFixedSize(14, 14)

    def paintEvent(self, event):
        painter = QPainter(self)
        draw_vector_icon(painter, "warning", QRectF(0.0, 0.0, float(self.width()), float(self.height())), self._color)
        painter.end()


class _TitleCloseButton(QPushButton):
    """
    @brief Frameless window close button rendering a crisp anti-aliased vector cross.
    """

    def __init__(self, parent=None):
        super().__init__("", parent)
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        color = QColor("#dc2626") if (self._hovered or self.underMouse() or self.isDown()) else QColor("#475569")
        painter = QPainter(self)
        icon_rect = QRectF((self.width() - 12.0) / 2.0, (self.height() - 12.0) / 2.0, 12.0, 12.0)
        draw_vector_icon(painter, "close", icon_rect, color)
        painter.end()


class StatusPill(QLabel):
    """
    @brief QLabel status pill that paints an anti-aliased thin rounded surface and border.
    """

    BORDER_WIDTH = 0.75
    CORNER_RADIUS = 10.0

    def __init__(self, text: str = "", state: str = "checking", parent=None):
        """
        @brief Initialize the status pill widget.
        @param text Initial label text.
        @param state Initial visual state key ('active', 'inactive', 'stock', 'none', 'checking').
        @param parent Optional parent widget.
        """
        super().__init__(text, parent)
        self._state = state
        self._bg_color = QColor()
        self._border_color = QColor()
        self.set_state(state)

    def set_state(self, state: str) -> None:
        """
        @brief Update visual palette and text styling for the given status state.
        @param state One of 'active', 'inactive', 'stock', 'none', 'checking'.
        """
        self._state = state
        bg_hex, border_hex, text_hex = status_badge_palette(state)
        self._bg_color = QColor(bg_hex)
        self._border_color = QColor(border_hex)
        self.setStyleSheet(
            f"background-color: transparent; border: 1px solid transparent; "
            f"color: {text_hex}; {STATUS_BOX_BASE}"
        )
        self.update()

    def paintEvent(self, event):
        """
        @brief Paint anti-aliased pill background and thin border before label text.
        @param event Qt paint event.
        """
        painter = QPainter(self)
        paint_rounded_surface(
            painter,
            self.rect(),
            self.CORNER_RADIUS,
            self._bg_color,
            self._border_color,
            self.BORDER_WIDTH,
        )
        painter.end()
        super().paintEvent(event)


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

        p.setPen(QPen(border, 1.0))
        p.setBrush(QBrush(bg))
        track_rect = QRectF(0.75, 0.75, w - 1.5, h - 1.5)
        track_r = track_rect.height() / 2.0
        p.drawRoundedRect(track_rect, track_r, track_r)

        pad = 3.0
        tr = r - pad
        x_left = pad + tr
        x_right = w - pad - tr
        cx = x_left + (x_right - x_left) * self._position
        cy = r

        p.setPen(QPen(QColor(0, 0, 0, 28), 0.75))
        p.setBrush(QBrush(thumb))
        p.drawEllipse(QRectF(cx - tr, cy - tr, tr * 2.0, tr * 2.0))


class FooterProgressBar(QWidget):
    """
    @brief Minimalist anti-aliased capsule progress bar for footer background tasks.
    """

    TRACK_COLOR = QColor("#e2e8f0")
    TRACK_BORDER = QColor("#cbd5e1")
    GRAD_START = QColor("#3b82f6")
    GRAD_END = QColor("#2563eb")
    BAR_HEIGHT = 5
    BAR_WIDTH = 220

    def __init__(self, parent=None):
        """
        @brief Initialize footer progress bar in indeterminate-ready idle state.
        @param parent Optional parent widget.
        """
        super().__init__(parent)
        self.setFixedSize(self.BAR_WIDTH, self.BAR_HEIGHT)
        self._indeterminate = True
        self._progress = 0.0
        self._phase = 0.0
        self._shimmer_phase = 0.0

        self._phase_anim = QPropertyAnimation(self, b"indeterminatePhase", self)
        self._phase_anim.setDuration(1150)
        self._phase_anim.setStartValue(0.0)
        self._phase_anim.setEndValue(1.0)
        self._phase_anim.setLoopCount(-1)
        self._phase_anim.setEasingCurve(QEasingCurve.Type.InOutSine)

        self._shimmer_anim = QPropertyAnimation(self, b"shimmerPhase", self)
        self._shimmer_anim.setDuration(1350)
        self._shimmer_anim.setStartValue(0.0)
        self._shimmer_anim.setEndValue(1.0)
        self._shimmer_anim.setLoopCount(-1)
        self._shimmer_anim.setEasingCurve(QEasingCurve.Type.Linear)

        self._progress_anim = QPropertyAnimation(self, b"progress", self)
        self._progress_anim.setDuration(200)
        self._progress_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _get_progress(self) -> float:
        return self._progress

    def _set_progress_prop(self, value: float) -> None:
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    progress = pyqtProperty(float, _get_progress, _set_progress_prop)

    def _get_phase(self) -> float:
        return self._phase

    def _set_phase_prop(self, value: float) -> None:
        self._phase = float(value)
        self.update()

    indeterminatePhase = pyqtProperty(float, _get_phase, _set_phase_prop)

    def _get_shimmer_phase(self) -> float:
        return self._shimmer_phase

    def _set_shimmer_phase_prop(self, value: float) -> None:
        self._shimmer_phase = float(value)
        self.update()

    shimmerPhase = pyqtProperty(float, _get_shimmer_phase, _set_shimmer_phase_prop)

    def start(self) -> None:
        """
        @brief Enter indeterminate sliding mode for an active background task.
        """
        self._progress_anim.stop()
        self._shimmer_anim.stop()
        self._indeterminate = True
        self._progress = 0.0
        self._phase = 0.0
        self._shimmer_phase = 0.0
        self._phase_anim.stop()
        self._phase_anim.start()
        self.update()

    def set_progress(self, value: float, animated: bool = True) -> None:
        """
        @brief Switch to determinate mode and smoothly advance toward target fraction.
        @param value Progress fraction in [0.0, 1.0].
        @param animated Whether to animate transitions when visible.
        """
        target = max(0.0, min(1.0, float(value)))
        self._indeterminate = False
        self._phase_anim.stop()
        if self._shimmer_anim.state() != QPropertyAnimation.State.Running:
            self._shimmer_phase = 0.0
            self._shimmer_anim.start()
        if animated and self.isVisible():
            self._progress_anim.stop()
            self._progress_anim.setStartValue(self._progress)
            self._progress_anim.setEndValue(target)
            self._progress_anim.start()
        else:
            self._progress_anim.stop()
            self._progress = target
            self.update()

    def stop(self) -> None:
        """
        @brief Halt all animations and reset internal progress state.
        """
        self._phase_anim.stop()
        self._shimmer_anim.stop()
        self._progress_anim.stop()
        self._indeterminate = True
        self._progress = 0.0
        self._phase = 0.0
        self._shimmer_phase = 0.0
        self.update()

    def paintEvent(self, event) -> None:
        """
        @brief Paint anti-aliased capsule track, gradient fill, shimmer sweep, and crisp hairline border.
        """
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        track_rect = QRectF(0.5, 0.5, w - 1.0, h - 1.0)
        r = track_rect.height() / 2.0

        clip_path = QPainterPath()
        clip_path.addRoundedRect(track_rect, r, r)

        p.save()
        p.setClipPath(clip_path)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QBrush(self.TRACK_COLOR))
        p.drawRoundedRect(track_rect, r, r)

        if self._indeterminate:
            seg_w = max(36.0, track_rect.width() * 0.34)
            x = track_rect.left() - seg_w + (track_rect.width() + seg_w) * self._phase
            grad = QLinearGradient(x, 0.0, x + seg_w, 0.0)
            grad.setColorAt(0.0, QColor("#60a5fa"))
            grad.setColorAt(0.45, self.GRAD_START)
            grad.setColorAt(1.0, self.GRAD_END)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(
                QRectF(x, track_rect.top(), seg_w, track_rect.height()), r, r
            )
        elif self._progress > 0.0:
            fill_w = min(track_rect.width(), max(track_rect.height(), track_rect.width() * self._progress))
            fill_rect = QRectF(track_rect.left(), track_rect.top(), fill_w, track_rect.height())
            grad = QLinearGradient(fill_rect.left(), 0.0, fill_rect.right(), 0.0)
            grad.setColorAt(0.0, self.GRAD_START)
            grad.setColorAt(1.0, self.GRAD_END)
            p.setBrush(QBrush(grad))
            p.drawRoundedRect(fill_rect, r, r)

            if fill_w > 10.0:
                fill_clip = QPainterPath()
                fill_clip.addRoundedRect(fill_rect, r, r)
                p.setClipPath(fill_clip, Qt.ClipOperation.IntersectClip)
                shimmer_w = max(28.0, fill_w * 0.45)
                sx = fill_rect.left() - shimmer_w + (fill_w + shimmer_w) * self._shimmer_phase
                shimmer_grad = QLinearGradient(sx, 0.0, sx + shimmer_w, 0.0)
                shimmer_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
                shimmer_grad.setColorAt(0.5, QColor(255, 255, 255, 95))
                shimmer_grad.setColorAt(1.0, QColor(255, 255, 255, 0))
                p.setBrush(QBrush(shimmer_grad))
                p.drawRect(QRectF(sx, fill_rect.top(), shimmer_w, fill_rect.height()))
        p.restore()

        p.setPen(QPen(self.TRACK_BORDER, 0.75))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(track_rect, r, r)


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
        self._hovered = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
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

    def enterEvent(self, event):
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._hovered = False
        super().hideEvent(event)

    def showPopup(self):
        container = self.view().parentWidget()
        if container:
            container.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
            container.setStyleSheet("background: transparent; border: none;")
        super().showPopup()
        self.update()

    def hidePopup(self):
        super().hidePopup()
        self.update()

    def mouseDoubleClickEvent(self, event):
        self.doubleClicked.emit()
        super().mouseDoubleClickEvent(event)

    def paintEvent(self, event):
        is_enabled = self.isEnabled()
        is_active = is_enabled and (self._hovered or self.underMouse() or self.view().isVisible())
        fill = QColor("#f1f5f9") if is_active else QColor("#f8fafc")
        border = QColor("#e2e8f0") if not is_enabled else (QColor("#94a3b8") if is_active else QColor("#cbd5e1"))
        border_w = 1.0

        bg_painter = QPainter(self)
        paint_rounded_surface(bg_painter, self.rect(), 8.0, fill, border, border_w)
        bg_painter.end()

        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(
            QPen(
                QColor("#475569") if is_active else QColor("#64748b"),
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


class PreferencesDialog(QDialog):
    """
    @brief Modal frameless preferences dialog for Hardware Pin Mapping, Port Filter, and System Startup.
    """
    def __init__(self, parent=None, config=None, current_driver="", current_port=""):
        super().__init__(parent)
        self._overlay = _BackdropOverlay(parent, self.reject) if parent is not None else None
        self.setWindowTitle("Settings")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setModal(True)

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
        self.setFixedSize(max(500, hint.width()), hint.height())

        if parent is not None:
            center = parent.mapToGlobal(parent.rect().center())
            self.move(center.x() - self.width() // 2, center.y() - self.height() // 2)

    def _add_section_header(self, layout: QVBoxLayout, text: str):
        """
        @brief Add a compact uppercase section label to the preferences card.
        @param layout Target card layout.
        @param text Section header string.
        """
        lbl = QLabel(text, self.card)
        lbl.setObjectName("preferences_section_title")
        layout.addWidget(lbl)

    def _add_divider(self, layout: QVBoxLayout):
        """
        @brief Add a thin horizontal divider between settings sections.
        @param layout Target card layout.
        """
        divider = QFrame(self.card)
        divider.setObjectName("preferences_divider")
        divider.setFixedHeight(1)
        layout.addWidget(divider)

    def _build_ui(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.card = QFrame(self)
        self.card.setObjectName("preferences_card")
        self.card.setFixedWidth(460)

        shadow = QGraphicsDropShadowEffect(self.card)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(15, 23, 42, 45))
        self.card.setGraphicsEffect(shadow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(22, 20, 22, 18)
        card_layout.setSpacing(12)

        self.lbl_title = QLabel("Settings", self.card)
        self.lbl_title.setObjectName("preferences_title")
        card_layout.addWidget(self.lbl_title)

        # Section 1: Hardware Pin Role Mapping
        self._add_section_header(card_layout, "HARDWARE PIN ROLE MAPPING")
        pin_layout = QFormLayout()
        pin_layout.setContentsMargins(0, 2, 0, 2)
        pin_layout.setHorizontalSpacing(16)
        pin_layout.setVerticalSpacing(8)
        pin_layout.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)

        self.cmb_dtr = PortComboBox(self.card)
        self.cmb_dtr.setFixedWidth(110)
        self.cmb_dtr.addItems(["Reset", "Boot"])

        self.cmb_rts = PortComboBox(self.card)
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
        card_layout.addLayout(pin_layout)

        self._add_divider(card_layout)

        # Section 2: Port Filter
        self._add_section_header(card_layout, "PORT FILTER")
        filter_layout = QHBoxLayout()
        filter_layout.setContentsMargins(0, 2, 0, 2)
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
        card_layout.addLayout(filter_layout)

        self._add_divider(card_layout)

        # Section 3: System Startup
        self._add_section_header(card_layout, "SYSTEM STARTUP")
        startup_layout = QVBoxLayout()
        startup_layout.setContentsMargins(0, 2, 0, 2)
        startup_layout.setSpacing(4)

        self.chk_autostart = SettingCheckBox("Start Minimized on Boot")
        self.chk_autostart.setCursor(Qt.CursorShape.PointingHandCursor)
        self.chk_autostart.setFixedHeight(24)
        initial_autostart = False
        if self.parent() and hasattr(self.parent(), "_is_autostart_enabled"):
            initial_autostart = self.parent()._is_autostart_enabled()
        self.chk_autostart.setChecked(initial_autostart)
        startup_layout.addWidget(self.chk_autostart)
        card_layout.addLayout(startup_layout)

        card_layout.addSpacing(4)

        act_row = QHBoxLayout()
        act_row.setContentsMargins(0, 0, 0, 0)
        act_row.setSpacing(8)
        act_row.addStretch()

        self.btn_cancel = SmoothButton("Cancel", self.card)
        self.btn_cancel.setObjectName("btn_dialog_cancel")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        act_row.addWidget(self.btn_cancel)

        self.btn_save = SmoothButton("Save Settings", self.card)
        self.btn_save.setObjectName("btn_dialog_confirm")
        self.btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_save.setDefault(True)
        self.btn_save.setAutoDefault(True)
        self.btn_save.clicked.connect(self._save_and_accept)
        act_row.addWidget(self.btn_save)

        card_layout.addLayout(act_row)
        outer.addWidget(self.card)

    def showEvent(self, event):
        """
        @brief Show and raise the dimmed backdrop overlay when the modal opens.
        """
        if self._overlay is not None and self.parent() is not None:
            self._overlay.setGeometry(self.parent().rect())
            self._overlay.show()
            self._overlay.raise_()
        super().showEvent(event)

    def done(self, result: int):
        """
        @brief Dismiss and clean up the backdrop overlay when the dialog closes.
        @param result Qt dialog result code.
        """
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
        layout.setContentsMargins(20, 0, 8, 0)
        layout.setSpacing(4)

        self.lbl_title = QLabel(title, self)
        self.lbl_title.setObjectName("lbl_window_title")
        layout.addWidget(self.lbl_title)
        layout.addStretch()

        self.btn_close = _TitleCloseButton(self)
        self.btn_close.setObjectName("btn_win_close")
        self.btn_close.setFixedSize(26, 26)
        self.btn_close.setAccessibleName("Close window")
        self.btn_close.setCursor(Qt.CursorShape.PointingHandCursor)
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

        self.btn_cancel = SmoothButton(cancel_text, self.card)
        self.btn_cancel.setObjectName("btn_dialog_cancel")
        self.btn_cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_cancel.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_cancel)

        self.btn_confirm = SmoothButton(confirm_text, self.card)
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
