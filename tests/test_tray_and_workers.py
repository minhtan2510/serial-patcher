"""
Unit tests for tray icon rendering, autostart desktop entry, and background workers.
"""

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

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc(0, ["[OK] Step 1\n"]))
    w = workers.CommandWorker(["toggle", "cp210x", "1"], "Set PATCH ACTIVE")
    results = []
    w.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    w.run()
    assert results == [(True, "Set PATCH ACTIVE succeeded.")]

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc(126, []))
    w2 = workers.CommandWorker(["patch", "cp210x", "-y"], "Patching cp210x")
    results2 = []
    w2.finished_signal.connect(lambda ok, msg: results2.append((ok, msg)))
    w2.run()
    assert results2 == [(False, "Operation cancelled.")]

    monkeypatch.setattr(
        workers.subprocess,
        "Popen",
        lambda *a, **kw: FakeProc(0, ["  [DONE] Driver 'cp210x' patched successfully (PATCH ACTIVE).\n"]),
    )
    w3 = workers.CommandWorker(["patch", "cp210x", "-y"], "Patching cp210x")
    logs3 = []
    w3.log_signal.connect(logs3.append)
    w3.run()
    assert logs3 == ["  [DONE] Driver 'cp210x' patched successfully (PATCH ACTIVE)."]


def test_batch_command_worker(qapp, monkeypatch):
    class FakeProc:
        def __init__(self):
            self.returncode = 0
            self.stdout = iter(["[DONE] ok\n"])

        def wait(self):
            return 0

    monkeypatch.setattr(workers.subprocess, "Popen", lambda *a, **kw: FakeProc())
    bw = workers.BatchCommandWorker(
        [(["patch", "cp210x", "-y"], "Patch cp210x"), (["patch", "cdc_acm", "-y"], "Patch cdc_acm")],
        "Patching 2 driver(s)",
    )
    results = []
    bw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    bw.run()
    assert results == [(True, "Patching 2 driver(s) succeeded.")]


def test_reset_worker_pulses_and_rearms(qapp, tmp_path, monkeypatch):
    monkeypatch.setattr(workers, "ResetWorker", workers.ResetWorker)
    rw = workers.ResetWorker("/dev/ttyUSB0", "cp210x", True, dtr_role="Reset", rts_role="Boot")
    rw._write_param = MagicMock()
    rw._pulse_lines = MagicMock()

    monkeypatch.setattr(workers.os.path, "isfile", lambda p: True)
    results = []
    rw.finished_signal.connect(lambda ok, msg: results.append((ok, msg)))
    rw.run()

    assert rw._pulse_lines.called
    assert results[0][0] is True
