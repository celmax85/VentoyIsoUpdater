"""
Abstract base class for all distro version checkers.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class VersionInfo:
    version: str
    download_url: str
    filename: str
    checksum: Optional[str] = None
    checksum_type: Optional[str] = None  # 'sha256', 'md5', etc.
    release_notes_url: Optional[str] = None
    # Set when no automatic checksum is available but the source publishes a
    # manual verification method (OpenPGP signature, web verifier, etc.) —
    # the UI then invites the user to verify it themselves via this page
    # rather than implying an integrity check that didn't happen.
    # E.g.: Tails (OpenPGP signature only).
    manual_verify_url: Optional[str] = None
    # Optional info for the version browser
    variant_label: Optional[str] = None   # e.g. "Desktop", "Server", "Netinst"
    arch: str = "amd64"
    size_hint: Optional[str] = None       # e.g. "2.5 GB" if known
    stable: bool = True                   # False for non-LTS, rolling, beta versions
    # Exact size in bytes, when the source publishes it (Hiren's BootCD
    # does): lets an unversioned local file be recognized — see
    # BaseChecker.identify_local().
    size_bytes: Optional[int] = None
    # Checksum of the file *as it ends up on the drive*, when it differs
    # from `checksum` (which always applies to the downloaded file): e.g.
    # Memtest86+ publishes the hash of a .zip, unwrapped to a .iso after
    # download (see core.downloader), so the drive's "Check integrity"
    # needs the inner image's hash instead.
    image_checksum: Optional[str] = None
    # Every hash published for this release, any of which proves a local
    # file genuine (same `checksum_type`): Microsoft publishes one SHA-256
    # per language of the Windows 10/11 ISO, and the checker can't know
    # which language the local file is.
    known_checksums: list = field(default_factory=list)


def drive_checksum(info: "VersionInfo") -> tuple[Optional[str], list]:
    """(checksum, alternatives) to compare a file already on the drive
    with: the image's own hash when the download was unwrapped, the
    downloaded file's otherwise, plus the release's other known hashes."""
    single = info.image_checksum or info.checksum
    return single, [c for c in (info.known_checksums or []) if c]


def share_release_hashes(versions: list) -> list:
    """Several editions of one release whose local file isn't told apart (one
    catalogue entry): each VersionInfo gets the hashes of its whole release,
    so that a genuine file of another edition isn't reported as damaged."""
    for v in versions:
        v.known_checksums = [o.checksum for o in versions
                             if o.version == v.version and o.checksum and o.checksum_type == v.checksum_type]
    return versions


class BaseChecker(ABC):

    def __init__(self, variant: Optional[str] = None, arch: str = "amd64"):
        self.variant = variant
        # CPU architecture to fetch: "amd64" (x86_64, the default and
        # priority target) or "arm64" (aarch64) for the small set of
        # distros that publish a genuine, generic, Ventoy-bootable ARM64
        # ISO. Checkers that don't support "arm64" simply ignore it and
        # always serve amd64 — see CONTRIBUTING.md ("ARM64 entries") for the criteria used
        # to decide whether a distro gets an arm64 entry at all (a real
        # UEFI-bootable ISO, not a device-specific SBC image).
        self.arch = arch

    @abstractmethod
    def get_latest_version(self) -> Optional[VersionInfo]:
        """
        Queries the online source and returns info for the latest version.
        Returns None on failure or if not applicable.
        """
        pass

    def get_all_versions(self) -> list[VersionInfo]:
        """
        Returns every version available online for this distro/variant.
        Returns only the latest version by default.
        Override in subclasses to list the full history.
        """
        latest = self.get_latest_version()
        return [latest] if latest else []

    @abstractmethod
    def parse_local_version(self, filename: str) -> Optional[str]:
        """
        Extracts the version from a local ISO filename.
        Returns None if the file isn't recognized.
        """
        pass

    def identify_local(self, filename: str, size_bytes: int,
                       latest: Optional[VersionInfo]) -> Optional[str]:
        """
        Last resort when the filename carries no version: the version of a
        local file worked out some other way (its exact size, say), or
        None. "" means "older than `latest`, exact version unknown".
        Called with the latest VersionInfo already fetched.
        """
        return None

    def is_outdated(self, local_version: str, latest_version: str) -> bool:
        """
        Compares two version strings.
        Returns True if local_version is lower than latest_version.
        """
        from packaging.version import Version, InvalidVersion
        try:
            return Version(local_version) < Version(latest_version)
        except InvalidVersion:
            # Fallback: lexicographic comparison (useful for YYYY.MM.DD dates)
            return local_version < latest_version
