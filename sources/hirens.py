"""
Hiren's BootCD PE — Windows PE diagnostic/recovery tool.
Source: https://www.hirensbootcd.org/download/

The page links a single file (/files/HBCD_PE_x64.iso) with its exact size
and SHA-256; the version appears in a heading. Two page layouts are read:
  - up to v1.0.8: "Hiren's BootCD PE x64 (v1.0.8) - ISO Content" and a
    <table> of <strong>label</strong> rows;
  - from v2.0.0: "<h2>Hiren's BootCD PE x64 v2.0.0</h2>" and a <dl> of
    <dt>label</dt><dd>value</dd> (size written "4,146,921,472 bytes"); the
    link then redirects to a mirror as HBCD_PE_x64_v2.0.0.iso.
Downloads are saved as "Hirens.BootCD.<version>.iso" so the version stays
readable on the drive. A local HBCD_PE_x64_v<version>.iso carries its
version; a plain HBCD_PE_x64.iso is identified by its size (identify_local).
"""
import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from core.logger import logger


_VERSION = r"(\d+(?:\.\d+)*)"
# Local names that carry the version: ours, and the mirrors' (v2.0.0 on)
_LOCAL_VERSION = re.compile(r"(?:Hirens\.BootCD\.|HBCD_PE_x64_v)" + _VERSION, re.IGNORECASE)


def _cell(text: str, *labels: str) -> Optional[str]:
    """Value of the first row named in `labels`, in the page's download
    table (<strong>label</strong></td><td>value) or list (<dt>label</dt><dd>value)."""
    for label in labels:
        m = (re.search(r"<strong>\s*" + label + r"\s*</strong>\s*</td>\s*<td[^>]*>(.*?)</td>",
                       text, re.IGNORECASE | re.DOTALL)
             or re.search(r"<dt[^>]*>\s*" + label + r"\s*</dt>\s*<dd[^>]*>(.*?)</dd>",
                          text, re.IGNORECASE | re.DOTALL))
        if m:
            return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", m.group(1))).strip()
    return None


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
        m = re.search(r'href="([^"]*?(?:Hirens\.BootCD\.[\d.]+|HBCD_PE_x64(?:_v[\d.]+)?)\.iso)"',
                      text, re.IGNORECASE)
        if not m:
            return []
        url = m.group(1)
        if not url.startswith("http"):
            url = self.BASE + "/" + url.lstrip("/")

        # "Hiren's BootCD PE x64 (v1.0.8)" (old page) or "... x64 v2.0.0" (new);
        # the apostrophe may be written &#039; or &rsquo;
        v = (re.search(r"Hiren(?:'|&#0?39;|&rsquo;|\u2019)?s BootCD PE x64\s*\(?\s*v" + _VERSION,
                       text, re.IGNORECASE)
             or _LOCAL_VERSION.search(url)
             or _LOCAL_VERSION.search(_cell(text, "File ?name") or ""))
        if not v:
            return []
        version = v.group(1)

        size_bytes = None
        size_txt = _cell(text, "File ?size") or ""
        sm = re.search(r"\(([\d,.\s\u00a0]+?)\s*bytes\)", size_txt, re.IGNORECASE)
        if sm:
            digits = re.sub(r"\D", "", sm.group(1))
            size_bytes = int(digits) if digits else None
        hm = re.search(r"\b([0-9a-fA-F]{64})\b", _cell(text, "ISO SHA-256", "SHA-256") or "")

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
        m = _LOCAL_VERSION.search(filename)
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
