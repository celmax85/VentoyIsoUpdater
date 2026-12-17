"""
Nobara Project — Gaming-optimized Fedora.
Source: https://nobaraproject.org/download.html

The download button no longer points to GitHub releases (no ISO assets
there anymore) but builds its link from data-iso/data-url attributes
embedded in the page itself (nobara-images.nobaraproject.org). Each ISO
has a data-sha attribute and a "<iso>.sha256sum" sidecar. Images are rebuilt
under the same release number: the version is "<release>-<build date>".
"""
import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo, share_release_hashes
from sources._checksum import fetch_sha256sums
from core.logger import logger


class NobaraChecker(BaseChecker):
    DOWNLOAD_PAGE = "https://nobaraproject.org/download.html"

    def get_latest_version(self) -> Optional[VersionInfo]:
        versions = self.get_all_versions()
        return versions[0] if versions else None

    def get_all_versions(self) -> list[VersionInfo]:
        try:
            resp = requests.get(
                self.DOWNLOAD_PAGE, timeout=10,
                headers={"User-Agent": "Mozilla/5.0"},
            )
            resp.raise_for_status()
            matches = re.findall(
                r'data-iso="(Nobara-(\d+)-([\w-]+?)-(\d{4}-\d\d-\d\d)\.iso)"\s+'
                r'(?:data-sha="([0-9a-f]{64})"\s+)?data-url="([^"]+)"',
                resp.text, re.IGNORECASE
            )
            results = []
            seen = set()
            for filename, release, edition, date, sha, url in matches:
                if filename in seen:
                    continue
                seen.add(filename)
                checksum = sha.lower() or fetch_sha256sums(url + ".sha256sum", filename)
                results.append(VersionInfo(
                    version=f"{release}-{date}",
                    download_url=url,
                    filename=filename,
                    checksum=checksum,
                    checksum_type="sha256",
                    variant_label=edition,
                ))
            # the newest first, the plain desktop before the Steam editions
            results.sort(key=lambda x: x.variant_label not in ("Desktop", "Official"))
            results.sort(key=lambda x: x.version, reverse=True)
            return share_release_hashes(results)
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []

    def parse_local_version(self, filename: str) -> Optional[str]:
        m = re.search(r"Nobara-(\d+)(?:-.*?(\d{4}-\d\d-\d\d))?", filename, re.IGNORECASE)
        return "-".join(p for p in m.groups() if p) if m else None
