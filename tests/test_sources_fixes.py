"""Hiren's BootCD PE, Memtest86+ and Windows checkers (offline: requests is
mocked), the version check that uses them, the catalogue entries they rely
on, and the default pictures of the boot menu editor."""

import hashlib
import io
import json
import os
import re
import sys
import zipfile
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from core import grub_theme as gt  # noqa: E402
from core.ventoy_scanner import IsoEntry, match_distro  # noqa: E402
from core.version_checker import UpdateStatus, _check_one, is_manual  # noqa: E402
from sources import memtest86plus  # noqa: E402
from sources.base import VersionInfo, drive_checksum  # noqa: E402
from sources.hirens import HirensChecker  # noqa: E402
from sources.memtest86plus import Memtest86PlusChecker  # noqa: E402
from sources.windows import WindowsChecker, server_filename, server_variant_of  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")
DB = json.load(open(os.path.join(ROOT, "data", "distros.json"), encoding="utf-8"))
BY_ID = {d["id"]: d for d in DB["distros"]}


def response(text="", content=b"", url="", headers=None, status=200):
    r = MagicMock()
    r.text, r.content, r.url, r.status_code = text, content, url, status
    r.headers = headers or {}
    r.raise_for_status = MagicMock()
    return r


def iso(filename, distro_id, size=1024):
    e = IsoEntry(filename=filename, path="/mnt/" + filename, folder="/", size_bytes=size)
    match_distro(e, DB)
    assert e.distro_id == distro_id, (filename, e.distro_id)
    return e


# --- Hiren's BootCD PE ------------------------------------------------------------

HIRENS_PAGE = """
<span>Hiren's BootCD PE x64 (v1.0.8) - ISO Content</span>
<table><tbody>
<tr><td class="c"><strong>Filename</strong></td>
<td class="c"><a href="https://www.hirensbootcd.org/files/HBCD_PE_x64.iso">HBCD_PE_x64.iso</a></td></tr>
<tr><td class="c"><strong>Filesize</strong></td><td class="c">3.06 GB (3291686912 bytes)</td></tr>
<tr><td class="c"><strong>ISO SHA-256</strong></td>
<td class="c">8C4C670C9C84D6C4B5A9C32E0AA5A55D8C23DE851D259207D54679EA774C2498</td></tr>
</tbody></table>"""


class TestHirens:
    def latest(self):
        with patch("sources.hirens.requests.get", return_value=response(HIRENS_PAGE)):
            return HirensChecker().get_latest_version()

    def test_version_size_and_hash_from_the_page(self):
        v = self.latest()
        assert v.version == "1.0.8" and v.size_bytes == 3291686912
        assert v.download_url == "https://www.hirensbootcd.org/files/HBCD_PE_x64.iso"
        assert v.filename == "Hirens.BootCD.1.0.8.iso"          # saved with its version
        assert v.checksum == "8c4c670c9c84d6c4b5a9c32e0aa5a55d8c23de851d259207d54679ea774c2498"

    def test_downloaded_name_is_recognized_without_trailing_dot(self):
        e = iso("Hirens.BootCD.1.0.8.iso", "hirens")
        assert e.local_version == "1.0.8"

    @pytest.mark.parametrize("size,status,version", [
        (3291686912, UpdateStatus.UP_TO_DATE, "1.0.8"),     # the published file
        (3000000000, UpdateStatus.OUTDATED, None),          # an older one, same name
    ])
    def test_unversioned_file_identified_by_its_size(self, size, status, version):
        e = iso("HBCD_PE_x64.iso", "hirens", size)
        with patch("sources.hirens.requests.get", return_value=response(HIRENS_PAGE)):
            res = _check_one(e, DB)
        assert res.status == status and res.iso.local_version == version


# Page layout from v2.0.0: version in an <h2>, a <dl> list, size with commas,
# and the link redirects to a mirror as HBCD_PE_x64_v2.0.0.iso
HIRENS_PAGE_V2 = """
<meta name="description" content="Download Hiren&#039;s BootCD PE x64: ISO size, SHA-256 checksum">
<h2>Hiren's BootCD PE x64 v2.0.0</h2>
<dl>
<dt>File name</dt><dd class="dl-file-row"><a class="dl-file" href="/files/HBCD_PE_x64.iso"><code>HBCD_PE_x64_v2.0.0.iso</code></a></dd>
<dt>File size</dt><dd>3.86 GB (4,146,921,472 bytes)</dd>
<dt>SHA-256</dt><dd><span class="hash"><code id="sha256">16403cdecbb4450452fca4eb6e3aecd3ca5299a430bbac0c31df2e68a990e07c</code><button>Copy</button></span></dd>
</dl>"""


class TestHirensV2:
    def latest(self):
        with patch("sources.hirens.requests.get", return_value=response(HIRENS_PAGE_V2)):
            return HirensChecker().get_latest_version()

    def test_new_page_layout(self):
        v = self.latest()
        assert v.version == "2.0.0" and v.size_bytes == 4146921472
        assert v.size_hint == "3.86 GB"
        assert v.download_url == "https://www.hirensbootcd.org/files/HBCD_PE_x64.iso"
        assert v.filename == "Hirens.BootCD.2.0.0.iso"
        assert v.checksum == "16403cdecbb4450452fca4eb6e3aecd3ca5299a430bbac0c31df2e68a990e07c"

    @pytest.mark.parametrize("name,version", [
        ("HBCD_PE_x64_v2.0.0.iso", "2.0.0"),      # name the mirrors send
        ("HBCD_PE_x64_v2.0.0_1.iso", "2.0.0"),    # downloaded twice
        ("Hirens.BootCD.2.0.0.iso", "2.0.0"),
    ])
    def test_versioned_local_names(self, name, version):
        e = iso(name, "hirens")
        assert e.local_version == version
        assert HirensChecker().parse_local_version(name) == version

    @pytest.mark.parametrize("name,status", [
        ("HBCD_PE_x64_v2.0.0.iso", UpdateStatus.UP_TO_DATE),
        ("Hirens.BootCD.1.0.8.iso", UpdateStatus.OUTDATED),
        ("HBCD_PE_x64.iso", UpdateStatus.OUTDATED),          # v1 size, unversioned name
    ])
    def test_status_against_v2(self, name, status):
        e = iso(name, "hirens", 3291686912)
        with patch("sources.hirens.requests.get", return_value=response(HIRENS_PAGE_V2)):
            assert _check_one(e, DB).status == status


# --- Memtest86+ --------------------------------------------------------------------

def memtest_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("memtest.iso", b"MEMTEST-IMAGE" * 100)
    data = buf.getvalue()
    return data, hashlib.sha256(data).hexdigest(), hashlib.sha256(b"MEMTEST-IMAGE" * 100).hexdigest()


class TestMemtest:
    def setup_method(self):
        memtest86plus._IMAGE_HASHES.clear()

    def run(self, data, zip_sha):
        home = '<a href="/download/v9.10/mt86plus_9.10_x86_64.iso.zip">x</a>'
        sums = "%s  v9.10/mt86plus_9.10_x86_64.iso.zip\n" % zip_sha

        def get(url, **_kw):
            if url.endswith("sha256sum.txt"):
                return response(sums)
            if url.endswith(".zip"):
                return response(content=data)
            return response(home)

        with patch("sources.memtest86plus.requests.get", side_effect=get), \
                patch("sources._checksum.requests.get", side_effect=get):
            return Memtest86PlusChecker().get_latest_version()

    def test_integrity_on_the_drive_uses_the_unzipped_image_hash(self):
        data, zip_sha, iso_sha = memtest_zip()
        v = self.run(data, zip_sha)
        assert v.version == "9.10" and v.checksum == zip_sha      # the download is still checked
        assert v.image_checksum == iso_sha
        assert drive_checksum(v) == (iso_sha, [])

    def test_no_image_hash_from_a_zip_that_fails_its_own_check(self):
        data, _zip_sha, _ = memtest_zip()
        v = self.run(data, "0" * 64)
        assert v.image_checksum is None and drive_checksum(v) == ("0" * 64, [])

    def test_unzipped_name_is_recognized(self):
        assert iso("mt86plus_9.10_x86_64.iso", "memtest86plus").local_version == "9.10"


# --- Windows ---------------------------------------------------------------------

W11_PAGE = """<p>Download Windows 11 (Current release: Windows 11 2025 Update l Version 25H2)</p>
<table><tr><td>Arabic 64-bit</td><td>A75AE3F36CB9FFFFEDCB2D7DED9CEF83FFB710EB1376610D2220684D987CB9A5</td></tr>
<tr><td>French 64-bit</td><td>BD4307DF32BC8AF33B39CCECB1174AEB345386630F89A2B86C7A4E36B55EA650</td></tr></table>"""

SERVER_PAGE = """
<a class="cta" aria-label="Download Windows Server 2022 ISO 64-bit (en-US)" target="_self"
   href="https://go.microsoft.com/fwlink/p/?LinkID=2195280&clcid=0x409&culture=en-us&country=US">
<a class="cta" aria-label="Download Windows Server 2022 VHD 64-bit (en-US)"
   href="https://go.microsoft.com/fwlink/p/?linkid=2195166&clcid=0x409&culture=en-us&country=us">
<a class="cta" aria-label="Download Windows Server 2022 ISO 64-bit (fr-FR)" target="_self"
   href="https://go.microsoft.com/fwlink/p/?LinkID=2195280&clcid=0x40c&culture=fr-fr&country=FR">"""


class TestWindowsConsumer:
    def test_version_and_published_hashes(self):
        v = WindowsChecker("11").parse_consumer_page(W11_PAGE, "11")
        assert v.version == "25H2" and v.download_url == "" and len(v.known_checksums) == 2
        assert v.known_checksums[1].startswith("bd4307df")
        assert drive_checksum(v) == (None, v.known_checksums)

    @pytest.mark.parametrize("name,status", [
        ("Win11_25H2_French_x64.iso", UpdateStatus.UP_TO_DATE),
        ("Win11_24H2_French_x64.iso", UpdateStatus.OUTDATED),
        ("Windows11.iso", UpdateStatus.MANUAL),               # no version in the name
    ])
    def test_version_check(self, name, status):
        e = iso(name, "windows11")
        with patch("sources.windows.requests.get", return_value=response(W11_PAGE)):
            res = _check_one(e, DB)
        assert res.status == status and res.latest_info.known_checksums

    @pytest.mark.parametrize("name,version,readable", [
        ("Windows11_Client_x64_fr-fr_26300_9457.iso", "26H2", "Win11_26H2_French_x64.iso"),
        ("Windows11_Client_arm64_en-us_26200_1.iso", "25H2", "Win11_25H2_English_arm64.iso"),
        ("Windows11_Client_x64_xx-yy_26300_1.iso", "26H2", "Win11_26H2_xx-yy_x64.iso"),
        ("Windows11_Client_x64_fr-fr_99999_1.iso", None, None),              # build not known
        ("Windows11_InsiderPreview_Client_x64_en-us_26300.iso", None, None),  # not a release
        ("Win11_25H2_French_x64_v2.iso", "25H2", None),
    ])
    def test_named_after_its_build(self, name, version, readable):
        from sources.windows import client_filename
        assert WindowsChecker("11").parse_local_version(name) == version
        assert client_filename(name) == readable

    def test_build_name_gets_a_version(self):
        e = iso("Windows11_Client_x64_fr-fr_26300_9457.iso", "windows11")
        page = W11_PAGE.replace("25H2", "26H2")
        with patch("sources.windows.requests.get", return_value=response(page)):
            assert _check_one(e, DB).status == UpdateStatus.UP_TO_DATE
        assert e.local_version == "26H2"                      # shown in "Ma clé"

    def test_page_unreachable_means_manual(self):
        e = iso("Win11_25H2_French_x64.iso", "windows11")
        with patch("sources.windows.requests.get", side_effect=OSError("offline")):
            assert _check_one(e, DB).status == UpdateStatus.MANUAL

    def test_still_downloaded_by_hand(self):
        assert is_manual(BY_ID["windows11"]) and is_manual(BY_ID["windows10"])


class TestWindowsServer:
    def test_iso_links_of_the_page(self):
        links = WindowsChecker.parse_server_page(SERVER_PAGE)
        assert [lang for lang, _ in links] == ["en-US", "fr-FR"]     # the VHD is left out
        assert "&culture=fr-fr" in links[1][1]

    def test_download_is_renamed(self, monkeypatch):
        import core.preferences as prefs
        monkeypatch.setattr(prefs, "get", lambda key: "fr" if key == "language" else None)
        final = ("https://software-static.download.prss.microsoft.com/dbazure/x/"
                 "26100.32230.260111-0550.lt_release_svc_refresh_SERVER_EVAL_x64FRE_fr-fr.iso")
        with patch("sources.windows.requests.get", return_value=response(SERVER_PAGE)), \
                patch("sources.windows.requests.head",
                      return_value=response(url=final, headers={"content-length": "8178149376"})) as head:
            v = WindowsChecker("server2025").get_latest_version()
        assert "culture=fr-fr" in head.call_args[0][0]               # the app's language first
        assert v.download_url == final and v.version == "26100.32230"
        assert v.filename == "Windows_Server_2025_EVAL_26100.32230_x64_fr-fr.iso"
        assert v.size_bytes == 8178149376 and not is_manual(BY_ID["windows_server_2025"])

    @pytest.mark.parametrize("name,distro,version", [
        ("26100.32230.260111-0550.lt_release_svc_refresh_SERVER_EVAL_x64FRE_fr-fr.iso",
         "windows_server_2025", "26100.32230"),
        ("SERVER_EVAL_x64FRE_en-us.iso", "windows_server_2022", "20348"),
        ("17763.3650.221105-1748.rs5_release_svc_refresh_SERVER_EVAL_x64FRE_fr-fr.iso",
         "windows_server_2019", "17763.3650"),
        ("Windows_Server_2025_EVAL_26100.32230_x64_fr-fr.iso", "windows_server_2025", "26100.32230"),
        ("Windows_Server_2022_EVAL_20348_x64_fr-fr.iso", "windows_server_2022", "20348"),
    ])
    def test_microsoft_and_renamed_files_are_recognized(self, name, distro, version):
        e = iso(name, distro)
        checker = WindowsChecker(BY_ID[distro]["checker_variant"])
        assert checker.parse_local_version(name) == version
        assert server_variant_of(name) == BY_ID[distro]["checker_variant"]

    def test_names(self):
        assert server_filename("server2019", "17763.3650", "en-US") == \
            "Windows_Server_2019_EVAL_17763.3650_x64_en-us.iso"
        assert WindowsChecker("server2025").is_outdated("26100.1742", "26100.32230")
        assert not WindowsChecker("server2022").is_outdated("20348", "20348")


# --- catalogue -------------------------------------------------------------------------

class TestCatalogue:
    def test_omarchy_is_gone(self):
        assert "omarchy" not in BY_ID
        from core.version_checker import _CHECKER_REGISTRY, _load_checkers
        _load_checkers()
        assert "omarchy" not in _CHECKER_REGISTRY
        assert not os.path.exists(os.path.join(ROOT, "sources", "omarchy.py"))

    def test_no_version_regex_swallows_the_extension_dot(self):
        for d in DB["distros"]:
            assert r"([\d.]+)" not in (d.get("version_regex") or ""), d["id"]

    @pytest.mark.parametrize("name,version", [
        ("tails-amd64-6.10.iso", "6.10"), ("Lakka-Generic.x86_64-5.0.img", "5.0"),
    ])
    def test_versions_before_the_extension(self, name, version):
        for d in DB["distros"]:
            if any(re.search(p, name, re.IGNORECASE) for p in d["filename_patterns"]):
                assert re.search(d["version_regex"], name, re.IGNORECASE).group(1) == version
                return
        pytest.fail(name)

    def test_families(self):
        fams = {f["id"]: f for f in DB["families"]}
        assert {"ubuntu", "fedora", "linuxmint", "manjaro", "garuda"} <= set(fams)
        for fid, fam in fams.items():
            members = [d for d in DB["distros"] if d.get("family") == fid]
            assert len(members) >= 2, fid
            assert BY_ID[fam["default"]].get("family") == fid
            for d in members:
                assert d["edition"]["fr"] and d["edition"]["en"]
                assert d.get("checker_arch", "amd64") == "amd64"
        assert BY_ID["kubuntu"]["family"] == "ubuntu" and "ubuntu_server" not in \
            [d["id"] for d in DB["distros"] if d.get("family") == "ubuntu"]


# --- boot menu editor: default pictures -------------------------------------------------

THEME = """desktop-image: "background.png"
+ boot_menu { menu_pixmap_style = "menu_*.png" scrollbar_frame = "slider_*.png" scrollbar_thumb = "thumb_*.png" }
+ progress_bar {
  id = "__timeout__"
  bar_style = "progress_bar_*.png"
  highlight_style = "progress_highlight_*.png"
}
"""


class TestDefaultPictures:
    @pytest.mark.parametrize("eid,count", [
        ("countdown", 18), ("menu", 9), ("selection", 9), ("terminal", 9), ("scrollbar", 6),
        ("background", 1), ("fonts", 0),
    ])
    def test_every_missing_file(self, tmp_path, eid, count):
        files = gt.default_files(gt.ThemeDoc(THEME), eid, str(tmp_path))
        assert len(files) == count
        from PIL import Image
        for data in files.values():
            assert Image.open(io.BytesIO(data)).size[0] > 0

    def test_only_what_is_missing(self, tmp_path):
        (tmp_path / "progress_bar_c.png").write_bytes(b"x")
        files = gt.default_files(gt.ThemeDoc(THEME), "countdown", str(tmp_path))
        assert len(files) == 17 and "progress_bar_c.png" not in files

    def test_icons_use_a_logo_when_there_is_one(self, tmp_path):
        files = gt.default_files(gt.ThemeDoc(THEME), "icons", str(tmp_path), icon_classes=["ubuntu", "zzz"],
                                 icon_for=lambda c: b"LOGO" if c == "ubuntu" else None)
        assert files["icons/ubuntu.png"] == b"LOGO" and files["icons/zzz.png"].startswith(b"\x89PNG")


def test_bazzite_identified_by_size():
    from sources.bazzite import BazziteChecker
    from sources.base import VersionInfo
    b = BazziteChecker(None)
    latest = VersionInfo(version="2025.10.18", download_url="u", filename="bazzite-stable-amd64.iso",
                         size_bytes=7907770368)
    assert b.parse_local_version("bazzite-stable-amd64.iso") is None
    assert b.identify_local("bazzite-stable-amd64.iso", 7907770368, latest) == "2025.10.18"
    assert b.identify_local("bazzite-stable-amd64.iso", 7000000000, latest) == ""
    assert b.identify_local("bazzite-deck-stable-amd64.iso", 7907770368, latest) == "2025.10.18"
    assert b.identify_local("bazzite-stable-amd64.iso", 1, None) is None
    assert b.parse_local_version("bazzite-stable-amd64-2025.10.18.iso") == "2025.10.18"


# --- Tails ------------------------------------------------------------------------

def test_tails_published_hash():
    from sources.tails import TailsChecker
    url = "https://download.tails.net/tails/stable/tails-amd64-7.19/tails-amd64-7.19."

    def path(kind, digest):
        return {"type": kind, "target-files": [{"sha256": digest, "size": 1897570304, "url": url + kind}]}
    v = TailsChecker().parse_install_api({"installations": [
        {"version": "7.19", "installation-paths": [path("img", "a" * 64), path("iso", "b" * 64)]}]})
    assert (v.version, v.checksum, v.checksum_type) == ("7.19", "b" * 64, "sha256")      # the .iso's
    assert v.filename == "tails-amd64-7.19.iso" and v.download_url == url + "iso" and v.size_bytes == 1897570304
    assert TailsChecker().parse_install_api({}) is None


# --- publishers that changed their pages or file names (December 2026) ----------------

H1, H2 = "1" * 64, "2" * 64


def serve(pages):
    """requests.get answering from {url: text}; anything else fails."""
    def get(url, **_kw):
        if url not in pages:
            raise OSError("404 " + url)
        return response(pages[url])
    return get


class TestPublisherChanges:
    def test_elementary_new_host(self):
        from sources.elementary import ElementaryChecker
        url = "https://dl.elementaryos.org/MTc5Nw==/elementaryos-8.1-stable-amd64.20260219.iso"
        page = '<a href="magnet:?dn=x.iso&ws=%s.torrent"></a><a href="%s">' % (url, url)
        with patch("requests.get", side_effect=serve({"https://elementary.io/": page})):
            v = ElementaryChecker().get_latest_version()
        assert (v.version, v.download_url) == ("8.1", url)

    def test_nobara_editions_share_the_release_hashes(self):
        from sources.nobara import NobaraChecker
        row = 'data-iso="Nobara-44-%s-2026-12-11.iso"\n data-sha="%s"\n data-url="https://n/%s.iso"'
        page = row % ("Steam-HTPC", H2, "s") + row % ("Desktop", H1, "d")
        with patch("requests.get", side_effect=serve({NobaraChecker.DOWNLOAD_PAGE: page})):
            v = NobaraChecker().get_latest_version()
        assert (v.version, v.download_url, v.checksum) == ("44-2026-12-11", "https://n/d.iso", H1)
        assert set(v.known_checksums) == {H1, H2}       # a genuine Steam image isn't "damaged"
        assert NobaraChecker().is_outdated("44-2026-10-01", v.version)

    def test_kde_neon_new_name(self):
        from sources.kde_neon import KdeNeonChecker as K
        name = "neon-user-desk-20261025-1825"
        with patch("requests.get", side_effect=serve({
                K.INDEX_URL: '<a href="%s.iso">' % name, K.INDEX_URL + name + ".sha256sum": H1 + "  " + name + ".iso"})):
            v = K().get_latest_version()
        assert (v.version, v.checksum) == ("20261025-1825", H1)

    def test_antix_point_release(self):
        from sources.antix import AntiXChecker
        page = "<pre>sha256:\n\n%s  antiX-26.1_x64-full.iso\n%s  antiX-26.1_386-full.iso</pre>" % (H1, H2)
        with patch("requests.get", side_effect=serve({AntiXChecker.DOWNLOAD_PAGE: page})):
            (v,) = AntiXChecker().get_all_versions()
        assert (v.version, v.checksum, v.known_checksums) == ("26.1", H1, [H1])

    def test_pclinuxos_md5(self):
        from sources.pclinuxos import MIRRORS, PCLinuxOSChecker
        name = "pclinuxos64-kde-2026.12"
        with patch("requests.get", side_effect=serve({
                MIRRORS[0]: '<a href="%s.iso">' % name, MIRRORS[0] + name + ".md5sum": "a" * 32 + "  " + name + ".iso"})):
            v = PCLinuxOSChecker().get_latest_version()
        assert (v.version, v.checksum, v.checksum_type) == ("2026.12", "a" * 32, "md5")

    def test_zentyal_own_server(self):
        from sources.zentyal import ZentyalChecker as Z
        name = "zentyal-8.1-development-amd64.iso"
        with patch("requests.get", side_effect=serve({
                Z.BASE_URL: '<a href="%s"><a href="%s.md5">' % (name, name),
                Z.BASE_URL + name + ".md5": "b" * 32 + "  ../" + name})):
            (v,) = Z().get_all_versions()
        assert (v.version, v.checksum) == ("8.1", "b" * 32)

    def test_ghostbsd_dropped_edition_found_in_the_listing(self):
        from sources.ghostbsd import GhostBSDChecker as G
        name, folder = "GhostBSD-26.1-R15.0p2-GERSHWIN.iso", G.RELEASES_URL + "26.1-R15.0p2/"
        pages = {G.DOWNLOAD_PAGE: "", G.RELEASES_URL: '<a href="26.1-R15.0p2/"><a href="26.3.R15.1p6/">',
                 G.RELEASES_URL + "26.3.R15.1p6/": "GhostBSD-26.3.R15.1p6.iso", folder: name,
                 folder + name + ".sha256": "SHA256 (%s) = %s" % (name, H1)}
        with patch("requests.get", side_effect=serve(pages)):
            v = G("gershwin").get_latest_version()
            assert G("mate").get_latest_version().version == "26.3.R15.1p6"
        assert (v.version, v.checksum) == ("26.1-R15.0p2", H1)

    def test_ubuntu_arm64_is_on_cdimage(self):
        from sources.ubuntu import UbuntuChecker as U
        folder, name = U.ARM64_URL + "26.04.1/release/", "ubuntu-26.04.1-live-server-arm64.iso"
        with patch("requests.get", side_effect=serve({
                U.ARM64_URL: '<a href="26.04.1/">', folder + "SHA256SUMS": H1 + " *" + name})), \
                patch("requests.head", return_value=MagicMock(status_code=200)):
            v = U("server", arch="arm64").get_latest_version()
        assert (v.download_url, v.checksum) == (folder + name, H1)

    @pytest.mark.parametrize("name,distro,version", [
        ("neon-user-desk-20261025-1825.iso", "kde_neon", "20261025-1825"),
        ("antiX-26.1_x64-full.iso", "antix", "26.1"),
        ("pclinuxos64-kde-darkstar-2026.12.iso", "pclinuxos", "2026.12"),
        ("GhostBSD-26.3.R15.1p6.iso", "ghostbsd", "26.3.R15.1p6"),
        ("GhostBSD-26.2-R15.1p6-XFCE.iso", "ghostbsd_xfce", "26.2-R15.1p6"),
    ])
    def test_new_names_recognized(self, name, distro, version):
        e = iso(name, distro)
        assert (e.distro_id, e.local_version) == (distro, version)
