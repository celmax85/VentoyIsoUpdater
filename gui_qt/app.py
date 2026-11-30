"""
Bootstrap of the Qt Quick interface.

    python -m gui_qt [--demo] [--theme light|dark] [--lang fr|en]
                     [--page drive|add|customize|profiles] [--collapsed]
                     [--size 1280x800] [--screenshot out.png]

--demo builds the sample situation of the mockups from real objects
(temporary folders as drives, offline version check, see gui_qt/demo.py);
--drive FOLDER also treats a folder as a Ventoy drive (real scan, real
online check); --screenshot renders the window, saves it and quits
(used to review each redesign step). --theme/--lang/--collapsed only
apply to this run and are not saved in the preferences.
"""

import argparse
import os
import sys

from PySide6.QtCore import QThreadPool, QTimer, QUrl
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle

from core import i18n as core_i18n
from gui_qt.bridge.distros import DistroCatalog
from gui_qt.bridge.addisos import AddIsos
from gui_qt.bridge.creator import DriveCreator
from gui_qt.bridge.search import Search
from gui_qt.sounds import Sounds
from gui_qt.bridge.theme_editor import ThemeEditor, ThemePreviewProvider
from gui_qt.bridge.downloads import DownloadQueue
from gui_qt.bridge.drives import DriveManager
from gui_qt.bridge.profiles import ProfileManager
from gui_qt.bridge.session import DriveSession
from gui_qt.bridge.workers import cancel_all
from gui_qt.i18n import DictTranslator
from gui_qt.icons import IconProvider
from gui_qt.paths import ASSETS_DIR, BASE_DIR, FONTS_DIR, QML_DIR
from gui_qt.settings import Settings
from gui_qt.shell import PAGES, ShellState

FONT_FILES = (
    "Inter-Regular.ttf", "Inter-Medium.ttf", "Inter-SemiBold.ttf", "Inter-Bold.ttf",
    "JetBrainsMono-Regular.ttf", "JetBrainsMono-Medium.ttf",
)


def read_app_version() -> str:
    """Version from pyproject.toml (single source of truth)."""
    try:
        import tomllib

        with open(os.path.join(BASE_DIR, "pyproject.toml"), "rb") as f:
            return tomllib.load(f)["project"]["version"]
    except Exception:
        return "1.3.0"


def load_fonts() -> list[str]:
    """Registers the bundled fonts; returns the families that loaded."""
    families: set[str] = set()
    for name in FONT_FILES:
        font_id = QFontDatabase.addApplicationFont(os.path.join(FONTS_DIR, name))
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    return sorted(families)


def parse_args(argv):
    p = argparse.ArgumentParser(prog="gui_qt", description="VentoyIsoUpdater (Qt)")
    p.add_argument("--demo", action="store_true", help="sample situation of the mockups")
    p.add_argument("--drive", action="append", default=[], metavar="FOLDER",
                   help="treat FOLDER as a Ventoy drive (repeatable)")
    p.add_argument("--select", type=int, default=0, help="drive to open first (1-based)")
    p.add_argument("--iso", type=int, default=-1, help="ISO selected in Ma clé (0-based)")
    p.add_argument("--theme", choices=("light", "dark", "system"))
    p.add_argument("--lang", choices=("fr", "en"))
    p.add_argument("--page", choices=PAGES)
    p.add_argument("--create", action="store_true", help="open the \"Créer une clé\" wizard")
    p.add_argument("--collapsed", action="store_true", help="start with the sidebar reduced")
    p.add_argument("--update-all", action="store_true",
                   help="demo/screenshots: start updating every outdated ISO once checked")
    p.add_argument("--size", default="", help="window size, e.g. 1280x800")
    p.add_argument("--screenshot", default="", help="save a PNG of the window and quit")
    return p.parse_known_args(argv)[0]


def isolate_demo_preferences():
    """--demo works on a copy of the preferences in a temporary folder: its
    fake drives, names and downloads never end up in the real settings."""
    import shutil
    import tempfile
    from pathlib import Path
    import core.preferences as prefs
    tmp = Path(tempfile.mkdtemp(prefix="ventoyisoupdater-demo-prefs-"))
    if prefs._PREFS_FILE.is_file():
        shutil.copy(prefs._PREFS_FILE, tmp / "prefs.json")
    prefs._PREFS_DIR, prefs._PREFS_FILE = tmp, tmp / "prefs.json"
    import atexit
    atexit.register(shutil.rmtree, tmp, True)


class Application:
    """Owns the Qt objects so they outlive main() for tests too."""

    def __init__(self, argv=None):
        argv = list(sys.argv if argv is None else argv)
        self.args = parse_args(argv[1:])

        if self.args.demo:
            isolate_demo_preferences()
        QQuickStyle.setStyle("Basic")  # fully restylable controls
        # QApplication (not QGuiApplication): needed by the system tray icon
        self.app = QApplication.instance() or QApplication(argv)
        self.app.setApplicationName("VentoyIsoUpdater")
        self.app.setOrganizationName("VentoyIsoUpdater")
        self.app.setApplicationVersion(read_app_version())
        self.app.setWindowIcon(QIcon(os.path.join(ASSETS_DIR, "icon.png")))
        # Wayland: ties the window to VentoyIsoUpdater.desktop (icon in the dock)
        self.app.setDesktopFileName("VentoyIsoUpdater")

        self.font_families = load_fonts()
        base = QFont("Inter")
        base.setPixelSize(14)
        base.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
        self.app.setFont(base)

        # The engine is created first and owns the objects exposed to QML:
        # Qt destroys the QML tree before the engine's children, so no
        # binding ever re-evaluates against an already freed object.
        self.engine = QQmlApplicationEngine()
        self.settings = Settings(parent=self.engine)
        overrides = {
            "appearance": self.args.theme,
            "language": self.args.lang,
        }
        for key, value in overrides.items():
            if value:  # this run only: don't write the preference
                setattr(self.settings, "_" + key, value)
        if self.args.collapsed:
            self.settings._sidebar_collapsed = True

        self._build_backends()
        self.shell = ShellState(self.drives, parent=self.engine)
        if self.args.page:
            self.shell.leaveWelcome(self.args.page)

        self.translator = DictTranslator(self.settings.language, parent=self.engine)
        core_i18n.set_language(self.settings.language)
        self.app.installTranslator(self.translator)

        self.engine.addImageProvider("icon", IconProvider())
        ctx = self.engine.rootContext()
        ctx.setContextProperty("settings", self.settings)
        ctx.setContextProperty("shell", self.shell)
        ctx.setContextProperty("drives", self.drives)
        ctx.setContextProperty("session", self.session)
        ctx.setContextProperty("profiles", self.profiles)
        ctx.setContextProperty("downloads", self.downloads)
        ctx.setContextProperty("addIsos", self.add_isos)
        ctx.setContextProperty("creator", self.creator)
        ctx.setContextProperty("themeEditor", self.theme_editor)
        ctx.setContextProperty("search", self.search)
        ctx.setContextProperty("sounds", self.sounds)
        self.engine.addImageProvider("themepreview", ThemePreviewProvider(self.theme_editor))
        ctx.setContextProperty("appVersion", self.app.applicationVersion())
        ctx.setContextProperty("assetsUrl", QUrl.fromLocalFile(ASSETS_DIR + os.sep).toString())
        self.settings.languageChanged.connect(self._on_language_changed)

        self.engine.load(QUrl.fromLocalFile(os.path.join(QML_DIR, "Main.qml")))
        self.window = self.engine.rootObjects()[0] if self.engine.rootObjects() else None
        self.tray = None
        if self.window is not None and not self.args.screenshot:
            from gui_qt.tray import TrayNotifier
            self.tray = TrayNotifier(self.downloads, self.window, parent=self.engine)
        if self.window is not None and self.args.size:
            w, _, h = self.args.size.lower().partition("x")
            self.window.setProperty("width", int(w))
            self.window.setProperty("height", int(h))

    def _build_backends(self):
        """Real objects wired to core/; --demo only swaps their data sources."""
        self.demo = None
        detect, checker, hasher, names, profiles_path, fetch = None, None, None, None, "", None
        latest = all_versions = None
        creator_kw = {}
        if self.args.demo:
            from gui_qt.demo import Demo
            self.demo = Demo()
            detect, checker, names = self.demo.detect, self.demo.check, self.demo.names
            hasher, fetch = self.demo.hash, self.demo.fetch
            latest, all_versions = self.demo.latest, self.demo.all_versions
            creator_kw = {"scan": self.demo.usb_scan, "prepare": self.demo.ventoy_prepare,
                          "install": self.demo.ventoy_install, "mount": lambda _d: None}
            profiles_path = self.demo.profiles_path
        self.catalog = DistroCatalog(parent=self.engine)
        self.drives = DriveManager(detect=detect, extra_folders=self.args.drive,
                                   default_names=names, watch=not self.args.screenshot,
                                   parent=self.engine)
        self.downloads = DownloadQueue(fetch=fetch, parent=self.engine)
        self.session = DriveSession(self.catalog, self.drives, checker=checker,
                                    hasher=hasher, downloads=self.downloads, parent=self.engine)
        self.profiles = ProfileManager(self.session, path=profiles_path, parent=self.engine,
                                       catalog=self.catalog, downloads=self.downloads,
                                       all_versions=all_versions)
        self.add_isos = AddIsos(self.catalog, self.session, self.downloads, self.profiles,
                                latest=latest, all_versions=all_versions, parent=self.engine)
        self.profiles.add_isos = self.add_isos
        self.theme_editor = ThemeEditor(self.session, language=lambda: self.settings.language,
                                        parent=self.engine)
        self.creator = DriveCreator(self.drives, self.session, self.add_isos, self.profiles,
                                    self.catalog, parent=self.engine, **creator_kw)
        self.sounds = Sounds(self.downloads, self.creator, parent=self.engine)
        self.search = Search(self.settings, self.session, self.drives, self.catalog, self.add_isos,
                             self.profiles, self.downloads, parent=self.engine)
        if self.args.create:
            self.creator.start()
        if self.args.update_all:
            self.session.resultsChanged.connect(self.session.updateAll)
        if self.args.select > 0:
            self.drives.readyChanged.connect(lambda: self.drives.select(self.args.select - 1))
        if self.args.iso >= 0:
            self.session.resultsChanged.connect(lambda: self.session.select(self.args.iso))
        self.drives.rescan()

    def _on_language_changed(self):
        self.translator.lang = self.settings.language
        core_i18n.set_language(self.settings.language)
        self.engine.retranslate()

    def screenshot(self, path: str, delay_ms: int = 1800, max_wait_ms: int = 90000):
        """Saves the window once the drive check is over (or max_wait_ms)."""
        waited = [0]

        def grab():
            if (self.session.busy or self.drives.scanning) and waited[0] < max_wait_ms:
                waited[0] += 500
                QTimer.singleShot(500, grab)
                return
            QTimer.singleShot(400, shoot)   # let the last frame render

        def shoot():
            self.window.grabWindow().save(path)
            print(f"Screenshot: {path}")
            self.app.quit()

        QTimer.singleShot(delay_ms, grab)

    def run(self) -> int:
        if self.window is None:
            return 1
        if self.args.screenshot:
            self.screenshot(self.args.screenshot)
        code = self.app.exec()
        self.downloads.cancel_all()
        cancel_all()
        QThreadPool.globalInstance().waitForDone(3000)
        return code


def main(argv=None) -> int:
    return Application(argv).run()
