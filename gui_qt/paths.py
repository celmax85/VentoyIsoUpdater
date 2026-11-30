"""Locations of bundled resources, in development and in a PyInstaller build."""

import os
import sys

if getattr(sys, "frozen", False):
    BASE_DIR = sys._MEIPASS  # type: ignore[attr-defined]
else:
    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

ASSETS_DIR = os.path.join(BASE_DIR, "assets")
FONTS_DIR = os.path.join(ASSETS_DIR, "fonts")
QML_DIR = os.path.join(BASE_DIR, "gui_qt", "qml")
