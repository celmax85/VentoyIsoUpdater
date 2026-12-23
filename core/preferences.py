"""
Persistent application preferences.
Stored in ~/.config/ventoyisoupdater/prefs.json
"""

import json
import os
from pathlib import Path

_PREFS_DIR = Path.home() / ".config" / "ventoyisoupdater"
_PREFS_FILE = _PREFS_DIR / "prefs.json"

_DEFAULTS: dict = {
    "download_folder": "",          # default download folder (empty = Ventoy drive)
    "stable_only": True,            # filter to stable versions only
    "check_on_startup": False,      # check for updates on startup
    "last_drive": "",               # last selected mount point
    "window_geometry": "",          # main window geometry
    "language": "fr",               # UI language: "fr" or "en"
    # --- Qt interface (gui_qt/) ---------------------------------------------
    "appearance": "system",         # "system", "light" or "dark"
    "text_scale": "normal",         # "normal", "large" or "xlarge"
    "animations": True,             # False = no transitions (also off if the OS asks)
    "sidebar_collapsed": False,     # sidebar reduced to icons
    "drive_names": {},              # volume id -> name chosen by the user
    "last_drive_id": "",            # volume id of the last selected drive
    "download_rate_limit": 0,       # bytes per second, 0 = unlimited
    "notifications": True,          # system notifications (downloads)
    "tray_icon": True,              # tray icon while downloads run
    "auto_resume": True,            # retry downloads cut by the network
    "sound_done": True,             # short sound when a download is ready
    "sound_error": True,            # discreet sound on errors
    "rename_dismissed": {},         # drive id -> files whose readable name was declined
    "layout_dismissed": {},         # drive id -> app version whose "update the drive" was declined
    "palette": "default",           # "default" or "catppuccin"
    "catppuccin_flavor": "mocha",   # dark flavour: "frappe", "macchiato" or "mocha" (light = Latte)
    "catppuccin_accent": "mauve",   # accent colour of the Catppuccin palette
}


def load() -> dict:
    """Loads preferences from the file. Returns the defaults if absent."""
    try:
        with open(_PREFS_FILE, encoding="utf-8") as f:
            stored = json.load(f)
        prefs = dict(_DEFAULTS)
        prefs.update({k: v for k, v in stored.items() if k in _DEFAULTS})
        return prefs
    except (FileNotFoundError, json.JSONDecodeError):
        return dict(_DEFAULTS)


def save(prefs: dict) -> None:
    """Saves preferences to the file."""
    try:
        _PREFS_DIR.mkdir(parents=True, exist_ok=True)
        with open(_PREFS_FILE, "w", encoding="utf-8") as f:
            json.dump(prefs, f, indent=2, ensure_ascii=False)
    except OSError:
        pass


def get(key: str):
    """Shortcut: reads a single key."""
    return load().get(key, _DEFAULTS.get(key))


def set_key(key: str, value) -> None:
    """Shortcut: updates a single key and saves."""
    if key not in _DEFAULTS:
        return
    prefs = load()
    prefs[key] = value
    save(prefs)
