"""
Distribution metadata for the UI: config from data/distros.json, logo
file, and a colour per distribution (used by the segmented space gauge
and the row swatches).

Nothing is hard-coded per distribution: the logo is looked up in the
drive's theme (icons/<grub_class>.png), then in assets/logos/, then in the
user cache (downloaded once in the background from `logo_url`), and the
colour is the dominant colour of that logo.
"""

import hashlib
import os
import threading
from typing import Optional

from PySide6.QtCore import QObject, QStandardPaths, Qt, QUrl, Signal, Slot

from core.downloader import download_logo
from core.logger import logger
from core.ventoy_scanner import load_distros_db
from gui_qt.bridge.workers import run_task
from gui_qt.paths import ASSETS_DIR

# Fallback colours (teal family first) when a logo is missing or grey.
FALLBACK_COLORS = (
    "#0f766e", "#2563eb", "#7c3aed", "#db2777", "#ea580c",
    "#ca8a04", "#16a34a", "#0891b2", "#4f46e5", "#be123c",
)
UNKNOWN_COLOR = "#8a929d"


def fallback_color(key: str) -> str:
    digest = hashlib.sha1((key or "?").encode("utf-8")).digest()
    return FALLBACK_COLORS[digest[0] % len(FALLBACK_COLORS)]


def dominant_color(path: str) -> Optional[str]:
    """Most saturated frequent colour of an image (opaque pixels only),
    as "#rrggbb", or None if the image is greyscale/unreadable."""
    try:
        from PIL import Image

        img = Image.open(path).convert("RGBA")
        img.thumbnail((48, 48))
        buckets: dict[tuple, list] = {}
        # get_flattened_data: Pillow ≥ 13.1 (getdata goes away in Pillow 14)
        pixels = img.get_flattened_data() if hasattr(img, "get_flattened_data") else img.getdata()
        for r, g, b, a in pixels:
            if a < 200:
                continue
            mx, mn = max(r, g, b), min(r, g, b)
            if mx < 40 or mx - mn < 40:     # too dark or too grey
                continue
            key = (r // 32, g // 32, b // 32)
            acc = buckets.setdefault(key, [0, 0, 0, 0])
            acc[0] += r; acc[1] += g; acc[2] += b; acc[3] += 1
        if not buckets:
            return None
        r, g, b, n = max(buckets.values(), key=lambda v: v[3])
        return "#{:02x}{:02x}{:02x}".format(r // n, g // n, b // n)
    except Exception:
        return None


def logo_cache_dir() -> str:
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)
    if not base:
        base = os.path.join(os.path.expanduser("~"), ".cache", "ventoyisoupdater")
    return os.path.join(base, "logos")


class DistroCatalog(QObject):
    """Read access to distros.json + logos/colours, shared by the models."""

    logosChanged = Signal()   # a logo finished downloading: refresh views
    _fetchRequested = Signal(dict)   # may be emitted from any thread

    def __init__(self, db: Optional[dict] = None, cache_dir: Optional[str] = None,
                 fetch_logos: bool = True, parent=None):
        super().__init__(parent)
        try:
            self.db = db if db is not None else load_distros_db()
        except (OSError, ValueError) as exc:
            logger.error("distros.json unavailable: %s", exc)
            self.db = {"distros": []}
        self._by_id = {d["id"]: d for d in self.db.get("distros", []) if "id" in d}
        self.cache_dir = cache_dir or logo_cache_dir()
        self.fetch_logos = fetch_logos
        self._colors: dict[str, str] = {}
        self._fetching: set[str] = set()
        self._lock = threading.Lock()
        # logo_path() is also called from background threads (ISO scan):
        # downloads are always started from this object's (UI) thread.
        self._fetchRequested.connect(self._start_fetch, Qt.ConnectionType.QueuedConnection)

    def get(self, distro_id: Optional[str]) -> dict:
        return self._by_id.get(distro_id or "", {})

    @property
    def count(self) -> int:
        return len(self._by_id)

    # -- logos ------------------------------------------------------------------
    def logo_path(self, distro_id: Optional[str], icons_dir: Optional[str] = None) -> str:
        """Local logo file for a distribution ("" if none yet; a background
        download is started when the source has a remote logo)."""
        cfg = self.get(distro_id)
        if not cfg:
            return ""
        candidates = []
        if icons_dir and cfg.get("grub_class"):
            from core.grub_theme import find_file
            on_drive = find_file(icons_dir, cfg["grub_class"] + ".png")
            if on_drive:
                candidates.append(on_drive)
        logo_file = cfg.get("logo_filename") or ""
        if logo_file and os.path.basename(logo_file) == logo_file:
            candidates.append(os.path.join(ASSETS_DIR, "logos", logo_file))
            candidates.append(os.path.join(self.cache_dir, logo_file))
        # "local:Pop!OS.png": a logo shipped under another name in assets/logos
        url = cfg.get("logo_url") or ""
        local = url[len("local:"):] if url.startswith("local:") else ""
        if local and os.path.basename(local) == local:
            candidates.append(os.path.join(ASSETS_DIR, "logos", local))
        for path in candidates:
            if os.path.isfile(path):
                return path
        self._fetch_logo(cfg)
        return ""

    def logo_url(self, distro_id: Optional[str], icons_dir: Optional[str] = None) -> str:
        path = self.logo_path(distro_id, icons_dir)
        return QUrl.fromLocalFile(path).toString() if path else ""

    def _fetch_logo(self, cfg: dict) -> None:
        url = cfg.get("logo_url") or ""
        logo_file = cfg.get("logo_filename") or ""
        if not self.fetch_logos or not url or not logo_file or url.startswith("local:"):
            return
        with self._lock:
            if logo_file in self._fetching:
                return
            self._fetching.add(logo_file)
        self._fetchRequested.emit(cfg)

    @Slot(dict)
    def _start_fetch(self, cfg: dict) -> None:
        url, logo_file = cfg["logo_url"], cfg["logo_filename"]
        dest = os.path.join(self.cache_dir, logo_file)

        def job(_ctx):
            ok, err = download_logo(url, dest)
            if not ok:
                logger.debug("Logo %s not fetched: %s", logo_file, err)
            return ok

        def done(ok):
            if ok:
                self._colors.pop(cfg.get("id", ""), None)
                self.logosChanged.emit()

        run_task(job, on_done=done)

    # -- colours ------------------------------------------------------------------
    def color(self, distro_id: Optional[str], icons_dir: Optional[str] = None) -> str:
        if not distro_id or distro_id not in self._by_id:
            return UNKNOWN_COLOR
        if distro_id not in self._colors:
            path = self.logo_path(distro_id, icons_dir)
            color = dominant_color(path) if path else None
            if color is None:
                if not path:      # logo may still arrive: don't cache the fallback
                    return fallback_color(distro_id)
                color = fallback_color(distro_id)
            self._colors[distro_id] = color
        return self._colors[distro_id]
