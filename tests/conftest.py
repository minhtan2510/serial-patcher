"""
Pytest configuration and shared fixtures for Serial Patcher v2.0 test suite.
"""

import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
GUI_DIR = os.path.join(ROOT_DIR, "src", "gui")
CORE_DIR = os.path.join(ROOT_DIR, "src", "core")

for p in (GUI_DIR, CORE_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402
from PyQt6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="session")
def qapp():
    """
    @brief Provide a single headless QApplication instance for GUI tests.
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication(["serial-patcher-tests"])
    return app
