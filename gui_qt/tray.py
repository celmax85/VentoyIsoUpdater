"""
System tray icon shown while downloads run (SPEC: "icône de barre système
pendant les téléchargements") and system notifications when a download
finishes or fails. Does nothing where the desktop has no tray.
"""

from PySide6.QtCore import QCoreApplication, QObject
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

import core.preferences as prefs
from core.ventoy_scanner import format_size


def tr(text: str) -> str:
    return QCoreApplication.translate("Main", text)


class TrayNotifier(QObject):
    def __init__(self, downloads, window, parent=None):
        super().__init__(parent)
        self._downloads = downloads
        self._window = window
        self._tray = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self._tray = QSystemTrayIcon(QIcon(QCoreApplication.instance().windowIcon()), self)
        self._menu = QMenu()
        self._show = QAction(self._menu)
        self._show.triggered.connect(self._raise_window)
        self._pause = QAction(self._menu)
        self._pause.triggered.connect(downloads.togglePause)
        self._menu.addAction(self._show)
        self._menu.addAction(self._pause)
        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)
        downloads.changed.connect(self._refresh)
        downloads.finished.connect(self._on_finished)
        downloads.failed.connect(self._on_failed)
        self._refresh()

    def _raise_window(self):
        self._window.show()
        self._window.raise_()
        self._window.requestActivate()

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._raise_window()

    def _refresh(self):
        if self._tray is None:
            return
        cur = self._downloads.current
        active = bool(cur)
        self._tray.setVisible(active and prefs.get("tray_icon"))
        if not active:
            return
        self._show.setText(tr("Ouvrir VentoyIsoUpdater"))
        self._pause.setText(tr("Reprendre") if self._downloads.allPaused else tr("Mettre en pause"))
        if cur["totalBytes"]:
            pct = int(100 * cur["doneBytes"] / cur["totalBytes"])
            self._tray.setToolTip(tr("Téléchargement : %1 · %2 %").replace("%1", cur["name"])
                                  .replace("%2", str(pct)))
        else:
            self._tray.setToolTip(tr("Téléchargement : %1").replace("%1", cur["name"]))

    def _notify(self, title, text, icon=QSystemTrayIcon.MessageIcon.Information):
        if self._tray is None or not prefs.get("notifications"):
            return
        if not self._tray.isVisible():
            self._tray.setVisible(True)
        self._tray.showMessage(title, text, icon, 6000)

    def _on_finished(self, info):
        if info.get("replaces"):
            text = tr("Tu peux supprimer l'ancienne version pour libérer %1.").replace(
                "%1", format_size(int(info.get("replacesBytes") or 0)))
        else:
            text = tr("Le fichier est prêt.")
        self._notify(tr("%1 est sur ta clé").replace("%1", info["name"]), text)

    def _on_failed(self, info):
        self._notify(tr("Téléchargement impossible : %1").replace("%1", info["name"]),
                     info.get("error") or "", QSystemTrayIcon.MessageIcon.Warning)
