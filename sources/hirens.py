"""
Hiren's BootCD PE — Windows PE diagnostic/recovery tool.
Source: https://www.hirensbootcd.org/download/

The page publishes a single, unversioned file (HBCD_PE_x64.iso) with its
exact size and hashes in a table; the version only appears in a heading
("Hiren's BootCD PE x64 (v1.0.8) - ISO Content"). Downloads are saved as
"Hirens.BootCD.<version>.iso" so the version stays readable on the drive,
and a local HBCD_PE_x64.iso is identified by its size (see identify_local).
"""
import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from core.logger import logger


def _cell(text: str, label: str) -> Optional[str]:
    """Value of the row `label` in the page's download table."""
    m = re.search(
        r"<strong>\s*" + label + r"\s*</strong>\s*</td>\s*<td[^>]*>(.*?)</td>",
        text, re.IGNORECASE | re.DOTALL,
    )
    return re.sub(r"<[^>]+>", " ", m.group(1)).strip() if m else None


class HirensChecker(BaseChecker):
    DL_PAGE = "https://www.hirensbootcd.org/download/"
    BASE = "https://www.hirensbootcd.org"

    def get_latest_version(self) -> Optional[VersionInfo]:
        versions = self.get_all_versions()
        return versions[0] if versions else None

    def get_all_versions(self) -> list[VersionInfo]:
        try:
            resp = requests.get(
                self.DL_PAGE, timeout=10,
                headers={"User-Agent": "Mozilla/5.0"}
            )
            resp.raise_for_status()
            return self._parse(resp.text)
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []

    def _parse(self, text: str) -> list[VersionInfo]:
        m = re.search(r'href="([^"]*?(?:Hirens\.BootCD\.[\d.]+|HBCD_PE_x64)\.iso)"', text, re.IGNORECASE)
        if not m:
            return []
        url = m.group(1)
        if not url.startswith("http"):
            url = self.BASE + "/" + url.lstrip("/")

        v = (re.search(r"Hiren'?s BootCD PE x64 \(v([\d.]+)\)", text, re.IGNORECASE)
             or re.search(r"Hirens\.BootCD\.([\d.]+)\.iso", url, re.IGNORECASE))
        if not v:
            return []
        version = v.group(1).rstrip(".")

        size_bytes = None
        size_txt = _cell(text, "Filesize") or ""
        sm = re.search(r"\((\d+)\s*bytes\)", size_txt)
        if sm:
            size_bytes = int(sm.group(1))
        hm = re.search(r"\b([0-9a-fA-F]{64})\b", _cell(text, "ISO SHA-256") or "")

        return [VersionInfo(
            version=version,
            download_url=url,
            filename=f"Hirens.BootCD.{version}.iso",
            checksum=hm.group(1).lower() if hm else None,
            checksum_type="sha256",
            variant_label="PE x64",
            release_notes_url="https://www.hirensbootcd.org/",
            size_hint=size_txt.split("(")[0].strip() or None,
            size_bytes=size_bytes,
        )]

    def parse_local_version(self, filename: str) -> Optional[str]:
        m = re.search(r"Hirens\.BootCD\.(\d+(?:\.\d+)*)", filename, re.IGNORECASE)
        return m.group(1) if m else None

    def identify_local(self, filename: str, size_bytes: int,
                       latest: Optional[VersionInfo]) -> Optional[str]:
        """HBCD_PE_x64.iso (the name it is published under) carries no
        version: the exact size published for the current release tells
        whether it is that one. Any other size is an older release under
        the same name: "" (older, exact version unknown)."""
        if latest is None or not latest.size_bytes or not size_bytes:
            return None
        if not re.fullmatch(r"HBCD_PE_x64(?:_\d+)?\.iso", filename, re.IGNORECASE):
            return None
        return latest.version if size_bytes == latest.size_bytes else ""
