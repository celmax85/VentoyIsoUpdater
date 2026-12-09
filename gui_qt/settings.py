"""
Application settings exposed to QML (appearance, colour palette, text size, animations,
language, sidebar state), persisted through core/preferences.py.
"""

import os
import subprocess
import sys

from PySide6.QtCore import Property, QObject, Signal, Slot

import core.preferences as prefs
from gui_qt import palettes
from gui_qt.i18n import SUPPORTED_LANGUAGES

APPEARANCES = ("system", "light", "dark")
TEXT_SCALES = {"normal": 1.0, "large": 1.125, "xlarge": 1.25}


def system_prefers_reduced_motion() -> bool:
    """Best-effort read of the OS 'reduce animations' setting."""
    try:
        if sys.platform.startswith("win"):
            import ctypes

            value = ctypes.c_bool(True)
            SPI_GETCLIENTAREAANIMATION = 0x1042
            ok = ctypes.windll.user32.SystemParametersInfoW(
                SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(value), 0
            )
            return bool(ok) and not value.value
        if sys.platform == "darwin":
            out = subprocess.run(
                ["defaults", "read", "com.apple.universalaccess", "reduceMotion"],
                capture_output=True, text=True, timeout=2,
            )
            return out.stdout.strip() == "1"
        if os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION"):
            out = subprocess.run(
                ["gsettings", "get", "org.gnome.desktop.interface", "enable-animations"],
                capture_output=True, text=True, timeout=2,
            )
            return out.stdout.strip() == "false"
    except (OSError, subprocess.SubprocessError, AttributeError, ValueError):
        pass
    return False


class Settings(QObject):
    appearanceChanged = Signal()
    paletteChanged = Signal()
    textScaleChanged = Signal()
    animationsChanged = Signal()
    languageChanged = Signal()
    sidebarCollapsedChanged = Signal()

    def __init__(self, parent=None, reduced_motion: bool | None = None):
        super().__init__(parent)
        p = prefs.load()
        self._appearance = p.get("appearance") if p.get("appearance") in APPEARANCES else "system"
        self._palette = p.get("palette") if p.get("palette") in palettes.PALETTES else "default"
        self._flavor = p.get("catppuccin_flavor") if p.get("catppuccin_flavor") in palettes.DARK_FLAVORS \
            else "mocha"
        self._accent = p.get("catppuccin_accent") if p.get("catppuccin_accent") in palettes.ACCENTS \
            else "mauve"
        self._tokens = palettes.palette_tokens(self._palette, self._flavor, self._accent)
        self._text_scale = p.get("text_scale") if p.get("text_scale") in TEXT_SCALES else "normal"
        self._animations = bool(p.get("animations", True))
        self._language = p.get("language") if p.get("language") in SUPPORTED_LANGUAGES else "fr"
        self._sidebar_collapsed = bool(p.get("sidebar_collapsed", False))
        self._reduced_motion = (
            system_prefers_reduced_motion() if reduced_motion is None else reduced_motion
        )

    # -- appearance ---------------------------------------------------------
    def _get_appearance(self):
        return self._appearance

    def _set_appearance(self, value):
        if value in APPEARANCES and value != self._appearance:
            self._appearance = value
            prefs.set_key("appearance", value)
            self.appearanceChanged.emit()

    appearance = Property(str, _get_appearance, _set_appearance, notify=appearanceChanged)

    # -- colour palette (gui_qt/palettes.py) -----------------------------------
    def _set_pref(self, attr, key, value, allowed):
        if value in allowed and value != getattr(self, attr):
            setattr(self, attr, value)
            prefs.set_key(key, value)
            self._tokens = palettes.palette_tokens(self._palette, self._flavor, self._accent)
            self.paletteChanged.emit()

    palette = Property(str, lambda self: self._palette,
                       lambda self, v: self._set_pref("_palette", "palette", v, palettes.PALETTES),
                       notify=paletteChanged)
    catppuccinFlavor = Property(str, lambda self: self._flavor,
                                lambda self, v: self._set_pref("_flavor", "catppuccin_flavor", v,
                                                               palettes.DARK_FLAVORS),
                                notify=paletteChanged)
    catppuccinAccent = Property(str, lambda self: self._accent,
                                lambda self, v: self._set_pref("_accent", "catppuccin_accent", v,
                                                               palettes.ACCENTS),
                                notify=paletteChanged)
    # Theme.qml's tokens in light / dark mode ({} = the app's own design)
    paletteLight = Property("QVariantMap", lambda self: dict(self._tokens[0]), notify=paletteChanged)
    paletteDark = Property("QVariantMap", lambda self: dict(self._tokens[1]), notify=paletteChanged)
    accentSwatches = Property("QVariantMap", lambda self: {k: list(v) for k, v in palettes.SWATCHES.items()},
                              constant=True)

    # -- text size ----------------------------------------------------------
    def _get_text_scale(self):
        return self._text_scale

    def _set_text_scale(self, value):
        if value in TEXT_SCALES and value != self._text_scale:
            self._text_scale = value
            prefs.set_key("text_scale", value)
            self.textScaleChanged.emit()

    textScale = Property(str, _get_text_scale, _set_text_scale, notify=textScaleChanged)

    def _get_text_factor(self):
        return TEXT_SCALES[self._text_scale]

    textFactor = Property(float, _get_text_factor, notify=textScaleChanged)

    # -- animations ---------------------------------------------------------
    def _get_animations(self):
        return self._animations

    def _set_animations(self, value):
        value = bool(value)
        if value != self._animations:
            self._animations = value
            prefs.set_key("animations", value)
            self.animationsChanged.emit()

    animations = Property(bool, _get_animations, _set_animations, notify=animationsChanged)

    def _get_reduced_motion(self):
        return self._reduced_motion

    systemReducedMotion = Property(bool, _get_reduced_motion, constant=True)

    def _get_animations_enabled(self):
        return self._animations and not self._reduced_motion

    animationsEnabled = Property(bool, _get_animations_enabled, notify=animationsChanged)

    # -- language -----------------------------------------------------------
    def _get_language(self):
        return self._language

    def _set_language(self, value):
        if value in SUPPORTED_LANGUAGES and value != self._language:
            self._language = value
            prefs.set_key("language", value)
            self.languageChanged.emit()

    language = Property(str, _get_language, _set_language, notify=languageChanged)

    # -- sidebar ------------------------------------------------------------
    def _get_sidebar_collapsed(self):
        return self._sidebar_collapsed

    def _set_sidebar_collapsed(self, value):
        value = bool(value)
        if value != self._sidebar_collapsed:
            self._sidebar_collapsed = value
            prefs.set_key("sidebar_collapsed", value)
            self.sidebarCollapsedChanged.emit()

    sidebarCollapsed = Property(
        bool, _get_sidebar_collapsed, _set_sidebar_collapsed, notify=sidebarCollapsedChanged
    )

    @Slot()
    def toggleSidebar(self):
        self._set_sidebar_collapsed(not self._sidebar_collapsed)

    # -- simple on/off preferences (Personnaliser → L'application) --------------------
    flagsChanged = Signal()

    def _flag(key, default=True, notify=flagsChanged):
        def get(self):
            value = prefs.get(key)
            return default if value is None else bool(value)

        def set_(self, value):
            if bool(value) != get(self):
                prefs.set_key(key, bool(value))
                self.flagsChanged.emit()
        return Property(bool, get, set_, notify=notify)

    soundDone = _flag("sound_done")
    soundError = _flag("sound_error")
    autoResume = _flag("auto_resume")
    notifications = _flag("notifications")
    trayIcon = _flag("tray_icon")
    del _flag
