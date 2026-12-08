"""
Pure-Python sysfs/udev serial port scanner, process lock detector, and uevent parser.
"""

import os
import subprocess
from typing import Optional

from constants import APP_SLUG


def _has_real_serial_hardware(port_name: str, sysfs_root: str = "/sys") -> bool:
    """
    @brief Check whether a ttyS* device corresponds to real backed UART hardware in sysfs.
    @param port_name Port basename (e.g. 'ttyS0').
    @param sysfs_root Root sysfs path (default '/sys').
    @return True if sysfs indicates a bound hardware device/driver with non-zero port type.
    """
    tty_dir = os.path.join(sysfs_root, "class", "tty", port_name)
    device_dir = os.path.join(tty_dir, "device")
    driver_dir = os.path.join(device_dir, "driver")
    if not os.path.exists(device_dir) or not os.path.exists(driver_dir):
        return False

    type_file = os.path.join(tty_dir, "type")
    if os.path.isfile(type_file):
        try:
            with open(type_file, "r", encoding="utf-8") as f:
                if f.read().strip() == "0":
                    return False
        except Exception:
            return False

    return True


def list_serial_ports(
    dev_root: str = "/dev",
    port_filters: Optional[dict] = None,
    sysfs_root: str = "/sys",
) -> list[str]:
    """
    @brief List and sort connected serial device names according to active port filters.
    @param dev_root Device directory path (default '/dev').
    @param port_filters Optional dict with boolean keys 'usb', 'acm', 'serial'.
    @param sysfs_root Root sysfs path used to filter virtual ttyS* nodes (default '/sys').
    @return Sorted list of port basenames (e.g. ['ttyUSB0', 'ttyACM0']).
    """
    filters = port_filters if isinstance(port_filters, dict) else {"usb": True, "acm": True, "serial": False}
    allow_usb = bool(filters.get("usb", False))
    allow_acm = bool(filters.get("acm", False))
    allow_serial = bool(filters.get("serial", False))

    raw_ports = []
    for f in os.listdir(dev_root):
        if f.startswith("ttyUSB") and allow_usb:
            raw_ports.append(f)
        elif f.startswith("ttyACM") and allow_acm:
            raw_ports.append(f)
        elif f.startswith("ttyS") and f[4:].isdigit() and allow_serial:
            if _has_real_serial_hardware(f, sysfs_root=sysfs_root):
                raw_ports.append(f)

    def _sort_key(port_name: str) -> tuple[int, str]:
        if port_name.startswith("ttyUSB"):
            return (0, port_name)
        if port_name.startswith("ttyACM"):
            return (1, port_name)
        return (2, port_name)

    raw_ports.sort(key=_sort_key)
    return raw_ports


def get_port_metadata(
    port_name: str,
    sysfs_root: str = "/sys",
    udev_root: str = "/run/udev/data",
    use_udevadm: bool = True,
) -> tuple[str, str]:
    """
    @brief Extract driver module and device description with minimal overhead.
    @param port_name Port basename (e.g. 'ttyUSB0' or 'ttyACM0').
    @param sysfs_root Root sysfs path (default '/sys').
    @param udev_root Root udev runtime data path (default '/run/udev/data').
    @param use_udevadm Whether to fall back to udevadm subprocess if needed.
    @return Tuple of (driver_name, description).
    """
    driver = "unknown"
    desc = ""

    # 1. Driver module via sysfs symlink
    mod_link = os.path.join(sysfs_root, "class", "tty", port_name, "device", "driver", "module")
    if os.path.islink(mod_link):
        try:
            driver = os.path.basename(os.path.realpath(mod_link))
        except Exception:
            pass

    # 2. Fast udev runtime database lookup (/run/udev/data/c<major>:<minor>)
    dev_stat_path = os.path.join(sysfs_root, "class", "tty", port_name, "dev")
    if os.path.isfile(dev_stat_path):
        try:
            with open(dev_stat_path, "r", encoding="utf-8") as f:
                maj_min = f.read().strip()
            udev_file = os.path.join(udev_root, f"c{maj_min}")
            if os.path.isfile(udev_file):
                with open(udev_file, "r", errors="ignore") as f:
                    for line in f:
                        if line.startswith("E:ID_MODEL_FROM_DATABASE="):
                            desc = line.split("=", 1)[1].strip()
                            break
                        elif line.startswith("E:ID_MODEL=") and not desc:
                            desc = line.split("=", 1)[1].strip().replace("_", " ")
        except Exception:
            pass

    # 3. Fallback to sysfs USB product descriptor
    if not desc:
        for candidate in (
            os.path.join(sysfs_root, "class", "tty", port_name, "device", "..", "product"),
            os.path.join(sysfs_root, "class", "tty", port_name, "device", "..", "..", "product"),
        ):
            if os.path.isfile(candidate):
                try:
                    with open(candidate, "r", encoding="utf-8") as f:
                        val = f.read().strip()
                    if val:
                        desc = val
                        break
                except Exception:
                    pass

    # 4. Fallback to udevadm if udev database is not accessible
    if not desc and use_udevadm:
        try:
            out = subprocess.check_output(
                ["udevadm", "info", "-q", "property", "-n", f"/dev/{port_name}"],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=1,
            )
            for line in out.splitlines():
                if line.startswith("ID_MODEL_FROM_DATABASE="):
                    desc = line.split("=", 1)[1].strip()
                    break
                elif line.startswith("ID_MODEL=") and not desc:
                    desc = line.split("=", 1)[1].strip().replace("_", " ")
        except Exception:
            pass

    return driver, desc


def scan_devices(
    dev_root: str = "/dev",
    sysfs_root: str = "/sys",
    udev_root: str = "/run/udev/data",
    use_udevadm: bool = True,
) -> list[dict]:
    """
    @brief Scan connected serial ports and return metadata dictionaries.
    @return List of dicts with keys 'port', 'driver', 'desc'.
    """
    ports = list_serial_ports(dev_root=dev_root)
    result = []
    for port_name in ports:
        driver, desc = get_port_metadata(
            port_name,
            sysfs_root=sysfs_root,
            udev_root=udev_root,
            use_udevadm=use_udevadm,
        )
        result.append({
            "port": os.path.join(dev_root, port_name),
            "driver": driver,
            "desc": desc,
        })
    return result


def check_port_lock(
    port_path: str,
    proc_root: str = "/proc",
    timeout: float = 1.5,
) -> tuple[Optional[str], Optional[str]]:
    """
    @brief Check if an active process holds an open file descriptor on the port.
    @param port_path Device path (e.g. '/dev/ttyUSB0').
    @param proc_root Procfs root path (default '/proc').
    @param timeout Subprocess timeout in seconds (default 1.5).
    @return Tuple (pid, process_name) or (None, None).
    """
    try:
        res = subprocess.run(
            ["fuser", port_path],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout,
        )
        pids = res.stdout.strip().split()
        if pids:
            pid = pids[0]
            comm = pid
            comm_file = os.path.join(proc_root, pid, "comm")
            if os.path.isfile(comm_file):
                with open(comm_file, "r", encoding="utf-8") as f:
                    comm = f.read().strip()
            return pid, comm
    except Exception:
        pass
    return None, None


def read_driver_shield_state(driver: str, sysfs_root: str = "/sys") -> tuple[bool, bool]:
    """
    @brief Read kernel module disable_dtr_rts parameter state.
    @param driver Driver module name (e.g. 'cp210x').
    @param sysfs_root Root sysfs path (default '/sys').
    @return Tuple (param_exists, is_protected).
    """
    param_file = os.path.join(sysfs_root, "module", driver, "parameters", "disable_dtr_rts")
    if not os.path.isfile(param_file):
        return False, False
    try:
        with open(param_file, "r", encoding="utf-8") as f:
            val = f.read().strip()
        return True, val in ("Y", "1")
    except Exception:
        return False, False


def has_patched_module(
    driver: str,
    kver: Optional[str] = None,
    modules_root: str = "/lib/modules",
) -> bool:
    """
    @brief Check if a patched override module exists in updates/serial-patcher/.
    @param driver Driver module name (e.g. 'cp210x', 'cdc_acm').
    @param kver Kernel release string (defaults to os.uname().release).
    @param modules_root Base modules directory (default '/lib/modules').
    @return True if override module exists, False otherwise.
    """
    release = kver or os.uname().release
    updates_dir = os.path.join(modules_root, release, "updates", APP_SLUG)
    if not os.path.isdir(updates_dir):
        return False
    norm_driver = driver.replace("-", "_")
    try:
        for fname in os.listdir(updates_dir):
            if fname.replace("-", "_").startswith(f"{norm_driver}.ko"):
                return True
    except (PermissionError, FileNotFoundError):
        return False
    return False


def parse_netlink_uevent(data: bytes) -> tuple[bool, str, str]:
    """
    @brief Parse raw Linux kobject Netlink uevent payload for tty/usb hotplug events.
    @param data Raw uevent bytes.
    @return Tuple (is_relevant, action, devname_or_header).
    """
    lines = data.decode("utf-8", errors="replace").split("\x00")
    if not lines:
        return False, "", ""

    header = lines[0]
    action = ""
    subsystem = ""
    devname = ""

    if "@" in header:
        action = header.split("@", 1)[0]

    for item in lines[1:]:
        if item.startswith("SUBSYSTEM="):
            subsystem = item.split("=", 1)[1]
        elif item.startswith("DEVNAME="):
            devname = item.split("=", 1)[1]
        elif item.startswith("ACTION=") and not action:
            action = item.split("=", 1)[1]

    is_tty = (
        subsystem == "tty"
        or "ttyUSB" in header
        or "ttyACM" in header
        or "ttyUSB" in devname
        or "ttyACM" in devname
    )
    is_usb = subsystem == "usb" and action in ("add", "remove")

    if is_tty or is_usb:
        return True, action, (devname or header)
    return False, action, (devname or header)
