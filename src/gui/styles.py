"""
Unified Light Mode palette, QSS stylesheets, and status badge helpers.
"""

COLOR_BG = "#f1f5f9"              # Slate 100 canvas contrast
COLOR_SURFACE = "#ffffff"         # Pure white card surface
COLOR_SURFACE_ALT = "#f8fafc"     # Subtle header surface
COLOR_SURFACE_HOVER = "#f1f5f9"   # Slate 100
COLOR_BORDER = "#e2e8f0"          # Slate 200
COLOR_BORDER_SUBTLE = "#f1f5f9"   # Slate 100
COLOR_CARD_BORDER = "#dce3ec"     # Crisp soft Slate border

COLOR_TEXT_PRIMARY = "#0f172a"    # Slate 900
COLOR_TEXT_MUTED = "#475569"      # Slate 600
COLOR_TEXT_DIM = "#64748b"        # Slate 500
COLOR_TEXT_FAINT = "#94a3b8"      # Slate 400

COLOR_EMERALD = "#065f46"         # Emerald 800
COLOR_EMERALD_BG = "#d1fae5"      # Emerald 100 (soft-tinted)
COLOR_EMERALD_BORDER = "#6ee7b7"  # Emerald 300

COLOR_AMBER = "#92400e"           # Amber 800
COLOR_AMBER_BG = "#fef3c7"        # Amber 100 (soft-tinted)
COLOR_AMBER_BORDER = "#fcd34d"    # Amber 300

COLOR_RED = "#dc2626"             # Red 600
COLOR_RED_BG = "#fef2f2"          # Red 50
COLOR_RED_BORDER = "#ef4444"      # Red 500

COLOR_BLUE_BTN = "#2563eb"        # Blue 600
COLOR_BLUE_HOVER = "#1d4ed8"      # Blue 700

STATUS_BOX_BASE = (
    "border-radius: 10px; padding: 9px 14px; font-size: 12.5px; "
    "font-weight: 700; letter-spacing: 0.3px;"
)

DRIVER_PILL_STYLE = (
    "background-color: #f8fafc; color: #64748b; border: 1px solid #e2e8f0; "
    "border-radius: 6px; padding: 3px 8px; font-size: 10.5px; font-weight: 500;"
)


def status_badge_palette(state: str) -> tuple[str, str, str]:
    """
    @brief Return soft-tinted (background, border, text) hex colors for a status badge.
    @param state One of 'active', 'inactive', 'stock', 'none', 'checking'.
    @return Tuple of (bg_hex, border_hex, text_hex).
    """
    if state == "active":
        return COLOR_EMERALD_BG, COLOR_EMERALD_BORDER, COLOR_EMERALD
    if state == "inactive":
        return COLOR_AMBER_BG, COLOR_AMBER_BORDER, COLOR_AMBER
    if state == "stock":
        return "#f1f5f9", COLOR_CARD_BORDER, "#1e293b"
    return "#f8fafc", COLOR_CARD_BORDER, "#334155"


def status_badge_style(state: str) -> str:
    """
    @brief Return QSS stylesheet for the soft-tinted status badge.
    @param state One of 'active', 'inactive', 'stock', 'none', 'checking'.
    @return QSS string.
    """
    bg, border, text = status_badge_palette(state)
    return (
        f"background-color: {bg}; color: {text}; "
        f"border: 1px solid {border}; {STATUS_BOX_BASE}"
    )


MAIN_WINDOW_STYLESHEET = """
    QWidget {
        background-color: #f1f5f9;
        color: #0f172a;
        font-family: 'SF Pro Display', 'Inter', 'Ubuntu', 'DejaVu Sans', sans-serif;
    }
    QWidget#main_window {
        background-color: transparent;
        border: none;
    }
    QFrame#window_frame {
        background-color: #f1f5f9;
        border: 1px solid #cbd5e1;
        border-radius: 12px;
    }
    QFrame#title_bar {
        background-color: #ffffff;
        border: none;
        border-bottom: 1px solid #e2e8f0;
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
    }
    QWidget#window_body {
        background-color: #f1f5f9;
        border: none;
        border-bottom-left-radius: 11px;
        border-bottom-right-radius: 11px;
    }
    QLabel#lbl_window_title {
        background: transparent;
        border: none;
        color: #0f172a;
        font-size: 12px;
        font-weight: 600;
        letter-spacing: 0.1px;
    }
    QPushButton#btn_win_close {
        background: transparent;
        border: none;
        border-radius: 6px;
        color: #475569;
    }
    QPushButton#btn_win_close:hover {
        background-color: #fee2e2;
        color: #dc2626;
    }
    QPushButton#btn_win_close:pressed {
        background-color: #fecaca;
        color: #b91c1c;
    }
    QFrame#control_card, QFrame#log_card {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-radius: 12px;
    }
    QLabel#lbl_switch {
        background: transparent;
        border: none;
        color: #334155;
        font-size: 11.5px;
        font-weight: 500;
    }
    QLabel#lbl_switch:disabled {
        color: #94a3b8;
    }
    QFrame#log_header {
        background-color: #f8fafc;
        border: none;
        border-bottom: 1px solid #e2e8f0;
        border-top-left-radius: 11px;
        border-top-right-radius: 11px;
    }
    QLabel#lbl_log_title {
        background: transparent;
        border: none;
        color: #475569;
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.6px;
    }
    QPushButton#btn_log_action {
        background: transparent;
        border: none;
        color: #475569;
        font-size: 11px;
        font-weight: 600;
        padding: 3px 8px;
        border-radius: 5px;
    }
    QPushButton#btn_log_action:hover {
        background-color: #e2e8f0;
        color: #0f172a;
    }
    QPushButton#btn_log_action:pressed {
        background-color: #cbd5e1;
        color: #0f172a;
    }
    QPushButton#btn_log_action:disabled {
        background: transparent;
        color: #cbd5e1;
    }
    QPushButton#btn_log_action[copied="true"],
    QPushButton#btn_log_action[copied="true"]:hover {
        background-color: #d1fae5;
        color: #065f46;
    }
    QComboBox {
        background-color: transparent;
        border: 1px solid transparent;
        outline: none;
        padding: 6px 12px;
        padding-right: 28px;
        font-size: 12.5px;
        font-weight: 400;
        color: #0f172a;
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
        background-color: transparent;
        color: #475569;
        border: 1px solid transparent;
        outline: none;
        padding: 0px;
        font-size: 15px;
        font-weight: 500;
    }
    QPushButton#btn_scan:hover {
        color: #0f172a;
    }
    QPushButton#btn_reset, QPushButton#btn_settings {
        background-color: transparent;
        color: #475569;
        border: 1px solid transparent;
        outline: none;
        padding: 4px 10px;
        font-size: 11.5px;
        font-weight: 500;
    }
    QPushButton#btn_reset:hover, QPushButton#btn_settings:hover {
        color: #0f172a;
    }
    QPushButton#btn_reset:disabled, QPushButton#btn_settings:disabled {
        color: #94a3b8;
    }
    QPushButton#btn_patch {
        background-color: transparent;
        color: #ffffff;
        border: 1px solid transparent;
        outline: none;
        padding: 8px 12px;
        font-size: 12px;
        font-weight: 600;
    }
    QPushButton#btn_patch[secondary="true"] {
        color: #0f172a;
    }
    QPushButton#btn_restore {
        background-color: transparent;
        color: #334155;
        border: 1px solid transparent;
        outline: none;
        padding: 8px 12px;
        font-size: 12px;
        font-weight: 500;
    }
    QPushButton#btn_restore:hover {
        color: #0f172a;
    }
    QPushButton#btn_patch:disabled, QPushButton#btn_restore:disabled {
        color: #94a3b8;
    }
    QTextEdit#txt_log {
        background-color: transparent;
        color: #0f172a;
        border: none;
        padding: 10px 14px;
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

DIALOG_BUTTONS_STYLESHEET = """
    QPushButton#btn_dialog_cancel {
        background-color: transparent;
        color: #334155;
        border: 1px solid transparent;
        outline: none;
        padding: 7px 14px;
        font-size: 12px;
        font-weight: bold;
    }
    QPushButton#btn_dialog_cancel:hover {
        color: #0f172a;
    }
    QPushButton#btn_dialog_confirm {
        background-color: transparent;
        color: #ffffff;
        border: none;
        outline: none;
        padding: 7px 16px;
        font-size: 12px;
        font-weight: bold;
    }
"""

PREFERENCES_DIALOG_STYLESHEET = """
    QFrame#preferences_card {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-radius: 12px;
    }
    QLabel#preferences_title {
        font-size: 15px;
        font-weight: 700;
        color: #0f172a;
        background-color: transparent;
    }
    QLabel#preferences_section_title {
        background: transparent;
        border: none;
        color: #475569;
        font-size: 10.5px;
        font-weight: 700;
        letter-spacing: 0.6px;
    }
    QFrame#preferences_divider {
        background-color: #e2e8f0;
        border: none;
        min-height: 1px;
        max-height: 1px;
    }
    QCheckBox {
        background-color: transparent;
        font-weight: normal;
        font-size: 12px;
        color: #0f172a;
    }
    QLabel {
        background-color: transparent;
        font-weight: normal;
        font-size: 12.5px;
        color: #334155;
    }
    QComboBox {
        background-color: transparent;
        border: 1px solid transparent;
        outline: none;
        padding: 5px 10px;
        padding-right: 28px;
        font-size: 12px;
        font-weight: normal;
        color: #0f172a;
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
""" + DIALOG_BUTTONS_STYLESHEET

CONFIRM_DIALOG_STYLESHEET = """
    QFrame#confirm_card {
        background-color: #ffffff;
        border: 1px solid #dce3ec;
        border-radius: 12px;
    }
    QLabel#confirm_title {
        font-size: 15px;
        font-weight: 700;
        color: #0f172a;
        background-color: transparent;
    }
    QLabel#confirm_message {
        font-size: 13px;
        color: #334155;
        background-color: transparent;
    }
""" + DIALOG_BUTTONS_STYLESHEET
