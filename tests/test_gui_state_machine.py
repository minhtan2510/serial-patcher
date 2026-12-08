"""
State machine & edge-case regression tests for UARTShieldApp.
"""

from unittest.mock import MagicMock, patch

import pytest

import app as app_mod


@pytest.fixture
def shield_app(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(app_mod, "load_user_config", lambda: {"dtr_role": "Reset", "rts_role": "Boot"})
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_args, **_kwargs: [])
    monkeypatch.setattr(app_mod, "UdevHotplugMonitor", MagicMock())
    w = app_mod.UARTShieldApp(start_minimized=False)
    w.show()
    qapp.processEvents()
    yield w
    w._force_quit = True
    w.close()


def test_state_no_device(shield_app):
    assert shield_app.lbl_pill.text() == "NO DEVICE"
    assert not shield_app.lbl_driver_pill.isVisible()
    assert not shield_app.switch._enabled
    assert not shield_app.btn_patch.isEnabled()
    assert not shield_app.btn_restore.isEnabled()
    assert not shield_app.btn_reset.isEnabled()
    assert shield_app.lbl_footer.text() == ""


def test_state_transitions_stock_inactive_active(shield_app, monkeypatch):
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0"])
    monkeypatch.setattr(app_mod, "get_port_metadata", lambda *_: ("cp210x", "CP2102N"))
    monkeypatch.setattr(app_mod, "check_port_lock", lambda *_: (None, None))

    # 1. SYSTEM DEFAULT (Stock)
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (False, False))
    shield_app.refresh_devices()
    assert shield_app.lbl_pill.text() == "SYSTEM DEFAULT"
    assert shield_app.lbl_driver_pill.text() == "CP210x"
    assert shield_app.lbl_driver_pill.isVisible()
    assert shield_app.btn_patch.text() == "Patch Driver"
    assert shield_app.btn_patch.isEnabled()
    assert not shield_app.btn_restore.isEnabled()
    assert not shield_app.switch._enabled

    # 2. PATCH INACTIVE
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (True, False))
    shield_app.refresh_devices()
    assert shield_app.lbl_pill.text() == "PATCH INACTIVE"
    assert not shield_app.switch.isChecked()
    assert shield_app.switch._enabled
    assert not shield_app.btn_patch.isEnabled()
    assert shield_app.btn_restore.isEnabled()

    # 3. PATCH ACTIVE
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (True, True))
    shield_app.refresh_devices()
    assert shield_app.lbl_pill.text() == "PATCH ACTIVE"
    assert shield_app.switch.isChecked()
    assert shield_app.switch._enabled
    assert shield_app.btn_restore.isEnabled()


def test_port_in_use_locks_patch_and_restore(shield_app, qapp, monkeypatch):
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0"])
    monkeypatch.setattr(app_mod, "get_port_metadata", lambda *_: ("ftdi_sio", "FT232R"))
    monkeypatch.setattr(app_mod, "check_port_lock", lambda *_: ("4120", "minicom"))
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (False, False))

    shield_app.refresh_devices()
    for w in list(shield_app._port_lock_workers):
        w.wait(1500)
    qapp.processEvents()

    assert shield_app.is_port_locked is True
    assert "minicom (PID 4120)" in shield_app.lbl_port_warning.text()
    assert shield_app.port_warning.isVisible()
    assert not shield_app.btn_patch.isEnabled()
    assert not shield_app.btn_restore.isEnabled()


def test_operating_blocks_controls_and_unplug_handled(shield_app, monkeypatch):
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0"])
    monkeypatch.setattr(app_mod, "get_port_metadata", lambda *_: ("cp210x", "CP2102N"))
    monkeypatch.setattr(app_mod, "check_port_lock", lambda *_: (None, None))
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (True, True))
    shield_app.refresh_devices()

    shield_app.set_operating(True, "Patching cp210x")
    assert shield_app.is_operating is True
    assert not shield_app.btn_scan.isEnabled()
    assert not shield_app.combo_ports.isEnabled()
    assert not shield_app.switch._enabled

    # Simulate USB unplugged while operating -> refresh_devices is deferred until finished
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: [])
    shield_app.refresh_devices()
    assert len(shield_app.devices) == 1

    # Command finishes -> refreshes to NO DEVICE cleanly
    shield_app._on_command_finished(True, "✓ Patching cp210x succeeded.")
    assert shield_app.is_operating is False
    assert shield_app.lbl_pill.text() == "NO DEVICE"


def test_patch_all_connected_batches_distinct_drivers(shield_app, monkeypatch):
    monkeypatch.setattr(app_mod, "list_serial_ports", lambda *_: ["ttyUSB0", "ttyUSB1", "ttyACM0"])
    meta = {
        "ttyUSB0": ("cp210x", "CP2102"),
        "ttyUSB1": ("cp210x", "CP2104"),
        "ttyACM0": ("cdc_acm", "STM32 VCP"),
    }
    monkeypatch.setattr(app_mod, "get_port_metadata", lambda p: meta[p])
    monkeypatch.setattr(app_mod, "check_port_lock", lambda *_: (None, None))
    monkeypatch.setattr(app_mod, "read_driver_shield_state", lambda *_: (False, False))
    shield_app.refresh_devices()

    called = []
    monkeypatch.setattr(shield_app, "_run_batch_commands", lambda cmds, label: called.append((cmds, label)))
    shield_app.patch_all_connected()

    assert len(called) == 1
    cmds, _ = called[0]
    assert [c[0] for c in cmds] == [["patch", "cp210x", "-y"], ["patch", "cdc_acm", "-y"]]
