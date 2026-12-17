"""
Tails OS — Privacy/anonymity OS. Source: tails.net

The download goes through download.tails.net, which redirects (302) to a
real mirror — the old "tails.net/torrents/files/<file>" path used here
pointed to an HTML page (directory listing), not the file itself.

The site's install API (install/v2/…/latest.json) gives the version and,
for the .iso and the .img, the size, the SHA-256 and the URL. An OpenPGP
signature (.sig) is published too; this project doesn't verify those, so
`manual_verify_url` points to the official procedure.
"""
import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from core.logger import logger

_MANUAL_VERIFY_URL = "https://tails.net/install/linux/index.en.html"


class TailsChecker(BaseChecker):
    DOWNLOAD_URL = "https://tails.net/install/download/"
    DOWNLOAD_BASE = "https://download.tails.net/tails/stable/"
    INSTALL_API = "https://tails.net/install/v2/Tails/amd64/stable/latest.json"

    def _version_info(self, version: str) -> VersionInfo:
        filename = f"tails-amd64-{version}.iso"
        return VersionInfo(
            version=version,
            download_url=f"{self.DOWNLOAD_BASE}tails-amd64-{version}/{filename}",
            filename=filename,
            release_notes_url=f"https://tails.net/news/version_{version.replace('.', '_')}/",
            variant_label="Live USB",
            manual_verify_url=_MANUAL_VERIFY_URL,
        )

    def parse_install_api(self, data: dict) -> Optional[VersionInfo]:
        for inst in data.get("installations", []):
            version = inst.get("version")
            for path in inst.get("installation-paths", []):
                files = path.get("target-files") or []
                if not version or path.get("type") != "iso" or len(files) != 1:
                    continue
                info = self._version_info(version)
                info.download_url = files[0].get("url") or info.download_url
                info.checksum = files[0].get("sha256")
                info.checksum_type = "sha256" if info.checksum else None
                info.size_bytes = files[0].get("size")
                return info
        return None

    def get_latest_version(self) -> Optional[VersionInfo]:
        # Attempt 1: JSON API
        try:
            resp = requests.get(self.INSTALL_API, timeout=10)
            resp.raise_for_status()
            info = self.parse_install_api(resp.json())
            if info:
                return info
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)

        # Attempt 2: scrape the download page
        try:
            resp = requests.get(
                self.DOWNLOAD_URL,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            resp.raise_for_status()
            m = re.search(r"tails-amd64-([\d.]+)\.(?:iso|img)", resp.text)
            if m:
                return self._version_info(m.group(1))
            versions = re.findall(r"Tails[\s_-]+([\d.]+)", resp.text)
            if versions:
                return self._version_info(sorted(set(versions), reverse=True)[0])
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)

        return None

    def get_all_versions(self) -> list[VersionInfo]:
        latest = self.get_latest_version()
        return [latest] if latest else []

    def parse_local_version(self, filename: str) -> Optional[str]:
        m = re.search(r"tails(?:-amd64)?-(\d+\.\d+(?:\.\d+)?)", filename, re.IGNORECASE)
        return m.group(1) if m else None
