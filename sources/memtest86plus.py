"""
Version checker for Memtest86+ (open source): https://www.memtest.org/
(the GitHub releases at memtest86plus/memtest86plus have no ISO asset,
just source code).

The ISO is only published zipped ("mt86plus_<v>_x86_64.iso.zip"), with
the zip's SHA-256 in sha256sum.txt. The download is unwrapped to a .iso
(core.downloader), so checking the integrity of the file on the drive
needs the hash of the image inside the zip: the zip is small (~350 KB),
so it is fetched once per version, verified against the published hash,
and the inner image hashed (see _image_checksum).

PassMark's Memtest86 (memtest86.com) is a different, closed product whose
USB/ISO zips hold several files: it is not offered here.
"""

import hashlib
import io
import re
import threading
import zipfile
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from sources._checksum import fetch_sha256sums
from core.logger import logger

_IMAGE_HASHES: dict = {}     # zip url -> sha256 of the image inside (verified zip only)
_LOCK = threading.Lock()
MAX_ZIP = 16 * 1024 * 1024   # never pull more than this to hash the inner image


def _image_checksum(url: str, zip_sha256: Optional[str]) -> Optional[str]:
    """SHA-256 of the single .iso inside the zip at `url`, or None. Only
    computed from a zip whose own hash matches the published one."""
    if not zip_sha256:
        return None
    with _LOCK:
        if url in _IMAGE_HASHES:
            return _IMAGE_HASHES[url]
    digest = None
    try:
        resp = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        data = resp.content
        if len(data) <= MAX_ZIP and hashlib.sha256(data).hexdigest() == zip_sha256.lower():
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                members = [n for n in z.namelist() if not n.endswith("/")]
                if len(members) == 1 and members[0].lower().endswith((".iso", ".img")):
                    h = hashlib.sha256()
                    with z.open(members[0]) as f:
                        for block in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(block)
                    digest = h.hexdigest()
    except Exception as _exc:
        logger.debug("%s: inner image hash unavailable: %s", __name__, _exc)
        return None
    with _LOCK:
        _IMAGE_HASHES[url] = digest
    return digest


class Memtest86PlusChecker(BaseChecker):
    MEMTEST_ORG_URL = "https://www.memtest.org/"

    def get_latest_version(self) -> Optional[VersionInfo]:
        versions = self.get_all_versions()
        return versions[0] if versions else None

    def get_all_versions(self) -> list[VersionInfo]:
        # The homepage always references the latest stable version's links
        try:
            resp = requests.get(
                self.MEMTEST_ORG_URL, timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            resp.raise_for_status()
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []
        m = re.search(
            r'href="(/download/(v[\d.]+)/(mt86plus_[\d.]+_x86_64\.iso\.zip))"',
            resp.text
        )
        if not m:
            return []
        path, ver_dir, filename = m.group(1), m.group(2), m.group(3)
        version = ver_dir.lstrip("v")
        url = self.MEMTEST_ORG_URL.rstrip("/") + path
        sums = f"{self.MEMTEST_ORG_URL}download/{ver_dir}/sha256sum.txt"
        # sha256sum.txt lists "v9.10/<file>" in recent releases, the bare
        # file name in older ones
        checksum = (fetch_sha256sums(sums, f"{ver_dir}/{filename}")
                    or fetch_sha256sums(sums, filename))
        return [VersionInfo(
            version=version,
            download_url=url,
            filename=filename,
            checksum=checksum,
            checksum_type="sha256",
            image_checksum=_image_checksum(url, checksum),
            variant_label="Memtest86+",
            release_notes_url="https://github.com/memtest86plus/memtest86plus/releases",
        )]

    def parse_local_version(self, filename: str) -> Optional[str]:
        m = re.search(r"(?:memtest86\+?[_-]?|mt86plus_)(\d+(?:\.\d+)*)", filename, re.IGNORECASE)
        return m.group(1) if m else None
