"""
System tray icon renderer and autostart desktop entry helpers.
"""

import os
import sys

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap

from constants import APP_ICON_DIR, APP_ICON_FILE, APP_NAME, AUTOSTART_DIR, AUTOSTART_FILE, BINARY_NAME


def _draw_status_badge(painter: QPainter, center: QPointF, radius: float, state: str):
    """
    @brief Draw a consistent circular status badge (active/inactive/default).
    @param painter Active QPainter instance.
    @param center Center point of the badge.
    @param radius Badge circle radius in logical pixels.
    @param state State string: 'active', 'inactive', or 'default'.
    """
    if state == "active":
        pip_fill = QColor("#10b981")
        pip_border = QColor("#047857")
    elif state == "inactive":
        pip_fill = QColor("#f59e0b")
        pip_border = QColor("#b45309")
    else:
        pip_fill = QColor("#94a3b8")
        pip_border = QColor("#475569")

    painter.setPen(QPen(pip_border, 1.0))
    painter.setBrush(QBrush(pip_fill))
    painter.drawEllipse(center, radius, radius)

    stroke = max(1.1, radius * 0.30)
    if state == "active":
        r_check = radius * 0.48
        checkmark = QPainterPath()
        checkmark.moveTo(center.x() - r_check, center.y() - r_check * 0.05)
        checkmark.lineTo(center.x() - r_check * 0.3, center.y() + r_check * 0.65)
        checkmark.lineTo(center.x() + r_check, center.y() - r_check * 0.65)
        painter.setPen(
            QPen(
                QColor("#ffffff"),
                stroke,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
        )
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(checkmark)
    elif state == "inactive":
        r_dash = radius * 0.48
        painter.setPen(QPen(QColor("#ffffff"), stroke, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.drawLine(
            QPointF(center.x() - r_dash, center.y()),
            QPointF(center.x() + r_dash, center.y()),
        )
    else:
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#ffffff")))
        painter.drawEllipse(center, radius * 0.30, radius * 0.30)


def make_tray_icon(state: str) -> QIcon:
    """
    @brief Render a sleek HiDPI USB-UART adapter icon with real-time status pip.
    @param state State string: 'active', 'inactive', 'default', or 'none'.
    @return QIcon instance with rendered hardware USB adapter and badge.
    """
    scale = 2.0
    logical_size = 22
    pixmap = QPixmap(int(logical_size * scale), int(logical_size * scale))
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    # 1. USB Type-A Metal Connector (Top)
    painter.setPen(QPen(QColor("#94a3b8"), 1.2))
    painter.setBrush(QBrush(QColor("#e2e8f0")))
    painter.drawRoundedRect(QRectF(6.0, 1.8, 10.0, 5.8), 1.2, 1.2)

    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(QColor("#64748b")))
    painter.drawRect(QRectF(7.6, 3.4, 2.0, 2.2))
    painter.drawRect(QRectF(12.4, 3.4, 2.0, 2.2))

    # 2. USB Dongle Body (Main Chassis)
    body_path = QPainterPath()
    body_path.addRoundedRect(QRectF(4.0, 7.2, 14.0, 12.8), 2.5, 2.5)

    if state == "none":
        painter.setPen(QPen(QColor("#94a3b8"), 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(QBrush(QColor(241, 245, 249, 120)))
        painter.drawPath(body_path)
    else:
        painter.setPen(QPen(QColor("#475569"), 1.2))
        painter.setBrush(QBrush(QColor("#1e293b")))
        painter.drawPath(body_path)

        painter.setPen(QPen(QColor("#64748b"), 1.0))
        painter.drawLine(QPointF(6.5, 10.5), QPointF(10.0, 10.5))
        painter.drawLine(QPointF(6.5, 12.5), QPointF(10.0, 12.5))
        painter.drawLine(QPointF(6.5, 14.5), QPointF(9.0, 14.5))

        # 3. Status Badge Pip (Bottom-Right Corner)
        pip_center = QPointF(15.5, 15.5)
        pip_radius = 4.0

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(QColor("#0f172a")))
        painter.drawEllipse(pip_center, pip_radius + 1.2, pip_radius + 1.2)
        _draw_status_badge(painter, pip_center, pip_radius, state)

    painter.end()
    return QIcon(pixmap)


def make_status_dot_icon(state: str) -> QIcon:
    """
    @brief Render a crisp HiDPI Soft Halo Ring status icon for the system tray menu.
    @param state State string: 'active', 'inactive', or 'default'.
    @return QIcon instance representing the current port/driver status.
    """
    scale = 2.0
    logical_size = 16
    pixmap = QPixmap(int(logical_size * scale), int(logical_size * scale))
    pixmap.setDevicePixelRatio(scale)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)

    center = QPointF(logical_size / 2.0, logical_size / 2.0)
    radius = 6.0

    palette = {
        "active": (QColor(16, 185, 129, 60), QColor("#059669")),
        "inactive": (QColor(245, 158, 11, 65), QColor("#d97706")),
        "default": (QColor(100, 116, 139, 55), QColor("#64748b")),
    }
    halo, core = palette.get(state, palette["default"])
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QBrush(halo))
    painter.drawEllipse(center, radius, radius)
    painter.setBrush(QBrush(core))
    painter.drawEllipse(center, radius * 0.56, radius * 0.56)

    painter.end()
    icon = QIcon(pixmap)
    # Keep vibrant status colors even when tray_act_status is disabled
    icon.addPixmap(pixmap, QIcon.Mode.Disabled)
    return icon


def get_autostart_exec_command(entry_script: str) -> str:
    """
    @brief Resolve the absolute command path to launch this tool minimized.
    @param entry_script Path to main.py when running from source.
    @return Command string suitable for desktop entry Exec field.
    """
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'

    root_dir = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    for bin_name in (BINARY_NAME, APP_NAME):
        bin_candidate = os.path.join(root_dir, bin_name)
        if os.path.isfile(bin_candidate) and os.access(bin_candidate, os.X_OK):
            return f'"{bin_candidate}" --minimized'

    run_sh = os.path.join(root_dir, "scripts", "run.sh")
    if os.path.isfile(run_sh) and os.access(run_sh, os.X_OK):
        return f'"{run_sh}" --minimized'

    return f'"{sys.executable}" "{entry_script}" --minimized'


def ensure_app_icon_saved(icon_file: str = APP_ICON_FILE, icon_dir: str = APP_ICON_DIR) -> None:
    """
    @brief Persist vector tray icon as PNG for desktop environment integration.
    """
    try:
        os.makedirs(icon_dir, exist_ok=True)
        if not os.path.isfile(icon_file):
            icon = make_tray_icon("active")
            pixmap = icon.pixmap(QSize(64, 64))
            pixmap.save(icon_file, "PNG")
    except Exception:
        pass


def write_autostart_entry(
    enabled: bool,
    entry_script: str,
    autostart_file: str = AUTOSTART_FILE,
    autostart_dir: str = AUTOSTART_DIR,
    icon_file: str = APP_ICON_FILE,
) -> None:
    """
    @brief Create or remove the XDG autostart desktop entry.
    @param enabled True to enable autostart, False to remove it.
    @param entry_script Path to main.py when running from source.
    """
    if enabled:
        os.makedirs(autostart_dir, exist_ok=True)
        ensure_app_icon_saved(icon_file=icon_file, icon_dir=os.path.dirname(icon_file))
        exec_cmd = get_autostart_exec_command(entry_script)
        icon_val = icon_file if os.path.isfile(icon_file) else "utilities-terminal"
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Version=1.0\n"
            f"Name={APP_NAME}\n"
            "GenericName=Serial DTR/RTS Reset Shield\n"
            "Comment=Prevent unwanted serial DTR/RTS resets on USB-UART adapters\n"
            f"Exec={exec_cmd}\n"
            f"Icon={icon_val}\n"
            "Terminal=false\n"
            "Categories=Utility;Development;\n"
            "StartupNotify=false\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        with open(autostart_file, "w", encoding="utf-8") as f:
            f.write(content)
        os.chmod(autostart_file, 0o755)
    else:
        if os.path.isfile(autostart_file):
            os.remove(autostart_file)
