"""
Orchestrates the version check for each detected ISO.
Uses a ThreadPoolExecutor to run checks in parallel.
"""

from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Callable

from core.ventoy_scanner import IsoEntry
from sources.base import VersionInfo


class UpdateStatus(Enum):
    UP_TO_DATE = "À jour"
    OUTDATED = "Mise à jour disponible"
    UNKNOWN = "Non reconnue"
    MANUAL = "Vérification manuelle"
    ERROR = "Erreur"
    CHECKING = "Vérification..."


@dataclass
class CheckResult:
    iso: IsoEntry
    status: UpdateStatus
    latest_info: Optional[VersionInfo] = None
    error_msg: Optional[str] = None


# Registre des checkers : checker_id → classe
_CHECKER_REGISTRY: dict = {}
import threading as _threading
_CHECKER_LOCK = _threading.Lock()


def _load_checkers():
    global _CHECKER_REGISTRY
    if _CHECKER_REGISTRY:
        return
    with _CHECKER_LOCK:
        if _CHECKER_REGISTRY:   # double-check after acquiring the lock
            return
        # All the imports and the update happen inside the lock to avoid the race condition
        from sources.ubuntu import UbuntuChecker
        from sources.debian import DebianChecker
        from sources.fedora import FedoraChecker
        from sources.linuxmint import LinuxMintChecker
        from sources.arch import ArchChecker
        from sources.kali import KaliChecker
        from sources.rocky import RockyChecker
        from sources.almalinux import AlmaLinuxChecker
        from sources.windows import WindowsChecker
        from sources.bazzite import BazziteChecker
        from sources.nobara import NobaraChecker
        from sources.chimeraos import ChimeraOSChecker
        from sources.batocera import BatoceraChecker
        from sources.proxmox import ProxmoxChecker
        from sources.truenas import TrueNASChecker
        from sources.opensuse import OpenSUSEChecker
        from sources.manjaro import ManjaroChecker
        from sources.endeavouros import EndeavourOSChecker
        from sources.mxlinux import MXLinuxChecker
        from sources.nixos import NixOSChecker
        from sources.freebsd import FreeBSDChecker
        from sources.tails import TailsChecker
        from sources.opnsense import OPNsenseChecker
        from sources.garuda import GarudaChecker
        from sources.popos import PopOSChecker
        from sources.zorin import ZorinChecker
        from sources.ubuntu_flavors import UbuntuFlavorsChecker
        from sources.kde_neon import KdeNeonChecker
        from sources.cachyos import CachyOSChecker
        from sources.deepin import DeepinChecker
        from sources.linux_lite import LinuxLiteChecker
        from sources.peppermint import PeppermintChecker
        from sources.lmde import LMDEChecker
        from sources.solus import SolusChecker
        from sources.antix import AntiXChecker
        from sources.sparkylinux import SparkyLinuxChecker
        from sources.q4os import Q4OSChecker
        from sources.mageia import MageiaChecker
        from sources.pclinuxos import PCLinuxOSChecker
        from sources.void_linux import VoidLinuxChecker
        from sources.slackware import SlackwareChecker
        from sources.gentoo import GentooChecker
        from sources.vanillaos import VanillaOSChecker
        from sources.parrot import ParrotChecker
        from sources.blackarch import BlackArchChecker
        from sources.qubes import QubesChecker
        from sources.alpine import AlpineChecker
        from sources.lakka import LakkaChecker
        from sources.openbsd import OpenBSDChecker
        from sources.netbsd import NetBSDChecker
        from sources.ghostbsd import GhostBSDChecker
        from sources.dragonflybsd import DragonFlyBSDChecker
        from sources.centos_stream import CentOSStreamChecker
        from sources.oracle_linux import OracleLinuxChecker
        from sources.pfsense import PfSenseChecker
        from sources.zentyal import ZentyalChecker
        from sources.univention import UniventionChecker
        from sources.systemrescue import SystemRescueChecker
        from sources.clonezilla import ClonezillaChecker
        from sources.gparted import GPartedChecker
        from sources.memtest86plus import Memtest86PlusChecker
        from sources.whonix import WhonixChecker
        from sources.hirens import HirensChecker
        from sources.elementary import ElementaryChecker

        _CHECKER_REGISTRY.update({
            "ubuntu":          UbuntuChecker,
            "debian":          DebianChecker,
            "fedora":          FedoraChecker,
            "linuxmint":       LinuxMintChecker,
            "arch":            ArchChecker,
            "kali":            KaliChecker,
            "rocky":           RockyChecker,
            "almalinux":       AlmaLinuxChecker,
            "windows":         WindowsChecker,
            "bazzite":         BazziteChecker,
            "nobara":          NobaraChecker,
            "chimeraos":       ChimeraOSChecker,
            "batocera":        BatoceraChecker,
            "proxmox":         ProxmoxChecker,
            "truenas":         TrueNASChecker,
            "opensuse":        OpenSUSEChecker,
            "manjaro":         ManjaroChecker,
            "endeavouros":     EndeavourOSChecker,
            "mxlinux":         MXLinuxChecker,
            "nixos":           NixOSChecker,
            "freebsd":         FreeBSDChecker,
            "tails":           TailsChecker,
            "opnsense":        OPNsenseChecker,
            "garuda":          GarudaChecker,
            "popos":           PopOSChecker,
            "zorin":           ZorinChecker,
            "ubuntu_flavors":  UbuntuFlavorsChecker,
            "kde_neon":        KdeNeonChecker,
            "cachyos":         CachyOSChecker,
            "deepin":          DeepinChecker,
            "linux_lite":      LinuxLiteChecker,
            "peppermint":      PeppermintChecker,
            "lmde":            LMDEChecker,
            "solus":           SolusChecker,
            "antix":           AntiXChecker,
            "sparkylinux":     SparkyLinuxChecker,
            "q4os":            Q4OSChecker,
            "mageia":          MageiaChecker,
            "pclinuxos":       PCLinuxOSChecker,
            "void_linux":      VoidLinuxChecker,
            "slackware":       SlackwareChecker,
            "gentoo":          GentooChecker,
            "vanillaos":       VanillaOSChecker,
            "parrot":          ParrotChecker,
            "blackarch":       BlackArchChecker,
            "qubes":           QubesChecker,
            "alpine":          AlpineChecker,
            "lakka":           LakkaChecker,
            "openbsd":         OpenBSDChecker,
            "netbsd":          NetBSDChecker,
            "ghostbsd":        GhostBSDChecker,
            "dragonflybsd":    DragonFlyBSDChecker,
            "centos_stream":   CentOSStreamChecker,
            "oracle_linux":    OracleLinuxChecker,
            "pfsense":         PfSenseChecker,
            "zentyal":         ZentyalChecker,
            "univention":      UniventionChecker,
            "systemrescue":    SystemRescueChecker,
            "clonezilla":      ClonezillaChecker,
            "gparted":         GPartedChecker,
            "memtest86plus":   Memtest86PlusChecker,
            "whonix":          WhonixChecker,
            "hirens":          HirensChecker,
            "elementary":      ElementaryChecker,
        })


def _check_one(iso: IsoEntry, distros_db: dict) -> CheckResult:
    _load_checkers()

    if iso.distro_id is None:
        return CheckResult(iso=iso, status=UpdateStatus.UNKNOWN)

    # Trouve la config de la distro dans la DB
    distro_cfg = next(
        (d for d in distros_db.get("distros", []) if d["id"] == iso.distro_id),
        None
    )
    if distro_cfg is None:
        return CheckResult(iso=iso, status=UpdateStatus.UNKNOWN)

    checker_id = distro_cfg.get("checker")
    variant = distro_cfg.get("checker_variant")
    arch = distro_cfg.get("checker_arch", "amd64")

    checker_cls = _CHECKER_REGISTRY.get(checker_id)
    if checker_cls is None:
        return CheckResult(iso=iso, status=UpdateStatus.UNKNOWN)

    checker = checker_cls(variant=variant, arch=arch)
    manual = is_manual(distro_cfg)

    try:
        latest = checker.get_latest_version()
    except Exception as e:
        if manual:
            return CheckResult(iso=iso, status=UpdateStatus.MANUAL)
        return CheckResult(iso=iso, status=UpdateStatus.ERROR, error_msg=str(e))

    if latest is None:
        # Windows 10/11: Microsoft's page unreachable or changed -> by hand
        if manual:
            return CheckResult(iso=iso, status=UpdateStatus.MANUAL)
        return CheckResult(iso=iso, status=UpdateStatus.ERROR, error_msg="Impossible de contacter la source")

    local_ver = iso.local_version
    if local_ver is None:
        local_ver = iso.local_version = checker.parse_local_version(iso.filename)
    if local_ver is None:
        identified = checker.identify_local(iso.filename, iso.size_bytes, latest)
        if not isinstance(identified, str):
            identified = None
        if identified == "":
            # an older release under an unversioned name (Hiren's HBCD_PE_x64.iso)
            return CheckResult(iso=iso, status=UpdateStatus.OUTDATED, latest_info=latest)
        if identified:
            iso.local_version = local_ver = identified

    if local_ver is None:
        return CheckResult(iso=iso, status=UpdateStatus.MANUAL if manual else UpdateStatus.UNKNOWN,
                           latest_info=latest)

    try:
        outdated = checker.is_outdated(local_ver, latest.version)
    except Exception:
        outdated = local_ver != latest.version

    status = UpdateStatus.OUTDATED if outdated else UpdateStatus.UP_TO_DATE
    return CheckResult(iso=iso, status=status, latest_info=latest)


def check_all(
    iso_list: list[IsoEntry],
    distros_db: dict,
    on_result: Optional[Callable[[CheckResult], None]] = None,
    max_workers: int = 6,
) -> list[CheckResult]:
    """
    Checks every ISO in parallel.
    Calls on_result(result) for each result as soon as it's available (thread-safe).
    """
    results = []

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {
            executor.submit(_check_one, iso, distros_db): iso
            for iso in iso_list
        }
        for future in as_completed(futures):
            try:
                result = future.result()
            except Exception as e:
                iso = futures[future]
                result = CheckResult(iso=iso, status=UpdateStatus.ERROR, error_msg=str(e))
            results.append(result)
            if on_result:
                on_result(result)

    return results


# ──────────────────────────────────────────────────────────────────────────────
#  Single-distro lookups (Qt interface: "+ Ajouter", version browser)
# ──────────────────────────────────────────────────────────────────────────────

from core.logger import logger  # noqa: E402

MANUAL_CHECKERS = ("windows",)   # kept for compatibility: use is_manual()


def is_manual(distro_cfg: dict) -> bool:
    """True when the ISO has no public download link and the user
    downloads it by hand from the publisher's page: Windows 10/11 (Windows
    Server's evaluation ISOs are linked directly — see sources/windows.py)."""
    return (distro_cfg.get("checker") == "windows"
            and not str(distro_cfg.get("checker_variant") or "").startswith("server"))


def get_checker(distro_cfg: dict):
    """The checker for one entry of distros.json, or None if it has none."""
    _load_checkers()
    cls = _CHECKER_REGISTRY.get(distro_cfg.get("checker"))
    if cls is None:
        return None
    return cls(variant=distro_cfg.get("checker_variant"),
               arch=distro_cfg.get("checker_arch", "amd64"))


def fetch_latest(distro_cfg: dict):
    """Latest VersionInfo of a distro (None: no checker, offline...)."""
    checker = get_checker(distro_cfg)
    if checker is None:
        return None
    try:
        return checker.get_latest_version()
    except Exception as e:
        logger.warning("Latest version of %s unavailable: %s", distro_cfg.get("id"), e)
        return None


def fetch_all_versions(distro_cfg: dict) -> list:
    """Every version a distro's source lists (newest first when the source
    orders them so); [] when unavailable."""
    checker = get_checker(distro_cfg)
    if checker is None:
        return []
    try:
        return [v for v in checker.get_all_versions() if v is not None]
    except Exception as e:
        logger.warning("Versions of %s unavailable: %s", distro_cfg.get("id"), e)
        return []
