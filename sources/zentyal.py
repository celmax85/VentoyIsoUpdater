"""
Version checker for Zentyal.
Source: https://download.zentyal.com/ (directory listing, with a ".md5" file
per ISO). SourceForge, used before, only has old releases.
"""

import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from sources._checksum import fetch_gnu_hashsum
from core.logger import logger


class ZentyalChecker(BaseChecker):
    BASE_URL = "https://download.zentyal.com/"

    def get_latest_version(self) -> Optional[VersionInfo]:
        versions = self.get_all_versions()
        return versions[0] if versions else None

    def get_all_versions(self) -> list[VersionInfo]:
        try:
            resp = requests.get(
                self.BASE_URL,
                timeout=10,
                headers={"User-Agent": "Mozilla/5.0"}
            )
            resp.raise_for_status()
            matches = re.findall(
                r"(zentyal-(\d+(?:\.\d+)*)-[^\"'\s<>]*amd64\.iso)\b",
                resp.text, re.IGNORECASE
            )
            seen = set()
            results = []
            for filename, version in matches:
                if filename in seen:
                    continue
                seen.add(filename)
                dl_url = self.BASE_URL + filename
                checksum = fetch_gnu_hashsum(dl_url + ".md5", filename, hex_len=32)
                results.append(VersionInfo(
                    version=version,
                    download_url=dl_url,
                    filename=filename,
                    checksum=checksum,
                    checksum_type="md5",
                    variant_label="Development",
                ))
            from packaging.version import Version
            results.sort(key=lambda x: Version(x.version), reverse=True)
            return results
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []

    def parse_local_version(self, filename: str) -> Optional[str]:
        m = re.search(r"zentyal-(\d+(?:\.\d+)*)", filename, re.IGNORECASE)
        return m.group(1) if m else None
