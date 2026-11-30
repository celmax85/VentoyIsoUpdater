#!/usr/bin/env python3
"""
VentoyIsoUpdater — main entry point (PySide6 / Qt Quick interface).

    python main.py [--demo] [--theme light|dark] [--lang fr|en] …

Every option is described in gui_qt/app.py (python main.py --help).
"""

import os
import sys

# Allows importing modules from the project root,
# whether running in dev or as a PyInstaller executable
if getattr(sys, "frozen", False):
    BASE_DIR = sys._MEIPASS
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

sys.path.insert(0, BASE_DIR)


def main():
    from gui_qt.app import main as qt_main
    # "--qt" selected the new interface while both existed: still accepted
    argv = [a for a in sys.argv if a != "--qt"]
    sys.exit(qt_main(argv))


if __name__ == "__main__":
    main()
