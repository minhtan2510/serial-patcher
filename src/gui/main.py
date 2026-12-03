#!/usr/bin/env python3
"""
Serial Patcher v2.0 — Main Entry Point & Internal CLI Helper.
"""

import os
import sys


def _ensure_gui_path() -> None:
    gui_dir = os.path.dirname(os.path.abspath(__file__))
    if gui_dir not in sys.path:
        sys.path.insert(0, gui_dir)


def _handle_internal_cli() -> None:
    """
    @brief Handle internal CLI helper modes before importing PyQt6.
    """
    if len(sys.argv) < 2:
        return

    mode = sys.argv[1]
    if mode == "--internal-fetch":
        if len(sys.argv) < 4:
            sys.stderr.write("Usage: --internal-fetch <url> <dest>\n")
            sys.exit(2)
        import urllib.request

        url, dest = sys.argv[2], sys.argv[3]
        try:
            req = urllib.request.Request(
                url, headers={"User-Agent": "Serial-Patcher/2.0"}
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = resp.read()
            with open(dest, "wb") as f:
                f.write(data)
            sys.exit(0)
        except Exception as exc:
            if os.path.exists(dest):
                try:
                    os.remove(dest)
                except OSError:
                    pass
            sys.stderr.write(f"Download failed: {exc}\n")
            sys.exit(1)

    elif mode == "--internal-patch":
        if len(sys.argv) < 4:
            sys.stderr.write("Usage: --internal-patch <module> <src_file>\n")
            sys.exit(2)
        import runpy

        if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
            patch_script = os.path.join(sys._MEIPASS, "core", "patch_driver.py")
        else:
            patch_script = os.path.abspath(
                os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "core", "patch_driver.py")
            )
        if not os.path.isfile(patch_script):
            sys.stderr.write(f"Missing patch script: {patch_script}\n")
            sys.exit(1)
        sys.argv = [patch_script, sys.argv[2], sys.argv[3]]
        runpy.run_path(patch_script, run_name="__main__")
        sys.exit(0)


_handle_internal_cli()
_ensure_gui_path()

from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from app import UARTShieldApp
from constants import APP_NAME, CORE_SCRIPT


def main() -> None:
    """
    @brief Launch Serial Patcher GUI with single-instance IPC enforcement.
    """
    if not os.path.isfile(CORE_SCRIPT):
        print(f"Error: Missing core script: {CORE_SCRIPT}")
        sys.exit(1)

    app = QApplication(sys.argv)
    app.setStyle("Fusion")

    socket_name = f"serial_patcher_ipc_{os.getuid()}"
    client_sock = QLocalSocket()
    client_sock.connectToServer(socket_name)
    if client_sock.waitForConnected(300):
        print(f"[INFO] Another instance of {APP_NAME} is already running. Activating existing instance...")
        client_sock.write(b"SHOW\n")
        client_sock.flush()
        client_sock.waitForBytesWritten(500)
        client_sock.disconnectFromServer()
        sys.exit(0)

    QLocalServer.removeServer(socket_name)
    ipc_server = QLocalServer(app)
    if not ipc_server.listen(socket_name):
        print(f"[WARN] Failed to start single-instance IPC server: {ipc_server.errorString()}")

    start_minimized = "--minimized" in sys.argv or "-m" in sys.argv
    tray_available = QSystemTrayIcon.isSystemTrayAvailable()

    window = UARTShieldApp(start_minimized=start_minimized and tray_available)

    def _on_ipc_incoming():
        sock = ipc_server.nextPendingConnection()
        if sock:
            if sock.waitForReadyRead(500):
                cmd = sock.readAll().data().decode("utf-8", errors="ignore").strip()
                if "SHOW" in cmd:
                    window._show_window()
            sock.disconnectFromServer()

    ipc_server.newConnection.connect(_on_ipc_incoming)

    def _cleanup_before_exit():
        if hasattr(window, "hotplug_monitor") and window.hotplug_monitor.isRunning():
            window.hotplug_monitor.stop()
        ipc_server.close()
        QLocalServer.removeServer(socket_name)

    app.aboutToQuit.connect(_cleanup_before_exit)

    if not (start_minimized and tray_available):
        window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
