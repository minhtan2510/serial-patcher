#!/usr/bin/env python3
"""
Backwards-compatible entry wrapper for Serial Patcher v2.0.
"""

import os
import sys

_GUI_DIR = os.path.dirname(os.path.abspath(__file__))
if _GUI_DIR not in sys.path:
    sys.path.insert(0, _GUI_DIR)

from main import main  # noqa: E402

if __name__ == "__main__":
    main()
