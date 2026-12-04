"""
Unified Light Mode palette, QSS stylesheets, and status badge helpers.
"""

COLOR_BG = "#f8fafc"              # Slate 50
COLOR_SURFACE = "#ffffff"         # Pure white
COLOR_SURFACE_ALT = "#f8fafc"     # Subtle header surface
COLOR_SURFACE_HOVER = "#f1f5f9"   # Slate 100
COLOR_BORDER = "#e2e8f0"          # Slate 200
COLOR_BORDER_SUBTLE = "#f1f5f9"   # Slate 100
COLOR_CARD_BORDER = "#cbd5e1"     # Slate 300

COLOR_TEXT_PRIMARY = "#0f172a"    # Slate 900
COLOR_TEXT_MUTED = "#475569"      # Slate 600
COLOR_TEXT_DIM = "#64748b"        # Slate 500
COLOR_TEXT_FAINT = "#94a3b8"      # Slate 400

COLOR_EMERALD = "#047857"         # Emerald 700
COLOR_EMERALD_BG = "#ecfdf5"      # Emerald 50 (soft-tinted)
COLOR_EMERALD_BORDER = "#a7f3d0"  # Emerald 200

COLOR_AMBER = "#b45309"           # Amber 700
COLOR_AMBER_BG = "#fffbeb"        # Amber 50 (soft-tinted)
COLOR_AMBER_BORDER = "#fde68a"    # Amber 200

COLOR_RED = "#dc2626"             # Red 600
COLOR_RED_BG = "#fef2f2"          # Red 50
COLOR_RED_BORDER = "#ef4444"      # Red 500

COLOR_BLUE_BTN = "#2563eb"        # Blue 600
COLOR_BLUE_HOVER = "#1d4ed8"      # Blue 700

STATUS_BOX_BASE = (
    "border-radius: 10px; padding: 7px 14px; font-size: 12.5px; "
    "font-weight: 700; letter-spacing: 0.3px;"
)

DRIVER_PILL_STYLE = (
    "background-color: #f8fafc; color: #64748b; border: 1px solid #e2e8f0; "
    "border-radius: 8px; padding: 5px 10px; font-size: 11.5px; font-weight: 500;"
)


def status_badge_style(state: str) -> str:
    """
    @brief Return QSS stylesheet for the soft-tinted status badge.
    @param state One of 'active', 'inactive', 'stock', 'none', 'checking'.
    @return QSS string.
    """
    if state == "active":
        return (
            f"background-color: {COLOR_EMERALD_BG}; color: {COLOR_EMERALD}; "
            f"border: 1px solid {COLOR_EMERALD_BORDER}; {STATUS_BOX_BASE}"
        )
    if state == "inactive":
        return (
            f"background-color: {COLOR_AMBER_BG}; color: {COLOR_AMBER}; "
            f"border: 1px solid {COLOR_AMBER_BORDER}; {STATUS_BOX_BASE}"
        )
    if state == "stock":
        return (
            f"background-color: #f1f5f9; color: #1e293b; "
            f"border: 1px solid {COLOR_CARD_BORDER}; {STATUS_BOX_BASE}"
        )
    return (
        f"background-color: #f8fafc; color: #334155; "
        f"border: 1px solid {COLOR_CARD_BORDER}; {STATUS_BOX_BASE}"
    )


MAIN_WINDOW_STYLESHEET = """
    QWidget {
        background-color: #f8fafc;
        color: #0f172a;
        font-family: 'SF Pro Display', 'Inter', 'Ubuntu', 'DejaVu Sans', sans-serif;
    }
    QWidget#main_window {
        background-color: transparent;
        border: none;
    }
    QFrame#window_frame {
        background-color: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
    }
    QFrame#title_bar {
        background-color: #f1f5f9;
        border: none;
        border-bottom: 1px solid #e2e8f0;
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
    }
    QWidget#window_body {
        background-color: #f8fafc;
        border: none;
        border-bottom-left-radius: 11px;
        border-bottom-right-radius: 11px;
    }
    QLabel#lbl_window_title {
        background: transparent;
        border: none;
        color: #1e293b;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton#btn_win_close {
        background: transparent;
        border: none;
        border-radius: 6px;
        color: #334155;
        font-size: 13px;
        font-weight: bold;
    }
    QPushButton#btn_win_close:hover {
        background-color: #fee2e2;
        color: #dc2626;
    }
    QFrame#control_card, QFrame#log_card {
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
    }
    QFrame#log_header {
        background-color: #f8fafc;
        border: none;
        border-bottom: 1px solid #cbd5e1;
        border-top-left-radius: 12px;
        border-top-right-radius: 12px;
    }
    QLabel#lbl_log_title {
        background: transparent;
        border: none;
        color: #334155;
        font-size: 11px;
        font-weight: 700;
        letter-spacing: 0.4px;
    }
    QPushButton#btn_log_action {
        background: transparent;
        border: none;
        color: #475569;
        font-size: 11px;
        font-weight: 600;
        padding: 2px 6px;
        border-radius: 4px;
    }
    QPushButton#btn_log_action:hover {
        background: transparent;
        color: #2563eb;
    }
    QPushButton#btn_log_action:pressed {
        background: transparent;
        color: #1d4ed8;
    }
    QPushButton#btn_log_action:disabled {
        background: transparent;
        color: #cbd5e1;
    }
    QPushButton#btn_log_action[copied="true"],
    QPushButton#btn_log_action[copied="true"]:hover {
        background: transparent;
        color: #047857;
    }
    QComboBox {
        background-color: #f8fafc;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 6px 12px;
        padding-right: 28px;
        font-size: 12.5px;
        font-weight: 400;
        color: #475569;
    }
    QComboBox:hover {
        border: 1px solid #3b82f6;
        background-color: #ffffff;
    }
    QComboBox::drop-down {
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 24px;
        border: none;
        border-top-right-radius: 8px;
        border-bottom-right-radius: 8px;
        background: transparent;
    }
    QComboBox QAbstractItemView {
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 4px;
        outline: 0px;
        selection-background-color: transparent;
    }
    QPushButton#btn_scan {
        background-color: #f8fafc;
        color: #475569;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 6px 12px;
        font-size: 12px;
        font-weight: 500;
    }
    QPushButton#btn_scan:hover {
        background-color: #f1f5f9;
        color: #0f172a;
        border: 1px solid #3b82f6;
    }
    QPushButton#btn_reset, QPushButton#btn_settings {
        background-color: #f8fafc;
        color: #64748b;
        border: 1px solid #e2e8f0;
        border-radius: 6px;
        padding: 2px 8px;
        font-size: 11px;
        font-weight: 500;
    }
    QPushButton#btn_reset:hover, QPushButton#btn_settings:hover {
        background-color: #f1f5f9;
        color: #334155;
        border: 1px solid #cbd5e1;
    }
    QPushButton#btn_reset:disabled, QPushButton#btn_settings:disabled {
        color: #cbd5e1;
        border: 1px solid #f1f5f9;
        background-color: transparent;
    }
    QPushButton#btn_patch {
        background-color: #2563eb;
        color: #ffffff;
        border: 1px solid #2563eb;
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton#btn_patch:hover {
        background-color: #1d4ed8;
        border-color: #1d4ed8;
    }
    QPushButton#btn_patch[secondary="true"] {
        background-color: #ffffff;
        color: #0f172a;
        border: 1px solid #cbd5e1;
    }
    QPushButton#btn_patch[secondary="true"]:hover {
        background-color: #f1f5f9;
        border: 1px solid #3b82f6;
    }
    QPushButton#btn_restore {
        background-color: #f8fafc;
        color: #475569;
        border: 1px solid #e2e8f0;
        border-radius: 8px;
        padding: 8px 12px;
        font-size: 12px;
        font-weight: 500;
    }
    QPushButton#btn_restore:hover {
        background-color: #f1f5f9;
        color: #0f172a;
        border: 1px solid #cbd5e1;
    }
    QPushButton#btn_patch:disabled, QPushButton#btn_restore:disabled {
        background-color: #f8fafc;
        color: #94a3b8;
        border: 1px solid #e2e8f0;
    }
    QTextEdit#txt_log {
        background-color: transparent;
        color: #0f172a;
        border: none;
        padding: 8px 12px;
        font-family: 'SF Mono', 'JetBrains Mono', 'Fira Code', 'DejaVu Sans Mono', monospace;
        font-size: 11.5px;
    }
    QScrollBar:vertical {
        border: none;
        background: transparent;
        width: 6px;
        margin: 4px 2px 4px 0px;
        border-radius: 3px;
    }
    QScrollBar::handle:vertical {
        background: #cbd5e1;
        min-height: 24px;
        border-radius: 3px;
    }
    QScrollBar::handle:vertical:hover {
        background: #94a3b8;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
        border: none;
        background: none;
    }
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
        background: none;
    }
"""

PREFERENCES_DIALOG_STYLESHEET = """
    QDialog {
        background-color: #f8fafc;
    }
    QGroupBox {
        font-weight: bold;
        font-size: 12px;
        color: #0f172a;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        margin-top: 8px;
        padding-top: 14px;
        background-color: #ffffff;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 10px;
        padding: 0 4px;
        color: #0f172a;
    }
    QCheckBox, QGroupBox QCheckBox {
        background-color: transparent;
        font-weight: normal;
        font-size: 12px;
        color: #0f172a;
    }
    QLabel, QGroupBox QLabel {
        background-color: transparent;
        font-weight: normal;
        color: #0f172a;
    }
    QComboBox, QGroupBox QComboBox {
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 5px 10px;
        padding-right: 28px;
        font-size: 12px;
        font-weight: normal;
        color: #0f172a;
    }
    QComboBox:hover {
        border: 1px solid #3b82f6;
    }
    QComboBox::drop-down {
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 24px;
        border: none;
        border-top-right-radius: 8px;
        border-bottom-right-radius: 8px;
        background: transparent;
    }
    QComboBox QAbstractItemView {
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 4px;
        outline: 0px;
        selection-background-color: transparent;
    }
"""

CONFIRM_DIALOG_STYLESHEET = """
    QFrame#confirm_card {
        background-color: #ffffff;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
    }
    QLabel#confirm_title {
        font-size: 15px;
        font-weight: bold;
        color: #0f172a;
        background-color: transparent;
    }
    QLabel#confirm_message {
        font-size: 13px;
        color: #334155;
        background-color: transparent;
    }
    QPushButton#btn_dialog_cancel {
        background-color: #ffffff;
        color: #334155;
        border: 1px solid #cbd5e1;
        border-radius: 8px;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton#btn_dialog_cancel:hover {
        background-color: #f8fafc;
        border: 1px solid #94a3b8;
        color: #0f172a;
    }
    QPushButton#btn_dialog_cancel:focus {
        border: 1px solid #3b82f6;
    }
    QPushButton#btn_dialog_confirm {
        background-color: #2563eb;
        color: #ffffff;
        border: none;
        border-radius: 8px;
        padding: 7px 16px;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton#btn_dialog_confirm:hover {
        background-color: #1d4ed8;
    }
    QPushButton#btn_dialog_confirm:pressed {
        background-color: #1e40af;
    }
    QPushButton#btn_dialog_confirm:focus {
        background-color: #1d4ed8;
    }
"""
