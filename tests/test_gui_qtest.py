"""
QTest interaction regression tests simulating real mouse clicks and keyboard shortcuts.
"""

from unittest.mock import MagicMock

import pytest
from PyQt6.QtCore import QPoint, Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QDialog

import app as app_mod
import widgets


@pytest.fixture
def active_app(qapp, monkeypatch):
    monkeypatch.setattr(app_mod, "load_user_config", lambda: {"dtr_role": "Reset", "rts_role": "Boot"})
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0"])
    monkeypatch.setattr(app_mod, "get_port_metadata", lambda *_: ("cp210x", "CP2102N"))
    monkeypatch.setattr(app_mod, "check_port_lock", lambda *_: (None, None))
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (True, True))
    monkeypatch.setattr(app_mod, "UdevHotplugMonitor", MagicMock())

    w = app_mod.UARTShieldApp(start_minimized=False)
    w.show()
    qapp.processEvents()
    yield w
    w._force_quit = True
    w.close()


def test_qtest_log_copy_and_clear(active_app, qapp):
    active_app.log("[INFO] Hello v2.0")
    assert "Hello v2.0" in active_app.txt_log.toPlainText()

    QTest.mouseClick(active_app.btn_copy_log, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert "Hello v2.0" in QApplication.clipboard().text()
    assert "copied" in active_app.lbl_footer.text().lower()

    QTest.mouseClick(active_app.btn_clear, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert active_app.txt_log.toPlainText().strip() == ""

    # Step badges [OK] must align to the exact same right-edge pixel X
    from PyQt6.QtGui import QTextCursor
    active_app.log("  [1/3] Unloading patched driver from RAM... [OK]")
    active_app.log("  [2/3] Removing override from updates/ & updating depmod... [OK]")
    qapp.processEvents()
    doc = active_app.txt_log.document()
    c0 = QTextCursor(doc.findBlockByNumber(0))
    c0.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    c1 = QTextCursor(doc.findBlockByNumber(1))
    c1.movePosition(QTextCursor.MoveOperation.EndOfBlock)
    assert active_app.txt_log.cursorRect(c0).x() == active_app.txt_log.cursorRect(c1).x()


def test_qtest_switch_mouse_click_and_space_shortcut(active_app, qapp, monkeypatch):
    import builtins

    toggled_calls = []
    monkeypatch.setattr(active_app, "_run_core_command", lambda args, label: toggled_calls.append((args, label)))
    monkeypatch.setattr(app_mod.os.path, "isfile", lambda p: True)

    real_open = builtins.open
    target_path = "/sys/module/cp210x/parameters/disable_dtr_rts"

    def fake_open_denied(path, mode="r", *args, **kwargs):
        if path == target_path and "w" in mode:
            raise PermissionError("mocked read-only sysfs")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open_denied)

    QTest.mouseClick(active_app.switch, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert toggled_calls[-1][0] == ["toggle", "cp210x", "0"]

    QTest.keyClick(active_app, Qt.Key.Key_Space)
    qapp.processEvents()
    assert toggled_calls[-1][0] == ["toggle", "cp210x", "1"]


def test_qtest_switch_direct_sysfs_write_and_pkexec_fallback(active_app, qapp, tmp_path, monkeypatch):
    import builtins

    toggled_calls = []
    monkeypatch.setattr(active_app, "_run_core_command", lambda args, label: toggled_calls.append((args, label)))
    monkeypatch.setattr(app_mod.os.path, "isfile", lambda p: True)

    fake_param = tmp_path / "disable_dtr_rts"
    real_open = builtins.open
    target_path = "/sys/module/cp210x/parameters/disable_dtr_rts"

    def fake_open_ok(path, mode="r", *args, **kwargs):
        if path == target_path and "w" in mode:
            return real_open(fake_param, mode, *args, **kwargs)
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open_ok)
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (True, False))

    QTest.mouseClick(active_app.switch, Qt.MouseButton.LeftButton)
    qapp.processEvents()

    assert toggled_calls == []
    assert fake_param.read_text(encoding="utf-8") == "N"
    assert "[OK] cp210x: PATCH INACTIVE" in active_app.txt_log.toPlainText()
    assert active_app.lbl_pill.text() == "PATCH INACTIVE"

    def fake_open_denied(path, mode="r", *args, **kwargs):
        if path == target_path and "w" in mode:
            raise PermissionError("mocked EACCES")
        return real_open(path, mode, *args, **kwargs)

    monkeypatch.setattr(builtins, "open", fake_open_denied)
    QTest.mouseClick(active_app.switch, Qt.MouseButton.LeftButton)
    qapp.processEvents()

    assert toggled_calls == [(["toggle", "cp210x", "1"], "cp210x: PATCH ACTIVE")]


def test_qtest_scan_and_reset_buttons(active_app, qapp, monkeypatch):
    # Clicking Scan picks up newly connected ttyUSB1
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0", "ttyUSB1"])
    QTest.mouseClick(active_app.btn_scan, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert len(active_app.devices) == 2

    # Clicking Reset Device launches ResetWorker with active port & pin config
    fake_worker = MagicMock()
    worker_cls = MagicMock(return_value=fake_worker)
    monkeypatch.setattr(app_mod, "ResetWorker", worker_cls)
    monkeypatch.setattr(app_mod.os.path, "exists", lambda p: True)

    QTest.mouseClick(active_app.btn_reset, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert worker_cls.called
    assert fake_worker.start.called
    active_app.set_operating(False)


def test_qtest_preferences_dialog_pin_inversion_and_save(qapp, tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.json"
    monkeypatch.setattr(widgets, "save_user_config", lambda cfg: True)

    dlg = widgets.PreferencesDialog(config={"dtr_role": "Reset", "rts_role": "Boot"})
    dlg.show()
    qapp.processEvents()

    # Change DTR to Boot (index 1) -> RTS auto-inverts to Reset (index 1)
    dlg.cmb_dtr.setCurrentIndex(1)
    qapp.processEvents()
    assert dlg.cmb_rts.currentIndex() == 1

    QTest.mouseClick(dlg.btn_save, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert dlg.saved is True
    assert dlg.config == {
        "dtr_role": "Boot",
        "rts_role": "Reset",
        "port_filters": {"usb": True, "acm": False, "serial": False},
    }


def test_qtest_confirm_dialog_interactions(qapp, active_app):
    dlg_accept = widgets.ConfirmDialog(
        parent=active_app,
        title="Install Patch",
        message="Download, patch, and install DTR/RTS shield for <b>cp210x</b> (/dev/ttyUSB0)?",
        confirm_text="Patch",
        default_confirm=True,
    )
    assert dlg_accept.btn_confirm.text() == "Patch"
    assert dlg_accept.btn_cancel.text() == "Cancel"
    assert dlg_accept.btn_confirm.isDefault() is True
    assert dlg_accept._overlay is not None

    dlg_accept.show()
    qapp.processEvents()
    assert dlg_accept._overlay.size() == active_app.rect().size()
    assert dlg_accept._overlay.isVisible() is True

    QTest.mouseClick(dlg_accept.btn_confirm, Qt.MouseButton.LeftButton)
    qapp.processEvents()
    assert dlg_accept.result() == QDialog.DialogCode.Accepted
    assert dlg_accept._overlay is None

    # Clicking backdrop outside card rejects
    dlg_backdrop = widgets.ConfirmDialog(
        parent=active_app,
        title="Restore Original Driver",
        message="Remove patched override?",
        confirm_text="Restore",
        default_confirm=False,
    )
    assert dlg_backdrop.btn_cancel.isDefault() is True
    overlay = dlg_backdrop._overlay
    dlg_backdrop.show()
    qapp.processEvents()
    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    qapp.processEvents()
    assert dlg_backdrop.result() == QDialog.DialogCode.Rejected
    assert dlg_backdrop._overlay is None

    # Pressing Escape rejects
    dlg_esc = widgets.ConfirmDialog(parent=active_app, title="Test", message="Body")
    dlg_esc.show()
    qapp.processEvents()
    QTest.keyClick(dlg_esc, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert dlg_esc.result() == QDialog.DialogCode.Rejected


def test_qtest_patch_and_restore_use_confirm_dialog(active_app, monkeypatch):
    calls = []
    monkeypatch.setattr(app_mod.ConfirmDialog, "ask", staticmethod(lambda *a, **kw: calls.append(kw) or False))
    ran = []
    monkeypatch.setattr(active_app, "_run_core_command", lambda *a, **kw: ran.append(a))

    active_app.patch_driver(force=False)
    active_app.patch_driver(force=True)
    active_app.restore_driver()

    assert [c["confirm_text"] for c in calls] == ["Patch", "Rebuild", "Restore"]
    assert [c["default_confirm"] for c in calls] == [True, True, False]
    assert ran == []


def test_qtest_window_fixed_size_and_no_maximize(active_app):
    assert active_app.size().width() == 580
    assert active_app.size().height() == 540
    assert active_app.minimumSize() == active_app.maximumSize()
    assert bool(active_app.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert active_app.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) is True
    assert active_app.window_frame.objectName() == "window_frame"
    assert not hasattr(active_app.title_bar, "btn_min")
    assert active_app.title_bar.btn_close.isVisibleTo(active_app)
    assert not bool(active_app.windowFlags() & Qt.WindowType.WindowMaximizeButtonHint)


def test_qtest_preferences_port_filter_checkboxes(active_app, monkeypatch):
    monkeypatch.setattr(widgets, "save_user_config", lambda *_: True)

    dlg = widgets.PreferencesDialog(parent=active_app, config=active_app.config)
    dlg.show()
    assert dlg.width() >= 490
    assert dlg.height() >= dlg.sizeHint().height()
    assert dlg.chk_filter_usb.isChecked() is True
    assert dlg.chk_filter_acm.isChecked() is False
    assert dlg.chk_filter_serial.isChecked() is False
    # Sole remaining checked filter is disabled to signal it cannot be unchecked
    assert dlg.chk_filter_usb.isEnabled() is False
    assert dlg.chk_filter_acm.isEnabled() is True
    assert dlg.chk_filter_serial.isEnabled() is True

    # Cannot uncheck the last remaining checked filter
    dlg.chk_filter_usb.setChecked(False)
    assert dlg.chk_filter_usb.isChecked() is True
    assert dlg.chk_filter_usb.isEnabled() is False

    # Enable ACM, then all filters become enabled and USB can be unchecked while ACM locks
    dlg.chk_filter_acm.setChecked(True)
    assert dlg.chk_filter_usb.isEnabled() is True
    assert dlg.chk_filter_acm.isEnabled() is True
    dlg.chk_filter_usb.setChecked(False)
    assert dlg.chk_filter_usb.isChecked() is False
    assert dlg.chk_filter_acm.isChecked() is True
    assert dlg.chk_filter_acm.isEnabled() is False
    assert dlg.chk_filter_usb.isEnabled() is True

    dlg.chk_filter_serial.setChecked(True)
    assert dlg.chk_filter_acm.isEnabled() is True
    dlg._save_and_accept()
    assert dlg.saved is True
    assert dlg.config["port_filters"] == {"usb": False, "acm": True, "serial": True}


def test_qtest_open_preferences_save_refreshes_devices(active_app, monkeypatch):
    monkeypatch.setattr(widgets, "save_user_config", lambda *_: True)

    def fake_exec(self):
        self.chk_filter_acm.setChecked(True)
        self._save_and_accept()
        return QDialog.DialogCode.Accepted

    monkeypatch.setattr(app_mod.PreferencesDialog, "exec", fake_exec)
    refreshed = []
    orig_refresh = active_app.refresh_devices
    monkeypatch.setattr(active_app, "refresh_devices", lambda: refreshed.append(True) or orig_refresh())

    active_app.open_preferences()
    assert refreshed == [True]
    assert active_app.config["port_filters"]["acm"] is True


def test_qtest_preferences_dialog_frameless_overlay_and_dismiss(qapp, active_app):
    dlg_backdrop = widgets.PreferencesDialog(parent=active_app, config=active_app.config)
    assert bool(dlg_backdrop.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert dlg_backdrop.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) is True
    assert dlg_backdrop.card.objectName() == "preferences_card"
    assert dlg_backdrop.btn_cancel.objectName() == "btn_dialog_cancel"
    assert dlg_backdrop.btn_save.objectName() == "btn_dialog_confirm"
    assert dlg_backdrop._overlay is not None

    overlay = dlg_backdrop._overlay
    dlg_backdrop.show()
    qapp.processEvents()
    assert overlay.size() == active_app.rect().size()
    assert overlay.isVisible() is True

    QTest.mouseClick(overlay, Qt.MouseButton.LeftButton, pos=QPoint(4, 4))
    qapp.processEvents()
    assert dlg_backdrop.result() == QDialog.DialogCode.Rejected
    assert dlg_backdrop._overlay is None

    dlg_esc = widgets.PreferencesDialog(parent=active_app, config=active_app.config)
    dlg_esc.show()
    qapp.processEvents()
    QTest.keyClick(dlg_esc, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert dlg_esc.result() == QDialog.DialogCode.Rejected
    assert dlg_esc._overlay is None


def test_qtest_ui_icons_removed_and_log_action_states(active_app):
    assert active_app.btn_scan.text() == ""
    assert active_app.btn_scan._icon_kind == "refresh"
    assert active_app.btn_reset._icon_kind == "reset"
    assert active_app.btn_settings._icon_kind == "settings"
    assert active_app.btn_settings.text() == "Settings"
    assert active_app.lbl_port_warning.text() == "Port in use"
    assert isinstance(active_app.lbl_driver_pill, widgets.DriverPill)
    assert isinstance(active_app.icon_port_warning, widgets.WarningIcon)
    assert not hasattr(active_app.title_bar, "icon_shield")
    assert isinstance(active_app.title_bar.btn_close, widgets._TitleCloseButton)

    # Clear existing startup logs to test empty state
    active_app._clear_log()
    assert active_app.txt_log.toPlainText().strip() == ""
    assert active_app.btn_copy_log.isEnabled() is False
    assert active_app.btn_clear.isEnabled() is False
    assert active_app.btn_copy_log.text() == "Copy"

    # Appending log enables both Copy and Clear
    active_app.log("[INFO] Test line")
    assert active_app.btn_copy_log.isEnabled() is True
    assert active_app.btn_clear.isEnabled() is True

    # Clicking Copy switches label to Copied and arms reset timer
    active_app.btn_copy_log.click()
    assert active_app.btn_copy_log.text() == "Copied"
    assert active_app.btn_copy_log.property("copied") == "true"
    assert active_app._copy_feedback_timer.isActive() is True

    # Reset restores Copy label
    active_app._reset_copy_button()
    assert active_app.btn_copy_log.text() == "Copy"
    assert active_app.btn_copy_log.property("copied") == "false"

    # Clicking Clear disables both buttons again
    active_app.btn_clear.click()
    assert active_app.btn_copy_log.isEnabled() is False
    assert active_app.btn_clear.isEnabled() is False


def test_qtest_tray_menu_labels_and_quick_actions(active_app, monkeypatch):
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "show", lambda self: None)
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "setIcon", lambda self, icon: None)

    active_app._setup_tray()
    assert active_app.tray is not None
    assert active_app.tray_act_toggle.text() == "Block Reset Pin"
    assert active_app.tray_switch_action.isVisible() is False
    assert active_app.tray_act_device.icon().isNull()
    assert not active_app.tray_act_status.icon().isNull()

    # Single device: Switch Port remains hidden, labels use PATCH ACTIVE / INACTIVE / SYSTEM DEFAULT without emoji
    active_app.devices = [{"port": "/dev/ttyUSB0", "driver": "cp210x", "desc": "CP2102"}]
    active_app.combo_ports.blockSignals(True)
    active_app.combo_ports.clear()
    active_app.combo_ports.addItem("/dev/ttyUSB0 (cp210x) — CP2102")
    active_app.combo_ports.setCurrentIndex(0)
    active_app.combo_ports.blockSignals(False)

    active_app.current_param_exists = True
    active_app.current_protected = True
    active_app._update_tray()
    assert active_app.tray_act_device.text() == "/dev/ttyUSB0"
    assert active_app.tray_act_device.icon().isNull()
    assert active_app.tray_act_status.isVisible() is True
    assert active_app.tray_act_status.text() == "CP210x · PATCH ACTIVE"
    assert not active_app.tray_act_status.icon().isNull()
    assert "(CP210x) · PATCH ACTIVE" in active_app.tray.toolTip()
    assert active_app.tray_switch_action.isVisible() is False

    active_app.current_protected = False
    active_app._update_tray()
    assert active_app.tray_act_device.text() == "/dev/ttyUSB0"
    assert active_app.tray_act_status.text() == "CP210x · PATCH INACTIVE"
    assert not active_app.tray_act_status.icon().isNull()
    assert "(CP210x) · PATCH INACTIVE" in active_app.tray.toolTip()

    active_app.current_param_exists = False
    active_app._update_tray()
    assert active_app.tray_act_device.text() == "/dev/ttyUSB0"
    assert active_app.tray_act_status.text() == "CP210x · SYSTEM DEFAULT"
    assert not active_app.tray_act_status.icon().isNull()
    assert "(CP210x) · SYSTEM DEFAULT" in active_app.tray.toolTip()
    assert active_app.tray_switch_separator.isVisible() is False

    # Verify Switch Port and its separator sit above the status line, and Trigger Reset is separated
    menu_actions = active_app.tray_menu.actions()
    assert menu_actions.index(active_app.tray_switch_action) < menu_actions.index(active_app.tray_switch_separator)
    assert menu_actions.index(active_app.tray_switch_separator) < menu_actions.index(active_app.tray_act_device)
    toggle_idx = menu_actions.index(active_app.tray_act_toggle)
    reset_idx = menu_actions.index(active_app.tray_act_reset)
    assert reset_idx == toggle_idx + 2
    assert menu_actions[toggle_idx + 1].isSeparator() is True

    # Multiple devices: Switch Port submenu + separator appear with per-port status and switch combo_ports index
    monkeypatch.setattr(
        app_mod,
        "read_driver_shield_state",
        lambda drv: (True, True) if drv == "cp210x" else (False, False),
    )
    active_app.devices = [
        {"port": "/dev/ttyUSB0", "driver": "cp210x", "desc": "CP2102"},
        {"port": "/dev/ttyACM0", "driver": "cdc_acm", "desc": "STM32"},
    ]
    active_app.combo_ports.blockSignals(True)
    active_app.combo_ports.clear()
    active_app.combo_ports.addItem("/dev/ttyUSB0 (cp210x) — CP2102")
    active_app.combo_ports.addItem("/dev/ttyACM0 (cdc_acm) — STM32")
    active_app.combo_ports.setCurrentIndex(0)
    active_app.combo_ports.blockSignals(False)
    active_app._update_tray()

    assert active_app.tray_switch_action.isVisible() is True
    assert active_app.tray_switch_separator.isVisible() is True
    switch_actions = active_app.tray_switch_menu.actions()
    assert [a.text() for a in switch_actions] == [
        "/dev/ttyUSB0 (CP210x) · PATCH ACTIVE",
        "/dev/ttyACM0 (CDC_ACM) · SYSTEM DEFAULT",
    ]
    assert switch_actions[0].isChecked() is True
    assert switch_actions[1].isChecked() is False

    switch_actions[1].trigger()
    assert active_app.combo_ports.currentIndex() == 1

    # No device connected: device line has no icon and status line is hidden
    active_app.devices = []
    active_app._update_tray()
    assert active_app.tray_act_device.text() == "No Device Connected"
    assert active_app.tray_act_device.icon().isNull()
    assert active_app.tray_act_status.isVisible() is False
    assert active_app.tray_act_status.icon().isNull()
    assert active_app.tray_act_toggle.isEnabled() is False
    assert active_app.tray_act_reset.isEnabled() is False


def test_qtest_smooth_button_and_combobox_antialiased_hover(active_app, qapp):
    for btn in (
        active_app.btn_scan,
        active_app.btn_patch,
        active_app.btn_restore,
        active_app.btn_reset,
        active_app.btn_settings,
    ):
        assert isinstance(btn, widgets.SmoothButton)

    # Normal vs hovered btn_scan (unified Slate hover)
    _, _, normal_border, normal_w = active_app.btn_scan._resolve_surface_style()
    assert normal_border.name().lower() == "#cbd5e1"
    assert normal_w == 1.0

    active_app.btn_scan._hovered = True
    active_app.btn_scan.update()
    qapp.processEvents()
    _, hover_fill, hover_border, hover_w = active_app.btn_scan._resolve_surface_style()
    assert hover_fill.name().lower() == "#f1f5f9"
    assert hover_border.name().lower() == "#94a3b8"
    assert hover_w == 1.0

    scan_img = active_app.btn_scan.grab().toImage()
    assert not scan_img.isNull()
    scan_mid_x = scan_img.width() // 2
    scan_border_px = scan_img.pixelColor(scan_mid_x, 1)
    assert abs(scan_border_px.blue() - scan_border_px.red()) < 40

    # Secondary btn_patch hover vs btn_restore hover (both unified Slate)
    active_app.btn_patch.setEnabled(True)
    active_app.btn_patch.setProperty("secondary", "true")
    active_app.btn_patch._hovered = True
    _, patch_fill, patch_border, patch_w = active_app.btn_patch._resolve_surface_style()
    assert patch_fill.name().lower() == "#f1f5f9"
    assert patch_border.name().lower() == "#94a3b8"
    assert patch_w == 1.0

    active_app.btn_restore.setEnabled(False)
    _, restore_dis_fill, restore_dis_border, _ = active_app.btn_restore._resolve_surface_style()
    assert restore_dis_fill.name().lower() == "#f8fafc"
    assert restore_dis_border.name().lower() == "#e2e8f0"

    active_app.btn_restore.setEnabled(True)
    active_app.btn_restore._hovered = False
    _, restore_norm_fill, restore_norm_border, _ = active_app.btn_restore._resolve_surface_style()
    assert restore_norm_fill.name().lower() == "#ffffff"
    assert restore_norm_border.name().lower() == "#cbd5e1"

    active_app.btn_restore._hovered = True
    _, _, restore_border, restore_w = active_app.btn_restore._resolve_surface_style()
    assert restore_border.name().lower() == "#cbd5e1"
    assert restore_w == 1.0

    # Uniform row heights across main controls and footer buttons
    assert active_app.combo_ports.height() == 34
    assert active_app.btn_scan.height() == 34
    assert active_app.btn_patch.height() == 34
    assert active_app.btn_restore.height() == 34
    assert active_app.btn_reset.height() == 28
    assert active_app.btn_settings.height() == 28

    # PortComboBox normal and hovered rendering (neutral Slate border & #f1f5f9 hover fill)
    normal_cmb_img = active_app.combo_ports.grab().toImage()
    assert not normal_cmb_img.isNull()
    active_app.combo_ports._hovered = True
    active_app.combo_ports.update()
    qapp.processEvents()
    hover_cmb_img = active_app.combo_ports.grab().toImage()
    assert not hover_cmb_img.isNull()
    assert hover_cmb_img != normal_cmb_img
    cmb_mid_x = hover_cmb_img.width() // 2
    cmb_border_px = hover_cmb_img.pixelColor(cmb_mid_x, 1)
    assert abs(cmb_border_px.blue() - cmb_border_px.red()) < 40

    # Dialog buttons use SmoothButton and Slate focus/hover on Cancel
    pref_dlg = widgets.PreferencesDialog(parent=active_app, config=active_app.config)
    assert isinstance(pref_dlg.btn_cancel, widgets.SmoothButton)
    assert isinstance(pref_dlg.btn_save, widgets.SmoothButton)
    pref_dlg.close()

    confirm_dlg = widgets.ConfirmDialog(
        parent=active_app, title="Test", message="Body", default_confirm=False
    )
    assert isinstance(confirm_dlg.btn_cancel, widgets.SmoothButton)
    assert isinstance(confirm_dlg.btn_confirm, widgets.SmoothButton)
    confirm_dlg.show()
    qapp.processEvents()
    _, _, cancel_border, cancel_w = confirm_dlg.btn_cancel._resolve_surface_style()
    assert cancel_border.name().lower() == "#94a3b8"
    assert cancel_w == 1.0
    confirm_dlg.close()


def test_qtest_tray_reset_finished_does_not_call_show_message(active_app, monkeypatch):
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "show", lambda self: None)
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "setIcon", lambda self, icon: None)

    active_app._setup_tray()
    assert active_app.tray is not None

    show_message_calls = []
    monkeypatch.setattr(
        active_app.tray,
        "showMessage",
        lambda *args, **kwargs: show_message_calls.append((args, kwargs)),
    )

    active_app.hide()
    assert active_app.isVisible() is False

    active_app._on_reset_finished(True, "Hardware reset /dev/ttyUSB0 OK")
    active_app._on_reset_finished(False, "Hardware reset failed: Permission denied")

    assert show_message_calls == []
    assert active_app.is_operating is False
    assert active_app._tray_last_state == "active"
    assert active_app.tray_act_reset.isEnabled() is True


def test_qtest_log_step_ok_alignment_constant_across_scrollbar(active_app, qapp):
    from PyQt6.QtGui import QTextCursor

    active_app.show()
    active_app.txt_log.clear()
    qapp.processEvents()

    for _ in range(3):
        for line in (
            "\n[RUN] Patch cp210x",
            "  [1/4] Prepare source (cp210x.c)          [OK]",
            "  [2/4] Apply DTR/RTS patch                [OK]",
            "  [3/4] Compile module (cp210x.ko)         [OK]",
            "  [4/4] Install & load module              [OK]",
            "[OK] cp210x patched (PATCH ACTIVE)",
        ):
            active_app.log(line)
            qapp.processEvents()

    assert active_app.txt_log.verticalScrollBar().isVisible() is True

    tab_positions = []
    badge_xs = []
    block = active_app.txt_log.document().begin()
    while block.isValid():
        text = block.text()
        if "\t" in text and "[OK]" in text:
            tabs = [t.position for t in block.blockFormat().tabPositions()]
            assert len(tabs) == 1
            tab_positions.append(tabs[0])
            cursor = QTextCursor(block)
            cursor.setPosition(block.position() + text.index("[OK]"))
            badge_xs.append(active_app.txt_log.cursorRect(cursor).x())
        block = block.next()

    assert len(badge_xs) == 12
    assert len(set(tab_positions)) == 1
    assert len(set(badge_xs)) == 1


def test_qtest_status_pill_thin_border_and_state_palette(active_app, qapp):
    pill = active_app.lbl_pill
    assert isinstance(pill, widgets.StatusPill)
    assert widgets.StatusPill.BORDER_WIDTH == 0.75
    assert pill._border_color.name().lower() == "#6ee7b7"

    pill.set_state("inactive")
    qapp.processEvents()
    assert pill._border_color.name().lower() == "#fcd34d"

    pixmap = pill.grab()
    assert not pixmap.isNull()


def test_qtest_stale_port_lock_result_ignored(active_app):
    current_req = active_app._port_lock_req_id
    active_app._on_port_lock_result(current_req - 1, "/dev/ttyUSB0", "9999", "minicom")
    assert active_app.is_port_locked is False

    active_app._on_port_lock_result(current_req, "/dev/ttyUSB1", "9999", "minicom")
    assert active_app.is_port_locked is False

    active_app._on_port_lock_result(current_req, "/dev/ttyUSB0", "9999", "minicom")
    assert active_app.is_port_locked is True
    assert "minicom (PID 9999)" in active_app.lbl_port_warning.text()


def test_qtest_tray_snapshot_deduplication(active_app, monkeypatch):
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "show", lambda self: None)
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "setIcon", lambda self, icon: None)

    active_app.devices = [
        {"port": "/dev/ttyUSB0", "driver": "cp210x", "desc": "CP2102N"},
        {"port": "/dev/ttyACM0", "driver": "cdc_acm", "desc": "STM32"},
    ]
    active_app.combo_ports.blockSignals(True)
    active_app.combo_ports.clear()
    active_app.combo_ports.addItems(["/dev/ttyUSB0", "/dev/ttyACM0"])
    active_app.combo_ports.setCurrentIndex(0)
    active_app.combo_ports.blockSignals(False)

    active_app._setup_tray()
    assert active_app.tray is not None

    tooltip_calls = []
    menu_clear_calls = []
    orig_set_tooltip = active_app.tray.setToolTip
    orig_clear = active_app.tray_switch_menu.clear

    monkeypatch.setattr(
        active_app.tray,
        "setToolTip",
        lambda tip: (tooltip_calls.append(tip), orig_set_tooltip(tip)),
    )
    monkeypatch.setattr(
        active_app.tray_switch_menu,
        "clear",
        lambda: (menu_clear_calls.append(1), orig_clear()),
    )

    # First call with unchanged state after _setup_tray must skip redundant DBus/menu rebuilds
    active_app._update_tray()
    assert tooltip_calls == []
    assert menu_clear_calls == []

    # Changing device state must trigger exactly one tray + submenu update, not two
    active_app.current_protected = False
    active_app._update_tray()
    active_app._update_tray()
    assert len(tooltip_calls) == 1
    assert len(menu_clear_calls) == 0

    # Changing selected port must trigger exactly one submenu rebuild
    active_app.combo_ports.setCurrentIndex(1)
    active_app._update_tray()
    active_app._update_tray()
    assert len(tooltip_calls) == 2
    assert len(menu_clear_calls) == 1


def test_qtest_vector_widgets_and_toggle_render(active_app, qapp):
    for widget in (
        active_app.title_bar,
        active_app.btn_scan,
        active_app.btn_reset,
        active_app.btn_settings,
        active_app.lbl_driver_pill,
        active_app.lbl_switch,
        active_app.switch,
        active_app.icon_port_warning,
    ):
        pix = widget.grab()
        assert not pix.isNull()

    # Companion switch label stays synchronized with switch enabled state
    assert active_app.lbl_switch.text() == "Block Reset Pin"
    assert active_app.lbl_switch.isEnabled() == active_app.switch._enabled
    active_app._set_stock_state("cp210x")
    assert active_app.switch._enabled is False
    assert active_app.lbl_switch.isEnabled() is False

    # Hover close button triggers red icon tint without error
    active_app.title_bar.btn_close._hovered = True
    active_app.title_bar.btn_close.update()

    # Footer progress bar & spinner run together in operating state
    assert not active_app.footer_progress.isVisible()
    assert active_app.footer_progress.width() == 220
    assert active_app.footer_progress.height() == 5
    active_app.set_operating(True, "Patch cp210x")
    qapp.processEvents()
    assert active_app.footer_progress.isVisible()
    assert active_app.spinner_timer.isActive() is True
    assert active_app.lbl_footer.text().startswith("⠋  Patch cp210x")
    assert "#1e293b" in active_app.lbl_footer.styleSheet()
    assert not active_app.footer_progress.grab().isNull()

    active_app.footer_progress.set_progress(0.5, animated=False)
    active_app.footer_progress._shimmer_phase = 0.5
    qapp.processEvents()
    assert active_app.footer_progress._indeterminate is False
    assert active_app.footer_progress.progress == pytest.approx(0.5)
    assert not active_app.footer_progress.grab().isNull()

    active_app.set_operating(False, "Patch cp210x Succeed")
    qapp.processEvents()
    assert active_app.spinner_timer.isActive() is False
    assert not active_app.footer_progress.isVisible()
    qapp.processEvents()
    assert not active_app.title_bar.btn_close.grab().isNull()
