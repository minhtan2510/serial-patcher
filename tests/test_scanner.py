"""
Unit tests for sysfs/udev scanner, config persistence, netlink parser, and log formatting.
"""

import os
import subprocess
from unittest.mock import patch

import constants
import scanner
import widgets


def test_list_serial_ports_prioritizes_ttyusb(tmp_path):
    dev_dir = tmp_path / "dev"
    dev_dir.mkdir()
    for name in ("ttyACM0", "ttyS0", "ttyUSB1", "ttyUSB0", "null"):
        (dev_dir / name).touch()

    assert scanner.list_serial_ports(str(dev_dir)) == ["ttyUSB0", "ttyUSB1", "ttyACM0"]


def test_list_serial_ports_respects_port_filters_and_ttys_sysfs(tmp_path):
    dev_dir = tmp_path / "dev"
    dev_dir.mkdir()
    sysfs = tmp_path / "sys"

    for name in ("ttyUSB0", "ttyACM0", "ttyS0", "ttyS4", "ttyS5"):
        (dev_dir / name).touch()

    # ttyS0: real UART with bound driver and non-zero type
    s0_drv = sysfs / "class" / "tty" / "ttyS0" / "device" / "driver"
    s0_drv.mkdir(parents=True)
    (sysfs / "class" / "tty" / "ttyS0" / "type").write_text("4\n", encoding="utf-8")

    # ttyS4: virtual node with PORT_UNKNOWN (type == 0)
    s4_drv = sysfs / "class" / "tty" / "ttyS4" / "device" / "driver"
    s4_drv.mkdir(parents=True)
    (sysfs / "class" / "tty" / "ttyS4" / "type").write_text("0\n", encoding="utf-8")

    # ttyS5: virtual node without device/driver symlink
    (sysfs / "class" / "tty" / "ttyS5").mkdir(parents=True)

    assert scanner.list_serial_ports(
        str(dev_dir), {"usb": True, "acm": False, "serial": False}, sysfs_root=str(sysfs)
    ) == ["ttyUSB0"]
    assert scanner.list_serial_ports(
        str(dev_dir), {"usb": True, "acm": True, "serial": True}, sysfs_root=str(sysfs)
    ) == ["ttyUSB0", "ttyACM0", "ttyS0"]
    assert scanner.list_serial_ports(
        str(dev_dir), {"usb": False, "acm": False, "serial": False}, sysfs_root=str(sysfs)
    ) == []


def test_load_user_config_merges_port_filters(tmp_path):
    cfg_file = tmp_path / "config.json"
    cfg_file.write_text('{"dtr_role": "Boot"}', encoding="utf-8")
    loaded = constants.load_user_config(str(cfg_file))
    assert loaded["dtr_role"] == "Boot"
    assert loaded["port_filters"] == {"usb": True, "acm": False, "serial": False}


def test_get_port_metadata_from_udev_and_sysfs(tmp_path):
    sysfs = tmp_path / "sys"
    udev = tmp_path / "udev"
    udev.mkdir(parents=True)

    # Create /sys/class/tty/ttyUSB0/device/driver/module -> .../cp210x
    mod_target = sysfs / "module" / "cp210x"
    mod_target.mkdir(parents=True)
    drv_dir = sysfs / "class" / "tty" / "ttyUSB0" / "device" / "driver"
    drv_dir.mkdir(parents=True)
    os.symlink(str(mod_target), str(drv_dir / "module"))

    (sysfs / "class" / "tty" / "ttyUSB0" / "dev").write_text("188:0\n", encoding="utf-8")
    (udev / "c188:0").write_text("E:ID_MODEL_FROM_DATABASE=CP2102N USB to UART\n", encoding="utf-8")

    driver, desc = scanner.get_port_metadata(
        "ttyUSB0", sysfs_root=str(sysfs), udev_root=str(udev), use_udevadm=False
    )
    assert driver == "cp210x"
    assert desc == "CP2102N USB to UART"


def test_get_port_metadata_sysfs_product_fallback(tmp_path):
    sysfs = tmp_path / "sys"
    udev = tmp_path / "udev"
    udev.mkdir()

    usb_dev = sysfs / "devices" / "usb1"
    usb_dev.mkdir(parents=True)
    (usb_dev / "product").write_text("Gremsy Gimbal FTDI\n", encoding="utf-8")

    tty_dev = sysfs / "class" / "tty" / "ttyUSB0"
    tty_dev.mkdir(parents=True)
    os.symlink(str(usb_dev / "1-1"), str(tty_dev / "device"))
    (usb_dev / "1-1").mkdir()

    driver, desc = scanner.get_port_metadata(
        "ttyUSB0", sysfs_root=str(sysfs), udev_root=str(udev), use_udevadm=False
    )
    assert driver == "unknown"
    assert desc == "Gremsy Gimbal FTDI"


def test_read_driver_shield_state(tmp_path):
    sysfs = tmp_path / "sys"
    params = sysfs / "module" / "cp210x" / "parameters"
    params.mkdir(parents=True)

    assert scanner.read_driver_shield_state("cp210x", str(sysfs)) == (False, False)

    param_file = params / "disable_dtr_rts"
    param_file.write_text("Y\n", encoding="utf-8")
    assert scanner.read_driver_shield_state("cp210x", str(sysfs)) == (True, True)

    param_file.write_text("N\n", encoding="utf-8")
    assert scanner.read_driver_shield_state("cp210x", str(sysfs)) == (True, False)


def test_has_patched_module(tmp_path):
    mods = tmp_path / "lib" / "modules"
    updates = mods / "6.8.0-test" / "updates" / constants.APP_SLUG
    updates.mkdir(parents=True)
    (updates / "cdc-acm.ko.zst").touch()

    assert scanner.has_patched_module("cdc_acm", kver="6.8.0-test", modules_root=str(mods)) is True
    assert scanner.has_patched_module("cp210x", kver="6.8.0-test", modules_root=str(mods)) is False


def test_check_port_lock(tmp_path):
    proc = tmp_path / "proc"
    (proc / "4120").mkdir(parents=True)
    (proc / "4120" / "comm").write_text("minicom\n", encoding="utf-8")

    class FakeRes:
        stdout = " 4120 \n"

    with patch("scanner.subprocess.run", return_value=FakeRes()) as mock_run:
        pid, comm = scanner.check_port_lock("/dev/ttyUSB0", proc_root=str(proc))
    assert pid == "4120"
    assert comm == "minicom"
    assert mock_run.call_args.kwargs["timeout"] == 1.5

    with patch(
        "scanner.subprocess.run",
        side_effect=subprocess.TimeoutExpired(["fuser", "/dev/ttyUSB0"], 1.5),
    ):
        assert scanner.check_port_lock("/dev/ttyUSB0", proc_root=str(proc)) == (None, None)


def test_parse_netlink_uevent():
    payload = b"add@/devices/pci0000/ttyUSB0\x00SUBSYSTEM=tty\x00DEVNAME=ttyUSB0\x00"
    relevant, action, dev = scanner.parse_netlink_uevent(payload)
    assert relevant is True
    assert action == "add"
    assert dev == "ttyUSB0"

    irrelevant = b"change@/devices/power_supply/BAT0\x00SUBSYSTEM=power_supply\x00"
    rel2, _, _ = scanner.parse_netlink_uevent(irrelevant)
    assert rel2 is False


def test_user_config_roundtrip(tmp_path):
    cfg_path = tmp_path / "serial-patcher" / "config.json"
    loaded = constants.load_user_config(str(cfg_path))
    assert loaded == constants.DEFAULT_CONFIG

    assert constants.save_user_config({"dtr_role": "Boot", "rts_role": "Reset"}, str(cfg_path)) is True
    reloaded = constants.load_user_config(str(cfg_path))
    assert reloaded["dtr_role"] == "Boot"
    assert reloaded["rts_role"] == "Reset"


def test_format_log_line_semantic_tags():
    run_html = widgets.format_log_line("[RUN] Patch cp210x")
    assert "#1d4ed8" in run_html
    action_html = widgets.format_log_line("[ACTION] Patching cp210x")
    assert "#1d4ed8" in action_html
    assert "▶" not in action_html
    assert "#15803d" in widgets.format_log_line("[OK] Reset /dev/ttyUSB0 (DTR, sysfs)")
    assert "#15803d" in widgets.format_log_line("[DONE] Completed")
    assert "✓" not in widgets.format_log_line("  [DONE] Completed")
    assert "✓" not in widgets.format_log_line("  [1/3] Step... [OK]")
    # Right-aligned [OK] should pad different step descriptions to the same column
    import re
    s1 = re.sub(r"<[^>]+>", "", widgets.format_log_line("  [1/3] Short... [OK]", width_cols=60)).replace("&nbsp;", " ")
    s2 = re.sub(r"<[^>]+>", "", widgets.format_log_line("  [2/3] Much longer step description... [OK]", width_cols=60)).replace("&nbsp;", " ")
    assert len(s1) == 60
    assert len(s2) == 60
    assert s1.endswith("[OK]") and s2.endswith("[OK]")
    err_html = widgets.format_log_line("[ERROR] Failed <script>")
    assert "#dc2626" in err_html
    assert "&lt;script&gt;" in err_html
    assert "✗" not in err_html
    assert "✗" not in widgets.format_log_line("[ERR] Failed")
    assert "⊘" not in widgets.format_log_line("[CANCEL] Cancelled")
    warn_html = widgets.format_log_line("[WARN] Caution")
    assert "#b45309" in warn_html
    assert "⚠" not in warn_html
    reset_html = widgets.format_log_line("[RESET] Pulsing")
    assert "#475569" in reset_html
    assert "↺" not in reset_html
    flash_html = widgets.format_log_line("[FLASH] Flashing")
    assert "#0d9488" in flash_html
    # Only the leading tag is colored & bolded; the log message body uses neutral Slate text
    ok_html = widgets.format_log_line("[OK] Protected")
    assert '<span style="color: #15803d; font-weight: bold;">[OK]</span>' in ok_html
    assert '<span style="color: #0f172a;"> Protected</span>' in ok_html
    info_indented = widgets.format_log_line("  [INFO] Scanning ports")
    assert '<span style="color: #0369a1; font-weight: bold;">[INFO]</span>' in info_indented
    assert '<span style="color: #334155;"> Scanning ports</span>' in info_indented
    assert "⚡" not in flash_html
    assert "ℹ" not in widgets.format_log_line("[INFO] Settings updated")
    bare_err_colon = widgets.format_log_line("Error: Missing module")
    assert '<span style="color: #dc2626; font-weight: bold;">[ERR]</span>' in bare_err_colon
    assert '<span style="color: #0f172a;"> Missing module</span>' in bare_err_colon
    pkexec_err = widgets.format_log_line("Error executing command as another user: Request dismissed")
    assert '<span style="color: #dc2626; font-weight: bold;">[ERR]</span>' in pkexec_err
    assert '<span style="color: #0f172a;"> Error executing command as another user: Request dismissed</span>' in pkexec_err


def test_parse_step_progress():
    assert widgets.parse_step_progress("  [1/4] Prepare source (cp210x.c)          [OK]") == (1, 4)
    assert widgets.parse_step_progress("[2/3] Remove override & update depmod    [OK]") == (2, 3)
    assert widgets.parse_step_progress("  [4/4] Install & load module              [DONE]") == (4, 4)
    assert widgets.parse_step_progress("  [1/4] Prepare source                     [ERR]") is None
    assert widgets.parse_step_progress("  [5/4] Invalid out of bounds") is None
    assert widgets.parse_step_progress("  [1/0] Invalid zero total") is None
    assert widgets.parse_step_progress("[OK] Reset /dev/ttyUSB0") is None
