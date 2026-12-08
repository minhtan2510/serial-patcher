"""
Unit tests for tray icon rendering, autostart desktop entry, and background workers.
"""

import errno
import select
from unittest.mock import MagicMock

from PyQt6.QtCore import QSize
from PyQt6.QtGui import QIcon

import tray
import workers


def test_make_tray_icon_all_states(qapp):
    for state in ("active", "inactive", "default", "none"):
        icon = tray.make_tray_icon(state)
        assert not icon.isNull()


def test_make_status_dot_icon_states_and_disabled_mode(qapp):
    for state in ("active", "inactive", "default"):
        icon = tray.make_status_dot_icon(state)
        assert not icon.isNull()
        normal_img = icon.pixmap(QSize(16, 16), QIcon.Mode.Normal).toImage()
        disabled_img = icon.pixmap(QSize(16, 16), QIcon.Mode.Disabled).toImage()
        assert not normal_img.isNull()
        assert not disabled_img.isNull()
        assert disabled_img == normal_img


def test_autostart_entry_create_and_remove(qapp, tmp_path):
    autostart_dir = tmp_path / "autostart"
    autostart_file = autostart_dir / "serial-patcher.desktop"
    icon_file = tmp_path / "icons" / "serial-patcher.png"

    tray.write_autostart_entry(
        True,
        entry_script="/tmp/main.py",
        autostart_file=str(autostart_file),
        autostart_dir=str(autostart_dir),
        icon_file=str(icon_file),
    )
    assert autostart_file.is_file()
    content = autostart_file.read_text(encoding="utf-8")
    assert "Name=Serial Patcher" in content
    assert "--minimized" in content

    tray.write_autostart_entry(
        False,
        entry_script="/tmp/main.py",
        autostart_file=str(autostart_file),
        autostart_dir=str(autostart_dir),
        icon_file=str(icon_file),
    )
    assert not autostart_file.exists()


def test_command_worker_success_and_cancel(qapp, monkeypatch):
    class FakeProc:
        def __init__(self, rc, lines):
            self.returncode = rc
            self.stdout = iter(lines)

        def wait(self):
            return self.returncode

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc(0, ["  [1/1] Step [OK]\n"]))
    w = workers.CommandWorker(["toggle", "cp210x", "1"], "cp210x: PATCH ACTIVE")
    results = []
    logs = []
    w.log_signal.connect(logs.append)
    w.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    w.run()
    assert results == [(True, "cp210x: PATCH ACTIVE Succeed")]
    assert logs == ["  [1/1] Step [OK]", "[OK] cp210x: PATCH ACTIVE"]

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc(126, []))
    w2 = workers.CommandWorker(["patch", "cp210x", "-y"], "Patch cp210x")
    logs2 = []
    results2 = []
    w2.log_signal.connect(logs2.append)
    w2.finished_signal.connect(lambda ok, msg: results2.append((ok, msg)))
    w2.run()
    assert logs2 == ["[WARN] Patch cp210x cancelled"]
    assert results2 == [(False, "Cancelled")]

    monkeypatch.setattr(
        workers.subprocess,
        "Popen",
        lambda *a, **kw: FakeProc(0, ["[OK] cp210x patched (PATCH ACTIVE)\n"]),
    )
    w3 = workers.CommandWorker(["patch", "cp210x", "-y"], "Patch cp210x")
    logs3 = []
    w3.log_signal.connect(logs3.append)
    w3.run()
    assert logs3 == ["[OK] cp210x patched (PATCH ACTIVE)"]


def test_batch_command_worker(qapp, monkeypatch):
    class FakeProc:
        def __init__(self):
            self.returncode = 0
            self.stdout = iter(["[OK] ok\n"])

        def wait(self):
            return 0

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc())
    bw = workers.BatchCommandWorker(
        [(["patch", "cp210x", "-y"], "Patch cp210x"), (["patch", "cdc_acm", "-y"], "Patch cdc_acm")],
        "Patch 2 driver(s)",
    )
    results = []
    bw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    bw.run()
    assert results == [(True, "Patch 2 driver(s) Succeed")]


def test_reset_worker_pulses_and_rearms(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(workers, "ResetWorker", workers.ResetWorker)
    rw = workers.ResetWorker("/dev/ttyUSB0", "cp210x", True, dtr_role="Reset", rts_role="Boot")
    rw._write_param = MagicMock()
    rw._pulse_lines = MagicMock()

    monkeypatch.setattr(workers.os.path, "isfile", lambda p: "disable_dtr_rts" in p)
    logs = []
    results = []
    rw.log_signal.connect(logs.append)
    rw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    rw.run()

    assert rw._pulse_lines.called
    assert rw._write_param.call_count == 2
    assert logs == ["[OK] Reset /dev/ttyUSB0 (DTR, ioctl)"]
    assert results == [(True, "Reset /dev/ttyUSB0 Succeed")]


def test_reset_worker_uses_kernel_sysfs_trigger_when_available(qapp, tmp_path, monkeypatch):
    trigger_file = tmp_path / "trigger_reset"
    trigger_file.write_text("", encoding="utf-8")

    rw = workers.ResetWorker("/dev/ttyUSB0", "cp210x", True, dtr_role="Boot", rts_role="Reset")
    monkeypatch.setattr(rw, "_trigger_reset_sysfs_path", lambda: str(trigger_file))
    rw._pulse_lines = MagicMock()

    writes = []
    rw._write_param = lambda path, val: writes.append((path, val))

    logs = []
    results = []
    rw.log_signal.connect(logs.append)
    rw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    rw.run()

    assert rw._pulse_lines.called is False
    assert writes == [(str(trigger_file), "rts")]
    assert logs == ["[OK] Reset /dev/ttyUSB0 (RTS, sysfs)"]
    assert results == [(True, "Reset /dev/ttyUSB0 Succeed")]


def test_reset_worker_ebusy_logs_rebuild_hint(qapp, monkeypatch):
    rw = workers.ResetWorker("/dev/ttyUSB0", "cp210x", False, dtr_role="Reset", rts_role="Boot")
    monkeypatch.setattr(workers.os.path, "isfile", lambda p: False)
    rw._pulse_lines = MagicMock(side_effect=OSError(errno.EBUSY, "Device or resource busy"))

    logs = []
    results = []
    rw.log_signal.connect(logs.append)
    rw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    rw.run()

    assert logs[0].startswith("[ERR] Reset /dev/ttyUSB0:")
    assert logs[1] == "[INFO] Port busy — rebuild driver for sysfs reset"
    assert results[0][0] is False


def test_port_lock_worker_emits_tuple(qapp):
    pw = workers.PortLockWorker(
        request_id=7,
        port_path="/dev/ttyUSB0",
        checker=lambda path: ("4242", "picocom") if path == "/dev/ttyUSB0" else (None, None),
    )
    emitted = []
    pw.result_ready.connect(lambda req_id, path, pid, comm: emitted.append((req_id, path, pid, comm)))
    pw.run()
    assert emitted == [(7, "/dev/ttyUSB0", "4242", "picocom")]

    pw_err = workers.PortLockWorker(
        request_id=8,
        port_path="/dev/ttyUSB1",
        checker=MagicMock(side_effect=RuntimeError("boom")),
    )
    emitted_err = []
    pw_err.result_ready.connect(lambda *args: emitted_err.append(args))
    pw_err.run()
    assert emitted_err == [(8, "/dev/ttyUSB1", None, None)]


def test_udev_hotplug_monitor_wakeup_pipe_shutdown(qapp, monkeypatch):
    class FakeSock:
        def __init__(self):
            self.closed = False

        def bind(self, _addr):
            pass

        def setblocking(self, _flag):
            pass

        def fileno(self):
            return 999

        def close(self):
            self.closed = True

    fake_sock = FakeSock()
    monkeypatch.setattr(workers.socket, "socket", lambda *args: fake_sock)

    def fake_select(rlist, wlist, xlist, timeout=None):
        assert timeout is None
        assert len(rlist) == 2
        real_r, _, _ = select.select([rlist[1]], [], [], 2.0)
        return real_r, [], []

    monkeypatch.setattr(workers.select, "select", fake_select)

    mon = workers.UdevHotplugMonitor()
    assert mon._wake_r is not None and mon._wake_w is not None
    mon.start()
    mon.stop()

    assert not mon.isRunning()
    assert fake_sock.closed is True
    assert mon._wake_r is None
    assert mon._wake_w is None
