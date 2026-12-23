"""Tests for the Qt interface shell (gui_qt/), step 1 of the redesign."""

import glob
import os
import re
import sys
from unittest.mock import patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

pytest.importorskip("PySide6.QtQuick")

from PySide6.QtCore import QByteArray, QObject, QtMsgType, qInstallMessageHandler  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

from gui_qt import i18n, icons  # noqa: E402
from gui_qt.bridge.workers import wait_for_tasks  # noqa: E402
from gui_qt.paths import FONTS_DIR, QML_DIR  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture
def isolated_prefs(tmp_path):
    prefs_dir = tmp_path / "config"
    with patch("core.preferences._PREFS_DIR", prefs_dir), \
         patch("core.preferences._PREFS_FILE", prefs_dir / "prefs.json"):
        import core.preferences as prefs
        yield prefs


@pytest.fixture(scope="module")
def qapp():
    return QGuiApplication.instance() or QGuiApplication([])


# --- icons -------------------------------------------------------------------

class TestIcons:
    @pytest.mark.parametrize("name", sorted(icons.ICONS))
    def test_every_icon_is_valid_svg(self, qapp, name):
        assert QSvgRenderer(QByteArray(icons.svg_markup(name, "0f766e"))).isValid()

    def test_parse_icon_id(self):
        assert icons.parse_icon_id("usb/0f766e") == ("usb", "0f766e")
        assert icons.parse_icon_id("usb/#ABC") == ("usb", "ABC")

    def test_parse_icon_id_rejects_bad_colour(self):
        # Colours end up inside SVG markup: anything that isn't hex is dropped.
        assert icons.parse_icon_id('usb/"><script>') == ("usb", "15181d")
        assert icons.parse_icon_id("usb") == ("usb", "15181d")

    def test_unknown_icon_raises(self):
        with pytest.raises(KeyError):
            icons.svg_markup("nope")

    def test_qml_only_uses_known_icons(self):
        used = set()
        for path in glob.glob(os.path.join(QML_DIR, "**", "*.qml"), recursive=True):
            used |= set(re.findall(r'iconName: "(\w+)"', open(path, encoding="utf-8").read()))
            used |= set(re.findall(r'Icon \{[^}]*name: "(\w+)"', open(path, encoding="utf-8").read()))
        assert used, "no icon found in QML: regex out of date?"
        assert used <= set(icons.ICONS), used - set(icons.ICONS)


# --- i18n --------------------------------------------------------------------

class TestI18n:
    def test_french_is_source(self):
        assert i18n.translate_text("Ma clé", "fr") == "Ma clé"

    def test_english(self):
        assert i18n.translate_text("Ma clé", "en") == "My drive"

    def test_missing_entry_falls_back_to_french(self):
        assert i18n.translate_text("Texte inconnu", "en") == "Texte inconnu"

    def test_translator(self):
        tr = i18n.DictTranslator("en")
        assert not tr.isEmpty()
        assert tr.translate("Main", "Personnaliser") == "Customize"
        assert tr.translate("Main", "Texte inconnu") is None
        tr.lang = "fr"
        assert tr.translate("Main", "Personnaliser") is None

    def test_every_qml_string_has_an_english_translation(self):
        found = set()
        for path in glob.glob(os.path.join(QML_DIR, "**", "*.qml"), recursive=True):
            found |= set(re.findall(r'qsTr\("((?:[^"\\]|\\.)*)"\)', open(path, encoding="utf-8").read()))
        tray = open(os.path.join(ROOT, "gui_qt", "tray.py"), encoding="utf-8").read()
        found |= set(re.findall(r'\btr\("((?:[^"\\]|\\.)*)"\)', tray))
        missing = sorted(found - set(i18n.TRANSLATIONS["en"]))
        assert not missing, missing

    def test_placeholders_are_kept(self):
        for fr, en in i18n.TRANSLATIONS["en"].items():
            assert re.findall(r"%\d", fr) == re.findall(r"%\d", en), fr


# --- settings ----------------------------------------------------------------

class TestSettings:
    def test_defaults(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        assert s.appearance == "system"
        assert s.textScale == "normal"
        assert s.textFactor == 1.0
        assert s.animationsEnabled is True
        assert s.sidebarCollapsed is False

    def test_changes_are_persisted(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        s.appearance = "dark"
        s.textScale = "xlarge"
        s.language = "en"
        s.toggleSidebar()
        s.animations = False
        stored = isolated_prefs.load()
        assert stored["appearance"] == "dark"
        assert stored["text_scale"] == "xlarge"
        assert stored["language"] == "en"
        assert stored["sidebar_collapsed"] is True
        assert stored["animations"] is False
        again = Settings(reduced_motion=False)
        assert again.appearance == "dark" and again.textFactor == 1.25

    def test_invalid_values_are_ignored(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        s.appearance = "purple"
        s.textScale = "huge"
        s.language = "de"
        assert (s.appearance, s.textScale, s.language) == ("system", "normal", "fr")

    def test_invalid_stored_values_fall_back(self, qapp, isolated_prefs):
        isolated_prefs.save({**isolated_prefs.load(), "appearance": 3, "text_scale": "x"})
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        assert s.appearance == "system" and s.textScale == "normal"

    def test_catppuccin_palette(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        assert s.palette == "default" and s.paletteLight == {} and s.paletteDark == {}
        hits = []
        s.paletteChanged.connect(lambda: hits.append(1))
        s.palette = "catppuccin"
        assert s.paletteLight["surface"] == "#eff1f5"            # Latte base
        assert s.paletteDark["surface"] == "#1e1e2e"             # Mocha base
        s.catppuccinFlavor = "frappe"
        s.catppuccinAccent = "blue"
        s.catppuccinAccent = "orange"                            # unknown: ignored
        assert s.paletteDark["surface"] == "#303446" and s.paletteDark["accentbg"] == "#8caaee"
        assert len(hits) == 3
        again = Settings(reduced_motion=False)
        assert (again.palette, again.catppuccinFlavor, again.catppuccinAccent) == ("catppuccin", "frappe", "blue")

    def test_system_reduced_motion_wins(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=True)
        assert s.animations is True
        assert s.animationsEnabled is False

    def test_change_signal(self, qapp, isolated_prefs):
        from gui_qt.settings import Settings
        s = Settings(reduced_motion=False)
        hits = []
        s.appearanceChanged.connect(lambda: hits.append(1))
        s.appearance = "light"
        s.appearance = "light"  # unchanged: no second signal
        assert hits == [1]


# --- shell state -------------------------------------------------------------

class TestShellState:
    def _drives(self, qapp, has_drive, ready=True):
        from PySide6.QtCore import QObject, Signal

        class Drives(QObject):
            currentChanged = Signal()
            readyChanged = Signal()

            def __init__(self):
                super().__init__()
                self.hasDrive, self.ready = has_drive, ready

        return Drives()

    def test_welcome_when_no_drive(self, qapp):
        from gui_qt.shell import ShellState
        sh = ShellState(self._drives(qapp, has_drive=False))
        assert sh.welcome and not sh.starting

    def test_no_welcome_while_first_scan_runs(self, qapp):
        from gui_qt.shell import ShellState
        sh = ShellState(self._drives(qapp, has_drive=False, ready=False))
        assert not sh.welcome and sh.starting

    def test_no_welcome_with_a_drive(self, qapp):
        from gui_qt.shell import ShellState
        assert not ShellState(self._drives(qapp, has_drive=True)).welcome

    def test_welcome_follows_plug_and_unplug(self, qapp):
        from gui_qt.shell import ShellState
        drives = self._drives(qapp, has_drive=False)
        sh = ShellState(drives)
        hits = []
        sh.changed.connect(lambda: hits.append(sh.welcome))
        drives.hasDrive = True
        drives.currentChanged.emit()
        assert hits[-1] is False

    def test_leave_welcome(self, qapp):
        from gui_qt.shell import ShellState
        sh = ShellState(self._drives(qapp, has_drive=False))
        sh.leaveWelcome("add")
        assert not sh.welcome and sh.page == "add"

    def test_unknown_page_is_ignored(self, qapp):
        from gui_qt.shell import ShellState
        sh = ShellState(self._drives(qapp, has_drive=True))
        sh.page = "nowhere"
        assert sh.page == "drive"


# --- bundled resources ---------------------------------------------------------

class TestResources:
    def test_fonts_are_bundled_and_load(self, qapp):
        from gui_qt.app import FONT_FILES, load_fonts
        for name in FONT_FILES:
            assert os.path.isfile(os.path.join(FONTS_DIR, name)), name
        families = load_fonts()
        assert "Inter" in families
        assert "JetBrains Mono" in families

    def test_new_logo_is_in_assets(self):
        for name in ("logo.svg", "icon.png", "icon_512.png", "icon.ico"):
            assert os.path.isfile(os.path.join(ROOT, "assets", name)), name
        renderer = QSvgRenderer(os.path.join(ROOT, "assets", "logo.svg"))
        assert renderer.isValid()


# --- QML smoke test ----------------------------------------------------------

@pytest.fixture
def no_system_access():
    """No drive detection on the test machine (it may auto-mount drives) and
    no logo downloads."""
    with patch("gui_qt.bridge.drives.find_ventoy_drives", return_value=[]), \
         patch("gui_qt.bridge.distros.download_logo", return_value=(False, "offline")):
        yield


class TestQmlLoads:
    """Loads Main.qml offscreen and fails on any QML warning or error."""

    @pytest.mark.parametrize("args", [
        [],
        ["--demo", "--page", "drive", "--theme", "dark"],
        ["--demo", "--page", "add", "--lang", "en", "--collapsed"],
        ["--demo", "--page", "customize", "--theme", "light"],
        ["--demo", "--page", "profiles"],
        ["--demo", "--page", "drive", "--select", "2", "--iso", "1", "--lang", "en"],
        ["--demo", "--page", "drive", "--update-all", "--theme", "dark"],
    ])
    def test_main_window_loads_without_warnings(self, qapp, isolated_prefs, no_system_access, args):
        from gui_qt.app import Application

        messages = []

        def handler(mode, context, message):
            if mode != QtMsgType.QtDebugMsg:
                messages.append(message)

        previous = qInstallMessageHandler(handler)
        try:
            ui = Application(["gui_qt", *args])
            assert ui.window is not None
            # let detection, scan and (demo) checks run so every state renders
            for _ in range(4):
                wait_for_tasks(qapp)
            ui.window.close()
            ui.session._cancel_hash()      # the automatic integrity check
            ui.downloads.cancel_all()      # --update-all: stop the fake downloads
            wait_for_tasks(qapp)
            ui.engine.deleteLater()
            qapp.processEvents()
        finally:
            qInstallMessageHandler(previous)
        relevant = [m for m in messages if "qml" in m.lower() or "file://" in m]
        assert not relevant, "\n".join(relevant)


def overflowing_items(window):
    """Visible items that stick out of the window (left/right), or out of
    the area their nearest clipping parent shows (a page's scroll area, a
    list…). Items with no clipping parent must also fit vertically (a
    dialog taller than the window)."""
    from PySide6.QtCore import QPointF
    W, H = window.width(), window.height()
    out = []

    def walk(item, box, clipped):
        if item.clip():
            p = item.mapToScene(QPointF(0, 0))
            mine = (p.x(), p.x() + item.width())
            box = mine if box is None else (max(box[0], mine[0]), min(box[1], mine[1]))
        for child in item.childItems():
            check(child, box, clipped or item.clip())
            walk(child, box, clipped or item.clip())

    def check(item, box, clipped):
        if not item.isVisible() or item.opacity() == 0 or item.width() <= 0 or item.height() <= 0:
            return
        left, right = box if box else (0, W)
        left, right = max(left, 0), min(right, W)
        if right - left < 4:
            return
        p = item.mapToScene(QPointF(0, 0))
        horizontal = p.x() < left - 1 or p.x() + item.width() > right + 1
        vertical = not clipped and (p.y() < -1 or p.y() + item.height() > H + 1)
        if horizontal or vertical:
            out.append("%s x=%d..%d y=%d..%d %r" % (
                item.metaObject().className().split("_QML")[0], p.x(), p.x() + item.width(),
                p.y(), p.y() + item.height(), item.property("text") or ""))

    walk(window.contentItem(), None, False)
    return out


class TestEverythingFits:
    """At the smallest window size, in both languages and with the largest
    text, no element of any page is out of view."""

    @pytest.mark.parametrize("page", ["drive", "add", "customize", "profiles"])
    @pytest.mark.parametrize("variant", [("fr", "normal", "boot"), ("en", "xlarge", "app")])
    def test_smallest_window(self, qapp, isolated_prefs, no_system_access, page, variant):
        from gui_qt.app import Application
        lang, scale, tab = variant
        ui = Application(["gui_qt", "--demo", "--page", page, "--lang", lang, "--size", "720x560"])
        try:
            win = ui.window
            assert (win.minimumWidth(), win.minimumHeight()) == (720, 560)
            ui.settings.textScale = scale
            win.setProperty("customizeTab", tab)
            from PySide6.QtTest import QTest
            for _ in range(3):
                wait_for_tasks(qapp)
            QTest.qWait(300)        # layouts are polished when a frame is drawn
            bad = overflowing_items(win)
            assert not bad, "\n".join(bad)
        finally:
            ui.window.close()
            ui.session._cancel_hash()
            ui.downloads.cancel_all()
            wait_for_tasks(qapp)
            ui.engine.deleteLater()
            qapp.processEvents()


@pytest.mark.skipif(sys.version_info >= (3, 12),
                    reason="bools are immortal from Python 3.12: their reference count means nothing")
def test_bool_signals_keep_their_references(qapp):
    """PySide6 6.12.0 drops a reference to True/False each time a bool
    signal is emitted: under Python 3.11 (bools not immortal) the app
    aborts after a few thousand emissions ("bool_dealloc"). That version is
    excluded in requirements.txt; this catches it, or the same bug in
    another release, before it reaches users."""
    from PySide6.QtCore import QObject, Signal

    class Emitter(QObject):
        flag = Signal(bool)

    e = Emitter()
    received = []
    e.flag.connect(received.append)
    before = sys.getrefcount(True)
    for _ in range(200):
        e.flag.emit(True)
    assert len(received) == 200
    received.clear()
    assert sys.getrefcount(True) >= before
