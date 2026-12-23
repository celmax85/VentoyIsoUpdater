"""
Checker for Windows ISOs.

Windows 10 / 11 (variants "10", "11"): Microsoft has no public download
link (the ISO URL is handed out per session by its download page), so the
user still downloads by hand. But the page states the current release
("Version 25H2") and publishes, in a "Verify your download" table, the
SHA-256 of the ISO for every language: a local Win11_25H2_French_x64.iso
gets a real version check and a real integrity check (its hash must be one
of the published ones — see VersionInfo.known_checksums). Since 26H2 the
file is named after its build instead ("Windows11_Client_x64_fr-fr_26300_
9457.iso"): the release is worked out from the build, and the drive's layout
gives the file the usual name back (Win11_26H2_French_x64.iso).

Windows Server 2025 / 2022 / 2019 (variants "server2025"...): the
Evaluation Center links each language's ISO directly (go.microsoft.com
fwlink -> software-static.download.prss.microsoft.com). The final file has
a cryptic name ("26100.32230.260111-0550.lt_release_svc_refresh_
SERVER_EVAL_x64FRE_fr-fr.iso", or just "SERVER_EVAL_x64FRE_fr-fr.iso" for
2022), so it is saved as "Windows_Server_2025_EVAL_26100.32230_x64_fr-fr.iso":
the product, build and language stay readable on the drive and in Ventoy's
menu. Microsoft publishes no hash for these.
"""

import html
import re
import requests
from typing import Optional
from sources.base import BaseChecker, VersionInfo
from core.logger import logger

UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0",
      "Accept-Language": "en-US,en;q=0.8"}

# Windows Server: base build of each product (the version of a file whose
# name carries no build, like 2022's "SERVER_EVAL_x64FRE_fr-fr.iso")
SERVER_BUILDS = {"server2025": "26100", "server2022": "20348", "server2019": "17763"}
SERVER_YEARS = {"server2025": "2025", "server2022": "2022", "server2019": "2019"}
SERVER_BY_BUILD = {build: variant for variant, build in SERVER_BUILDS.items()}


# Windows 10/11: release of each build, for names that only carry the build
CLIENT_RELEASES = {
    "19041": "20H1", "19042": "20H2", "19043": "21H1", "19044": "21H2", "19045": "22H2",
    "22000": "21H2", "22621": "22H2", "22631": "23H2",
    "26100": "24H2", "26200": "25H2", "26300": "26H2",
}
_CLIENT_NAME = re.compile(
    r"^Windows(10|11)_Client_(x64|x86|arm64)_([a-z]{2,3}(?:-[a-z]{4})?-[a-z]{2})_(\d{5})(?:[._]\d+)?(?=[._ (-])",
    re.IGNORECASE)
# the language names of Microsoft's usual file names (others keep their code)
CLIENT_LANGUAGES = {
    "ar-sa": "Arabic", "bg-bg": "Bulgarian", "cs-cz": "Czech", "da-dk": "Danish", "de-de": "German",
    "el-gr": "Greek", "en-gb": "EnglishInternational", "en-us": "English", "es-es": "Spanish",
    "es-mx": "Spanish_Mexico", "et-ee": "Estonian", "fi-fi": "Finnish", "fr-ca": "FrenchCanadian",
    "fr-fr": "French", "he-il": "Hebrew", "hr-hr": "Croatian", "hu-hu": "Hungarian", "it-it": "Italian",
    "ja-jp": "Japanese", "ko-kr": "Korean", "lt-lt": "Lithuanian", "lv-lv": "Latvian",
    "nb-no": "Norwegian", "nl-nl": "Dutch", "pl-pl": "Polish", "pt-br": "BrazilianPortuguese",
    "pt-pt": "Portuguese", "ro-ro": "Romanian", "ru-ru": "Russian", "sk-sk": "Slovak",
    "sl-si": "Slovenian", "sv-se": "Swedish", "th-th": "Thai", "tr-tr": "Turkish", "uk-ua": "Ukrainian",
    "zh-cn": "Chinese_Simplified", "zh-tw": "Chinese_Traditional",
}


def client_filename(filename: str) -> Optional[str]:
    """"Win11_26H2_French_x64.iso" for a Windows 10/11 ISO named after its
    build; None for any other name or a build not known."""
    m = _CLIENT_NAME.match(filename)
    release = CLIENT_RELEASES.get(m.group(4)) if m else None
    if not release:
        return None
    lang = m.group(3).lower()
    return "Win%s_%s_%s_%s.iso" % (m.group(1), release, CLIENT_LANGUAGES.get(lang, lang), m.group(2).lower())


def server_variant_of(filename: str) -> Optional[str]:
    """"server2025" for a Windows Server ISO, by the year in its name or,
    for Microsoft's own file names, by its build number; None otherwise."""
    m = re.search(r"windows[._ -]?server[._ -]?(20\d\d)", filename, re.IGNORECASE)
    if m:
        return "server" + m.group(1) if "server" + m.group(1) in SERVER_YEARS else None
    if not re.search(r"SERVER_EVAL", filename, re.IGNORECASE):
        return None
    m = re.match(r"(\d{5})\.", filename)
    if m:
        return SERVER_BY_BUILD.get(m.group(1))
    # 2022's evaluation ISO is the only one published without a build
    return "server2022" if re.match(r"SERVER_EVAL_", filename, re.IGNORECASE) else None


def server_filename(variant: str, build: str, lang: str) -> str:
    """The name a Windows Server ISO is saved under."""
    return "Windows_Server_%s_EVAL_%s_x64_%s.iso" % (SERVER_YEARS[variant], build, lang.lower())


def _language_preference() -> str:
    try:
        import core.preferences as prefs
        return "fr-fr" if prefs.get("language") == "fr" else "en-us"
    except Exception:
        return "en-us"


class WindowsChecker(BaseChecker):
    HOMEPAGES = {
        "10": "https://www.microsoft.com/software-download/windows10ISO",
        "11": "https://www.microsoft.com/software-download/windows11",
        "server2025": "https://www.microsoft.com/en-us/evalcenter/download-windows-server-2025",
        "server2022": "https://www.microsoft.com/en-us/evalcenter/download-windows-server-2022",
        "server2019": "https://www.microsoft.com/en-us/evalcenter/download-windows-server-2019",
    }
    # the English page: the hash table and the "Version 25H2" line are parsed
    CONSUMER_PAGES = {
        "10": "https://www.microsoft.com/en-us/software-download/windows10ISO",
        "11": "https://www.microsoft.com/en-us/software-download/windows11",
    }

    @property
    def is_server(self) -> bool:
        return (self.variant or "").startswith("server")

    @property
    def manual(self) -> bool:
        """Windows 10/11: no direct link, the user downloads by hand."""
        return not self.is_server

    # -- Windows 10 / 11 -------------------------------------------------------------------
    def _consumer(self) -> Optional[VersionInfo]:
        variant = self.variant or "11"
        page = self.CONSUMER_PAGES.get(variant)
        if not page:
            return None
        try:
            resp = requests.get(page, timeout=15, headers=UA)
            resp.raise_for_status()
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return None
        return self.parse_consumer_page(resp.text, variant)

    def parse_consumer_page(self, text: str, variant: str) -> Optional[VersionInfo]:
        plain = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text)))
        m = re.search(r"Version (\d{2}H\d)", plain)
        if not m:
            return None
        rows = re.findall(r"<td[^>]*>\s*([^<]*?\d\d-bit)\s*</td>\s*<td[^>]*>\s*([0-9A-Fa-f]{64})\s*</td>",
                          text)
        return VersionInfo(
            version=m.group(1).upper(),
            download_url="",                      # by hand, from Microsoft's page
            filename="",
            checksum_type="sha256",
            known_checksums=[h.lower() for _lang, h in rows],
            manual_verify_url=self.HOMEPAGES.get(variant),
            release_notes_url=self.HOMEPAGES.get(variant),
            variant_label="x64",
        )

    # -- Windows Server --------------------------------------------------------------------
    def _server_links(self) -> list[tuple[str, str]]:
        """[(language "fr-FR", fwlink url)] of the evaluation ISOs (64-bit)."""
        page = self.HOMEPAGES.get(self.variant or "")
        if not page:
            return []
        try:
            resp = requests.get(page, timeout=15, headers=UA)
            resp.raise_for_status()
        except Exception as _exc:
            logger.debug("%s: failed, ignored: %s", __name__, _exc)
            return []
        return self.parse_server_page(resp.text)

    @staticmethod
    def parse_server_page(text: str) -> list[tuple[str, str]]:
        out, seen = [], set()
        for tag in re.findall(r"<a\b[^>]*>", text):
            label = re.search(r'aria-label="[^"]*\bISO 64-bit \(([a-z]{2}-[A-Z]{2})\)"', tag)
            href = re.search(r'\bhref="(https://go\.microsoft\.com/fwlink/[^"]+)"', tag)
            if label and href and label.group(1) not in seen:
                seen.add(label.group(1))
                out.append((label.group(1), html.unescape(href.group(1))))
        return out

    def _resolve(self, lang: str, link: str) -> Optional[VersionInfo]:
        """Follows the fwlink to the ISO itself: its name gives the build."""
        try:
            resp = requests.head(link, timeout=15, allow_redirects=True, headers=UA)
            resp.raise_for_status()
        except Exception as _exc:
            logger.debug("%s: %s not resolved: %s", __name__, link, _exc)
            return None
        final = resp.url
        name = final.rsplit("/", 1)[-1].split("?")[0]
        if not name.lower().endswith(".iso"):
            return None
        # the file's own language: Microsoft's page mislabels some links
        lm = re.search(r"x64FRE_([a-z]{2}-[a-z]{2})\.iso$", name, re.IGNORECASE)
        lang = lm.group(1) if lm else lang
        m = re.match(r"(\d{5}\.\d+)\.", name)
        build = m.group(1) if m else SERVER_BUILDS[self.variant]
        try:
            size = int(resp.headers.get("content-length") or 0)
        except ValueError:
            size = 0
        return VersionInfo(
            version=build,
            download_url=final,
            filename=server_filename(self.variant, build, lang),
            checksum_type=None,
            release_notes_url=self.HOMEPAGES.get(self.variant),
            variant_label=lang,
            size_hint="%.1f GB" % (size / 1024 ** 3) if size else None,
            size_bytes=size or None,
        )

    def _server_versions(self, only_preferred: bool) -> list[VersionInfo]:
        if self.variant not in SERVER_BUILDS:
            return []
        links = self._server_links()
        if not links:
            return []
        pref = _language_preference()
        links.sort(key=lambda kv: (kv[0].lower() != pref, kv[0].lower() != "en-us"))
        if only_preferred:
            links = links[:1]
        return [v for v in (self._resolve(lang, link) for lang, link in links) if v is not None]

    # -- BaseChecker --------------------------------------------------------------------------
    def get_latest_version(self) -> Optional[VersionInfo]:
        if self.is_server:
            versions = self._server_versions(only_preferred=True)
            return versions[0] if versions else None
        return self._consumer()

    def get_all_versions(self) -> list[VersionInfo]:
        if self.is_server:
            return self._server_versions(only_preferred=False)
        latest = self._consumer()
        return [latest] if latest else []

    def parse_local_version(self, filename: str) -> Optional[str]:
        if self.is_server:
            m = re.search(r"(?:^|[_.])(\d{5}\.\d+)(?=[._])", filename) or \
                re.match(r"(\d{5}\.\d+)\.", filename)
            if m:
                return m.group(1)
            variant = server_variant_of(filename)
            m = re.search(r"_EVAL_(\d{5})_", filename)
            if m:
                return m.group(1)
            return SERVER_BUILDS.get(variant or "") if variant == self.variant else None
        # E.g.: Win11_25H2_French_x64.iso -> 25H2
        m = re.search(r"(\d{2}H\d)", filename, re.IGNORECASE)
        if m:
            return m.group(1).upper()
        # Windows11_Client_x64_fr-fr_26300_9457.iso -> 26H2
        m = _CLIENT_NAME.match(filename)
        return CLIENT_RELEASES.get(m.group(4)) if m else None

    def is_outdated(self, local_version: str, latest_version: str) -> bool:
        if self.is_server:
            def key(v):
                return tuple(int(p) for p in re.findall(r"\d+", v))
            return key(local_version) < key(latest_version)
        # "24H2" < "25H2": year then half
        return local_version.upper() < latest_version.upper()

    def get_homepage(self) -> str:
        return self.HOMEPAGES.get(self.variant or "11", "https://microsoft.com")
