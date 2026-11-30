"""
Builds the standalone executable with PyInstaller (one file, no console),
for the system it runs on:

    dist/linux/VentoyIsoUpdater         (Linux)
    dist/windows/VentoyIsoUpdater.exe   (Windows)

Called by build.sh / build.bat after they install the dependencies; can be
run directly:  python tools/build.py

What goes in: the Qt Quick interface (gui_qt/qml), the fonts, sounds,
logos and icons (assets/), the distribution catalogue (data/), and every
checker of sources/ (loaded by name, so PyInstaller can't see them). The
QML plugins of Qt are collected by PyInstaller's PySide6 hooks.
"""

import glob
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME = "VentoyIsoUpdater"

# Qt modules the app never uses: kept out so the binary stays small even
# when a full PySide6 (with the add-ons) is installed.
EXCLUDES = [
    "tkinter", "customtkinter",
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebEngineQuick", "PySide6.QtWebView",
    "PySide6.Qt3DCore", "PySide6.Qt3DRender", "PySide6.QtQuick3D", "PySide6.QtCharts",
    "PySide6.QtDataVisualization", "PySide6.QtGraphs", "PySide6.QtPdf", "PySide6.QtLocation",
    "PySide6.QtPositioning", "PySide6.QtBluetooth", "PySide6.QtNfc", "PySide6.QtSensors",
    "PySide6.QtSerialPort", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDesigner",
    "PySide6.QtHelp", "PySide6.QtUiTools", "PySide6.QtTextToSpeech", "PySide6.QtSpatialAudio",
    "PySide6.QtRemoteObjects", "PySide6.QtScxml", "PySide6.QtStateMachine", "PySide6.QtHttpServer",
]


def pyinstaller_args(platform=sys.platform, root=ROOT):
    """Absolute paths everywhere: the spec file is written in build/."""
    windows = platform.startswith("win")
    sep = ";" if windows else ":"

    def at(*parts):
        return os.path.join(root, *parts)

    args = [
        "--noconfirm", "--clean", "--onefile", "--windowed",
        "--name", NAME,
        "--icon", at("assets", "icon.ico" if windows else "icon.png"),
        "--add-data", at("data", "distros.json") + sep + "data",
        "--add-data", at("assets") + sep + "assets",
        "--add-data", at("gui_qt", "qml") + sep + "gui_qt/qml",
        "--hidden-import", "packaging.version",
        "--distpath", at("dist", "windows" if windows else "linux"),
        "--workpath", at("build"),
        "--specpath", at("build"),
    ]
    for path in sorted(glob.glob(at("sources", "*.py"))):
        mod = os.path.splitext(os.path.basename(path))[0]
        if mod != "__init__":
            args += ["--hidden-import", f"sources.{mod}"]
    for mod in EXCLUDES:
        args += ["--exclude-module", mod]
    return args + [at("main.py")]


def main():
    import PyInstaller.__main__
    args = pyinstaller_args()
    PyInstaller.__main__.run(args)
    exe = os.path.join(args[args.index("--distpath") + 1], NAME + (".exe" if sys.platform.startswith("win") else ""))
    print(f"\n==> {exe} ({os.path.getsize(exe) / 1024 ** 2:.0f} Mo)")


if __name__ == "__main__":
    main()
