"""
The app's two sounds (SPEC: fin de téléchargement, erreur — rien d'autre),
each one switched on or off in Personnaliser → L'application → Sons.

  - "done":  a download is ready (DownloadQueue.finished);
  - "error": a download failed, the drive creation failed, or the app shows
             an error message (QML calls play("error") from the toast).

Two errors within a second make one sound. Played by the system, without
Qt Multimedia (not in PySide6-Essentials, and it would ship FFmpeg for two
short sounds): winsound on Windows, afplay on macOS, pw-play / paplay /
aplay on Linux. Without any of them the app just stays silent.
"""

import os
import shutil
import subprocess
import sys
import time

from PySide6.QtCore import QObject, Slot

import core.preferences as prefs
from gui_qt.paths import ASSETS_DIR

SOUNDS_DIR = os.path.join(ASSETS_DIR, "sounds")
PREF = {"done": "sound_done", "error": "sound_error"}
MIN_GAP = 1.0     # seconds between two identical sounds
VOLUME = 0.6

# Linux players, first found wins: (program, arguments before the file)
LINUX_PLAYERS = (
    ("pw-play", ["--volume", str(VOLUME)]),                    # PipeWire
    ("paplay", ["--volume", str(int(65536 * VOLUME))]),       # PulseAudio
    ("aplay", ["-q"]),                                         # ALSA
)


def system_player(platform=None, which=shutil.which):
    """Returns play(path) for this system, or None when nothing can play a WAV."""
    platform = platform or sys.platform
    if platform.startswith("win"):
        try:
            import winsound
        except ImportError:
            return None
        return lambda path: winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    if platform == "darwin":
        cmd = which("afplay")
        args = ["-v", str(VOLUME)]
    else:
        cmd, args = None, []
        for name, extra in LINUX_PLAYERS:
            cmd = which(name)
            if cmd:
                args = extra
                break
    if not cmd:
        return None

    def play(path):
        try:
            subprocess.Popen([cmd, *args, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass
    return play


class Sounds(QObject):
    def __init__(self, downloads=None, creator=None, parent=None, clock=time.monotonic, player=None):
        """player(kind) replaces the system player (tests)."""
        super().__init__(parent)
        self._clock = clock
        self._last: dict[str, float] = {}
        self.played: list[str] = []          # for tests
        self._player = player
        self._system = None if player is not None else system_player()
        if downloads is not None:
            downloads.finished.connect(lambda _info: self.play("done"))
            downloads.failed.connect(lambda _info: self.play("error"))
        if creator is not None and hasattr(creator, "failed"):
            creator.failed.connect(lambda *_a: self.play("error"))

    def _emit(self, kind):
        now = self._clock()
        if now - self._last.get(kind, -1e9) < MIN_GAP:
            return
        self._last[kind] = now
        self.played.append(kind)
        if self._player is not None:
            self._player(kind)
        elif self._system is not None:
            path = os.path.join(SOUNDS_DIR, kind + ".wav")
            if os.path.isfile(path):
                self._system(path)

    @Slot(str)
    def play(self, kind):
        """Plays the sound if the user left it on."""
        if kind in PREF and prefs.get(PREF[kind]) is not False:
            self._emit(kind)

    @Slot(str)
    def preview(self, kind):
        """Plays it whatever the setting (switching it on lets you hear it)."""
        if kind in PREF:
            self._last.pop(kind, None)
            self._emit(kind)
