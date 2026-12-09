"""
Bazzite — Fedora-based gaming distro.
Source: download.bazzite.gg (direct download, stable filename)

The official site (bazzite.gg) is a JS page ("image picker") that lists no
static URL in its HTML; the real links are built by its script
(content/themes/betheme-child/script121.js) following the pattern:
  https://download.bazzite.gg/<image>-stable-amd64.iso
  https://download.bazzite.gg/<image>-stable-amd64.iso-CHECKSUM
The GitHub releases (ublue-os/bazzite) are no longer usable: they are now
"testing" builds with no ISO attached. The filename contains no version —
the file's "Last-Modified" date is used instead, and a file on the drive
(bazzite-stable-amd64.iso) is identified by its exact size (Content-Length).
"""
import re
from datetime import datetime
from typing import Optional
import requests
from sources.base import BaseChecker, VersionInfo
from sources._checksum import fetch_sha256sums
from core.logger import logger

_VARIANT_IMAGE = {
    None:   "bazzite",
    "deck": "bazzite-deck",
}
_BASE = "https://download.bazzite.gg/"


class BazziteChecker(BaseChecker):

    def get_latest_version(self) -> Optional[VersionInfo]:
        versions = self.get_all_versions()
        return versions[0] if versions else None

    def get_all_versions(self) -> list[VersionInfo]:
        imagename = _VARIANT_IMAGE.get(self.variant, f"bazzite-{self.variant}" if self.variant else "bazzite")
        filename = f"{imagename}-stable-amd64.iso"
        url = _BASE + filename
        try:
            r = requests.head(url, timeout=10, allow_redirects=True)
            if r.status_code != 200:
                return []
            version = "latest"
            lm = r.headers.get("Last-Modified")
            if lm:
                try:
                    version = datetime.strptime(lm, "%a, %d %b %Y %H:%M:%S %Z").strftime("%Y.%m.%d")
                except ValueError:
                    pass
            try:
                size = int(r.headers.get("Content-Length") or 0)
            except ValueError:
                size = 0
            checksum = fetch_sha256sums(url + "-CHECKSUM", filename)
            return [VersionInfo(
                version=version,
                download_url=url,
                filename=filename,
                checksum=checksum,
                checksum_type="sha256",
                variant_label=imagename,
                size_bytes=size,
            )]
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []

    def parse_local_version(self, filename: str) -> Optional[str]:
        # a dated copy someone renamed (bazzite-stable-amd64-2025.10.18.iso);
        # the published name carries none
        m = re.search(r"bazzite.*?-v?(\d+(?:\.\d+)*)\.iso$", filename, re.IGNORECASE)
        return m.group(1) if m else None

    def identify_local(self, filename: str, size_bytes: int,
                       latest: Optional[VersionInfo]) -> Optional[str]:
        """bazzite-stable-amd64.iso (always the same name): the same size
        as the file published now means it is that build; any other size
        is an older one ("": older, date unknown)."""
        if latest is None or not latest.size_bytes or not size_bytes:
            return None
        if not re.fullmatch(r"bazzite(?:-[a-z]+)*-stable-amd64(?:_\d+)?\.iso", filename, re.IGNORECASE):
            return None
        return latest.version if size_bytes == latest.size_bytes else ""
