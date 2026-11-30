"""
Navigation state of the shell: current page and the welcome screen.

The welcome screen (V2-Accueil) shows while no Ventoy drive is plugged in,
until the user picks "Parcourir les ISO sans clé" (or another way out).
It goes away by itself as soon as a drive is detected.
"""

from PySide6.QtCore import Property, QObject, Signal, Slot

PAGES = ("drive", "add", "customize", "profiles")


class ShellState(QObject):
    changed = Signal()
    pageChanged = Signal()

    def __init__(self, drives=None, parent=None):
        super().__init__(parent)
        self._drives = drives
        self._dismissed = False
        self._page = "drive"
        if drives is not None:
            drives.currentChanged.connect(self.changed)
            drives.readyChanged.connect(self.changed)

    # -- navigation ---------------------------------------------------------
    def _get_page(self):
        return self._page

    def _set_page(self, value):
        if value in PAGES and value != self._page:
            self._page = value
            self.pageChanged.emit()

    page = Property(str, _get_page, _set_page, notify=pageChanged)

    def _get_welcome(self):
        if self._dismissed or self._drives is None:
            return False
        return self._drives.ready and not self._drives.hasDrive

    welcome = Property(bool, _get_welcome, notify=changed)

    def _get_starting(self):
        return self._drives is not None and not self._drives.ready

    starting = Property(bool, _get_starting, notify=changed)

    @Slot(str)
    def leaveWelcome(self, page="add"):
        """Welcome screen -> shell (e.g. "Parcourir les ISO sans clé")."""
        self._dismissed = True
        self.changed.emit()
        self._set_page(page)
