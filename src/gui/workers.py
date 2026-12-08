"""
Asynchronous QThread workers for privileged core commands, MCU hardware reset, and udev hotplug.
"""

import errno
import fcntl
import os
import re
import select
import socket
import struct
import subprocess
import sys
import termios
import time

from PyQt6.QtCore import QThread, pyqtSignal

from constants import CORE_SCRIPT
from scanner import check_port_lock, parse_netlink_uevent

ANSI_ESCAPE_RE = re.compile(r"\x1B(?:[@-Z\\-_]|\[[0-?]*[ -/]*[@-~])")


def _build_pkexec_cmd(args: list[str]) -> list[str]:
    """
    @brief Construct pkexec command invoking core shell script with runtime env hints.
    @param args Arguments passed to uart_kernel_patch.sh.
    @return Command list for subprocess.Popen.
    """
    env_args = [f"LSP_BIN={os.path.abspath(sys.executable)}"]
    if not getattr(sys, "frozen", False):
        main_entry = os.path.join(os.path.dirname(os.path.abspath(__file__)), "main.py")
        env_args.append(f"LSP_SCRIPT={main_entry}")
    return ["pkexec", "env"] + env_args + [CORE_SCRIPT] + args


class CommandWorker(QThread):
    """
    @brief Asynchronous worker to execute core script via pkexec without freezing GUI.
    """
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, args: list[str], task_name: str):
        super().__init__()
        self.args = args
        self.task_name = task_name

    def run(self):
        cmd = _build_pkexec_cmd(self.args)
        env = os.environ.copy()
        env["PATH"] = f"/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:{env.get('PATH', '')}"
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
                env=env,
            )
            has_done = False
            if proc.stdout is not None:
                for line in proc.stdout:
                    clean = ANSI_ESCAPE_RE.sub("", line.rstrip())
                    if clean.lstrip().startswith(("[OK]", "[DONE]")):
                        has_done = True
                    self.log_signal.emit(clean)

            proc.wait()
            rc = proc.returncode

            if rc == 0:
                if not has_done:
                    self.log_signal.emit(f"[OK] {self.task_name}")
                self.finished_signal.emit(True, f"{self.task_name} Succeed")
            elif rc in (126, 127):
                self.log_signal.emit(f"[WARN] {self.task_name} cancelled")
                self.finished_signal.emit(False, "Cancelled")
            else:
                self.log_signal.emit(f"[ERR] {self.task_name} failed (code {rc})")
                self.finished_signal.emit(False, f"Failed (code {rc})")
        except Exception as exc:
            self.log_signal.emit(f"[ERR] {exc}")
            self.finished_signal.emit(False, f"Error: {exc}")


class BatchCommandWorker(QThread):
    """
    @brief Asynchronous worker to execute a sequence of core script commands.
    """
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(self, commands: list[tuple[list[str], str]], task_name: str):
        super().__init__()
        self.commands = commands
        self.task_name = task_name

    def run(self):
        env = os.environ.copy()
        env["PATH"] = f"/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:{env.get('PATH', '')}"
        all_ok = True
        for args, label in self.commands:
            self.log_signal.emit(f"[RUN] {label}")
            cmd = _build_pkexec_cmd(args)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=1,
                    env=env,
                )
                if proc.stdout is not None:
                    for line in proc.stdout:
                        clean = ANSI_ESCAPE_RE.sub("", line.rstrip())
                        self.log_signal.emit(clean)
                proc.wait()
                if proc.returncode != 0:
                    all_ok = False
                    if proc.returncode in (126, 127):
                        self.log_signal.emit(f"[WARN] {label} cancelled")
                        self.finished_signal.emit(False, "Cancelled")
                        return
                    self.log_signal.emit(f"[ERR] {label} failed (code {proc.returncode})")
            except Exception as exc:
                all_ok = False
                self.log_signal.emit(f"[ERR] {exc}")

        if all_ok:
            self.log_signal.emit(f"[OK] {self.task_name}")
            self.finished_signal.emit(True, f"{self.task_name} Succeed")
        else:
            self.finished_signal.emit(False, f"{self.task_name} failed")


class ResetWorker(QThread):
    """
    @brief Asynchronous worker to pulse DTR/RTS lines for MCU hardware reset.
    """
    log_signal = pyqtSignal(str)
    finished_signal = pyqtSignal(bool, str)

    def __init__(
        self,
        port: str,
        driver: str,
        was_patch_active: bool,
        dtr_role: str = "Reset",
        rts_role: str = "Boot",
    ):
        """
        @brief Initialize reset worker.
        @param port Serial port device path (e.g. /dev/ttyUSB0).
        @param driver Driver module name (e.g. cp210x, ftdi_sio).
        @param was_patch_active Whether kernel driver reset shield was active.
        @param dtr_role Assigned function for DTR pin ('Reset' or 'Boot').
        @param rts_role Assigned function for RTS pin ('Boot' or 'Reset').
        """
        super().__init__()
        self.port = port
        self.driver = driver
        self.was_patch_active = was_patch_active
        self.dtr_role = dtr_role
        self.rts_role = rts_role

    def _write_param(self, path: str, val: str):
        """
        @brief Write boolean flag to driver sysfs parameter.
        @param path Absolute path to sysfs parameter file.
        @param val 'Y' or 'N' string.
        """
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(val)
        except PermissionError:
            subprocess.run(
                ["pkexec", "tee", path],
                input=val.encode(),
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )

    def _trigger_reset_sysfs_path(self) -> str:
        """
        @brief Return per-port kernel sysfs trigger_reset path for this TTY device.
        @return Absolute sysfs attribute path under /sys/class/tty/<tty>/device/.
        """
        port_name = os.path.basename(self.port)
        return f"/sys/class/tty/{port_name}/device/trigger_reset"

    def _pulse_lines(self, port_path: str):
        """
        @brief Pulse Reset modem control line according to Pin Mapping.
        @param port_path TTY device path (e.g. /dev/ttyUSB0).
        """
        fd = os.open(port_path, os.O_RDWR | os.O_NONBLOCK | os.O_NOCTTY)
        try:
            reset_bit = termios.TIOCM_DTR if self.dtr_role == "Reset" else termios.TIOCM_RTS
            boot_bit = termios.TIOCM_RTS if self.dtr_role == "Reset" else termios.TIOCM_DTR

            # Normal Reboot (Run Mode):
            # Ensure Boot line is INACTIVE (HIGH) while Reset is pulsed LOW
            fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack("I", boot_bit))
            time.sleep(0.02)
            fcntl.ioctl(fd, termios.TIOCMBIS, struct.pack("I", reset_bit))
            time.sleep(0.15)
            fcntl.ioctl(fd, termios.TIOCMBIC, struct.pack("I", reset_bit))
            time.sleep(0.05)
        finally:
            os.close(fd)

    def run(self):
        """
        @brief Execute reset sequence via per-port kernel sysfs trigger or ioctl fallback.
        """
        param_file = f"/sys/module/{self.driver}/parameters/disable_dtr_rts" if self.driver else ""
        has_param = bool(param_file and os.path.isfile(param_file))
        trigger_file = self._trigger_reset_sysfs_path()
        reset_pin = "dtr" if self.dtr_role == "Reset" else "rts"
        use_sysfs = os.path.isfile(trigger_file)
        mode = "sysfs" if use_sysfs else "ioctl"
        disarmed_shield = False
        success = False

        try:
            if use_sysfs:
                self._write_param(trigger_file, reset_pin)
            else:
                if self.was_patch_active and has_param:
                    self._write_param(param_file, "N")
                    disarmed_shield = True

                self._pulse_lines(self.port)

            self.log_signal.emit(f"[OK] Reset {self.port} ({reset_pin.upper()}, {mode})")
            success = True
            msg = f"Reset {self.port} Succeed"

        except Exception as exc:
            self.log_signal.emit(f"[ERR] Reset {self.port}: {exc}")
            if isinstance(exc, OSError) and exc.errno == errno.EBUSY:
                self.log_signal.emit("[INFO] Port busy — rebuild driver for sysfs reset")
            success = False
            msg = f"Reset failed: {exc}"

        finally:
            if disarmed_shield and has_param:
                time.sleep(0.05)
                try:
                    self._write_param(param_file, "Y")
                except Exception as exc:
                    self.log_signal.emit(f"[WARN] Re-arm shield failed: {exc}")

            self.finished_signal.emit(success, msg)


class PortLockWorker(QThread):
    """
    @brief Background worker to probe whether a serial port is held by another process.
    """
    result_ready = pyqtSignal(int, str, object, object)

    def __init__(self, request_id: int, port_path: str, checker=None, parent=None):
        """
        @brief Initialize port lock check worker.
        @param request_id Monotonic request identifier for stale-result filtering.
        @param port_path Serial device path (e.g. '/dev/ttyUSB0').
        @param checker Optional callable matching check_port_lock(port_path).
        @param parent Optional parent QObject.
        """
        super().__init__(parent)
        self.request_id = request_id
        self.port_path = port_path
        self._checker = checker

    def run(self):
        """
        @brief Execute check_port_lock off the UI thread and emit the result tuple.
        """
        checker = self._checker or check_port_lock
        try:
            pid, proc_name = checker(self.port_path)
        except Exception:
            pid, proc_name = None, None
        self.result_ready.emit(self.request_id, self.port_path, pid, proc_name)


class UdevHotplugMonitor(QThread):
    """
    @brief Asynchronous kernel Netlink listener for zero-latency USB/UART hotplug detection.
    """
    device_changed = pyqtSignal(str, str)

    def __init__(self, parent=None):
        """
        @brief Initialize hotplug monitor thread with a self-pipe for zero-wakeup idle wait.
        @param parent Optional parent QObject.
        """
        super().__init__(parent)
        self._running = True
        self._sock = None
        self._wake_r = None
        self._wake_w = None
        try:
            wake_r, wake_w = os.pipe()
            os.set_blocking(wake_r, False)
            os.set_blocking(wake_w, False)
            self._wake_r = wake_r
            self._wake_w = wake_w
        except OSError:
            self._close_wake_pipe()

    def _close_wake_pipe(self):
        """
        @brief Safely close wakeup pipe file descriptors if still open.
        """
        for attr in ("_wake_r", "_wake_w"):
            fd = getattr(self, attr, None)
            if fd is not None:
                try:
                    os.close(fd)
                except OSError:
                    pass
                setattr(self, attr, None)

    def run(self):
        """
        @brief Listen for Linux kernel kobject uevents via raw Netlink socket.
        """
        NETLINK_KOBJECT_UEVENT = 15
        try:
            self._sock = socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, NETLINK_KOBJECT_UEVENT)
            self._sock.bind((0, 1))
            self._sock.setblocking(False)
        except Exception:
            if self._sock:
                try:
                    self._sock.close()
                except Exception:
                    pass
                self._sock = None
            self._close_wake_pipe()
            return

        try:
            while self._running:
                try:
                    if self._wake_r is not None:
                        r, _, _ = select.select([self._sock, self._wake_r], [], [])
                    else:
                        r, _, _ = select.select([self._sock], [], [], 0.5)

                    if not r:
                        continue

                    if self._wake_r is not None and self._wake_r in r:
                        try:
                            os.read(self._wake_r, 64)
                        except OSError:
                            pass
                        if not self._running:
                            break

                    if not self._running:
                        break

                    if self._sock in r:
                        data = self._sock.recv(4096)
                        if not data:
                            continue

                        relevant, action, devname = parse_netlink_uevent(data)
                        if relevant:
                            self.device_changed.emit(action, devname)

                except Exception:
                    if not self._running:
                        break
        finally:
            if self._sock:
                try:
                    self._sock.close()
                except Exception:
                    pass
                self._sock = None
            self._close_wake_pipe()

    def stop(self):
        """
        @brief Wake the monitor thread cleanly via pipe and wait for thread-owned cleanup.
        """
        self._running = False
        if self._wake_w is not None:
            try:
                os.write(self._wake_w, b"\x01")
            except OSError:
                pass
        if self.isRunning():
            self.wait(1000)
        if not self.isRunning():
            self._close_wake_pipe()
