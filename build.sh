#!/usr/bin/env bash
# Builds a standalone Linux executable with PyInstaller
# (options in tools/build.py, shared with build.bat)
# Usage: ./build.sh

set -e

if [ -f ".venv/bin/python" ]; then
    PYTHON=".venv/bin/python"
else
    PYTHON="python3"
fi

echo "==> Installing dependencies..."
$PYTHON -m pip install -q -r requirements.txt pyinstaller

echo "==> Building the Linux executable..."
$PYTHON tools/build.py

echo ""
echo "==> Binary generated: dist/linux/VentoyIsoUpdater"
echo ""
echo "    Available packages:"
echo "    ./package_deb.sh        -> dist/linux/*.deb"
echo "    ./package_rpm.sh        -> dist/linux/*.rpm"
echo "    ./package_appimage.sh   -> dist/linux/*.AppImage"
echo ""
echo "    To install directly:"
echo "    ./install.sh"
