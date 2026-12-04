"""
Application constants, path resolution, and user configuration persistence.
"""

import ctypes
import gc
import json
import os
import sys

APP_NAME = "Serial Patcher"
APP_VERSION = "v2.1"
APP_SLUG = "serial-patcher"
BINARY_NAME = "Serial_Patcher"

AUTOSTART_DIR = os.path.expanduser("~/.config/autostart")
AUTOSTART_FILE = os.path.join(AUTOSTART_DIR, f"{APP_SLUG}.desktop")
APP_ICON_DIR = os.path.expanduser("~/.local/share/icons")
APP_ICON_FILE = os.path.join(APP_ICON_DIR, f"{APP_SLUG}.png")

CONFIG_DIR = os.path.expanduser(f"~/.config/{APP_SLUG}")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")

DEFAULT_CONFIG = {
    "dtr_role": "Reset",
    "rts_role": "Boot",
    "port_filters": {
        "usb": True,
        "acm": False,
        "serial": False,
    },
}


def resolve_core_script() -> str:
    """
    @brief Resolve path to uart_kernel_patch.sh in both frozen and source modes.
    @return Absolute path to uart_kernel_patch.sh.
    """
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        base_dir = sys._MEIPASS
        core_script = os.path.join(base_dir, "core", "uart_kernel_patch.sh")
        try:
            os.chmod(sys._MEIPASS, 0o755)
            core_dir = os.path.join(sys._MEIPASS, "core")
            if os.path.isdir(core_dir):
                os.chmod(core_dir, 0o755)
            if os.path.isfile(core_script):
                os.chmod(core_script, 0o755)
            patch_py = os.path.join(core_dir, "patch_driver.py")
            if os.path.isfile(patch_py):
                os.chmod(patch_py, 0o755)
        except Exception:
            pass
        return core_script

    gui_dir = os.path.dirname(os.path.abspath(__file__))
    return os.path.abspath(os.path.join(gui_dir, "..", "core", "uart_kernel_patch.sh"))


CORE_SCRIPT = resolve_core_script()


def trim_memory() -> None:
    """
    @brief Reclaim unreferenced heap pages back to the OS via glibc malloc_trim.
    """
    try:
        gc.collect()
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim(0)
    except Exception:
        pass


def load_user_config(config_file: str = CONFIG_FILE) -> dict:
    """
    @brief Load user settings from JSON file with fallback defaults.
    @param config_file Path to JSON configuration file.
    @return Configuration dictionary.
    """
    cfg = {
        "dtr_role": DEFAULT_CONFIG["dtr_role"],
        "rts_role": DEFAULT_CONFIG["rts_role"],
        "port_filters": dict(DEFAULT_CONFIG["port_filters"]),
    }
    if os.path.isfile(config_file):
        try:
            with open(config_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    raw_filters = data.get("port_filters")
                    cfg.update(data)
                    merged_filters = dict(DEFAULT_CONFIG["port_filters"])
                    if isinstance(raw_filters, dict):
                        for key in merged_filters:
                            if key in raw_filters:
                                merged_filters[key] = bool(raw_filters[key])
                    cfg["port_filters"] = merged_filters
        except Exception:
            pass
    return cfg


def save_user_config(cfg: dict, config_file: str = CONFIG_FILE) -> bool:
    """
    @brief Persist configuration dictionary to user config directory.
    @param cfg Configuration dictionary to save.
    @param config_file Path to JSON configuration file.
    @return True on success, False on failure.
    """
    try:
        os.makedirs(os.path.dirname(config_file), exist_ok=True)
        with open(config_file, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
        return True
    except Exception:
        return False
