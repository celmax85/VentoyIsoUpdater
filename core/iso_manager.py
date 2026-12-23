"""
Operations on ISO files: download, deletion.
ISOs are never automatically replaced — several versions can coexist.
"""

import hashlib
import os
import re
import shutil
from typing import Callable, Optional
from dataclasses import dataclass


def get_download_path(dest_folder: str, filename: str) -> str:
    """
    Returns the destination path for a download into dest_folder.
    Creates the folder if needed.
    If a file with the same name already exists, appends a numeric suffix.

    ``filename`` comes from VersionInfo, whose value is extracted by the
    sources/ checkers from remote pages/APIs (regex over HTML or JSON) — so
    it isn't trusted blindly. ``os.path.basename`` neutralizes any path
    traversal attempt (``../../etc/...`` or an absolute path) before it's
    joined with dest_folder.
    """
    filename = os.path.basename(filename)
    if not filename or filename in (".", ".."):
        raise ValueError(f"Invalid filename: {filename!r}")
    dest_folder = os.path.realpath(dest_folder)
    os.makedirs(dest_folder, exist_ok=True)
    path = os.path.join(dest_folder, filename)
    if not os.path.exists(path):
        return path
    # File already present -> suffix to avoid overwriting
    base, ext = os.path.splitext(filename)
    # Compound extensions (e.g. Memtest86+'s "*.iso.zip", auto-unwrapped to
    # "*.iso" after download — see core.downloader) need the suffix before
    # the *real* extension, not spliced into the middle of it: without this,
    # splitext's single-dot split turns "name.iso.zip" into "name.iso_2.zip"
    # instead of the intended "name_2.iso.zip".
    if ext.lower() == ".zip":
        inner_base, inner_ext = os.path.splitext(base)
        if inner_ext.lower() in (".iso", ".img"):
            base, ext = inner_base, inner_ext + ext
    MAX_SUFFIX = 999
    for i in range(1, MAX_SUFFIX + 1):
        candidate = os.path.join(dest_folder, f"{base}_{i}{ext}")
        if not os.path.exists(candidate):
            return candidate
    raise OSError(f"Could not find a free name for {filename} in {dest_folder}")


# Category -> candidate folder names on the drive. The first one is the
# folder created when none of them exists yet; the others are accepted
# spellings of an existing folder, reused as-is.
_CATEGORY_FOLDERS = {
    "linux":    ["linux", "Linux"],
    "gaming":   ["gaming", "Gaming"],
    "server":   ["server", "Server"],
    "security": ["security", "Security"],
    "bsd":      ["bsd", "BSD"],
    "windows":  ["windows", "Windows"],
    # Boot/repair utilities (Memtest86+, GParted, Clonezilla...)
    "tools":    ["tools", "Tools"],
}

# Characters exFAT/FAT32 (Ventoy's data partition) and Windows refuse in a
# file name; "/" would also silently create a nested folder
_UNSAFE_FOLDER_CHARS = re.compile(r'[\\/:*?"<>|]')


def _safe_folder_name(name: str) -> str:
    """Turns a distro display name into a single, portable folder name
    (e.g. "Pop!_OS (Intel/AMD)" -> "Pop!_OS (Intel-AMD)")."""
    cleaned = _UNSAFE_FOLDER_CHARS.sub("-", name).strip(" .")
    return cleaned or "ISO"


def suggest_dest_folder(mount_point: str, distro_cfg: dict, iso_entries: list) -> str:
    """
    Returns the suggested destination folder for downloading a new ISO,
    so the drive stays organized as <category>/<distro>/.

    Priority:
    1. A folder already used by ISOs of this distro on the drive
    2. The category folder (an existing one in any accepted spelling, or
       the default one, created on download) + a subfolder named after
       the distro
    """
    distro_id = distro_cfg.get("id", "")

    # 1. Look for an existing folder for this distro among the ISOs already present
    for entry in iso_entries:
        if entry.distro_id == distro_id and entry.folder and entry.folder != "/":
            candidate = os.path.join(mount_point, entry.folder.lstrip("/"))
            if os.path.isdir(candidate):
                return candidate

    return canonical_dest_folder(mount_point, distro_cfg)


def canonical_dest_folder(mount_point: str, distro_cfg: dict) -> str:
    """The folder the current way of organizing a drive puts this distro's
    ISOs in: <category>/<distro name>/ (see core.drive_layout, which moves
    older drives to it)."""
    distro_name = _safe_folder_name(distro_cfg.get("name", distro_cfg.get("id", "")))
    category = distro_cfg.get("category", "linux")

    # 2. Category folder: reuse an existing one, otherwise the default name
    # (the download step creates it)
    # Compared against the real on-disk names, not os.path.isdir(): Windows
    # filesystems are case-insensitive, so isdir("bsd") is true for "BSD" —
    # and the menu_class "parent" rule written from this path must match
    # Ventoy's case-sensitive comparison
    candidates = _CATEGORY_FOLDERS.get(category, [_safe_folder_name(category).lower()])
    try:
        existing = {e.name for e in os.scandir(mount_point) if e.is_dir()}
    except OSError:
        existing = set()
    cat_folder = next((name for name in candidates if name in existing), candidates[0])
    return os.path.join(mount_point, cat_folder, distro_name)


def delete_iso(path: str) -> bool:
    """Deletes an ISO. Returns True on success."""
    try:
        os.remove(path)
        return True
    except OSError:
        return False


def get_free_space(path: str) -> int:
    """Returns the free disk space in bytes for the given path."""
    return shutil.disk_usage(path).free


def list_isos_in_folder(folder: str) -> list[str]:
    """Lists every ISO in a folder (non-recursive)."""
    try:
        return [
            f for f in os.listdir(folder)
            if f.lower().endswith(".iso")
        ]
    except OSError:
        return []


# ──────────────────────────────────────────────────────────────────────────────
#  Integrity (added for the Qt interface)
# ──────────────────────────────────────────────────────────────────────────────

SUPPORTED_CHECKSUMS = ("sha256", "sha512", "sha1", "md5")


def forget_cached_pages(path: str) -> None:
    """Makes the next read of a file just written come from the drive and
    not from memory (Linux; elsewhere the system decides)."""
    if not hasattr(os, "posix_fadvise"):
        return
    try:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
            os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED)
        finally:
            os.close(fd)
    except OSError:
        pass


def compute_checksum(
    path: str,
    algo: str = "sha256",
    progress: Optional[Callable[[int, int], None]] = None,
    cancelled: Optional[Callable[[], bool]] = None,
    chunk_size: int = 4 * 1024 * 1024,
) -> Optional[str]:
    """Hex digest of the file at `path`.

    progress(done_bytes, total_bytes) is called after each chunk;
    cancelled() is polled between chunks and makes the function return
    None. Raises ValueError for an unsupported algorithm, OSError if the
    file can't be read.
    """
    algo = (algo or "").lower().replace("-", "")
    if algo not in SUPPORTED_CHECKSUMS:
        raise ValueError(f"Unsupported checksum: {algo!r}")
    h = hashlib.new(algo)
    total = os.path.getsize(path)
    done = 0
    with open(path, "rb") as f:
        while True:
            if cancelled and cancelled():
                return None
            block = f.read(chunk_size)
            if not block:
                break
            h.update(block)
            done += len(block)
            if progress:
                progress(done, total)
    return h.hexdigest()


def checksum_matches(computed: Optional[str], published: Optional[str]) -> bool:
    """Case-insensitive comparison; a published value may carry a
    "sha256:" style prefix or surrounding spaces."""
    if not computed or not published:
        return False
    published = published.strip().lower()
    if ":" in published:
        published = published.split(":", 1)[1]
    return computed.lower() == published


# ──────────────────────────────────────────────────────────────────────────────
#  "Drive too full": what could be removed (Qt interface). Nothing is ever
#  deleted here: the user picks from the suggestions.
# ──────────────────────────────────────────────────────────────────────────────

@dataclass
class SpaceCandidate:
    path: str
    size_bytes: int
    reason: str          # "outdated" | "largest" | "oldest"


@dataclass
class IsoUsage:
    path: str
    size_bytes: int
    outdated: bool = False
    added_at: float = 0.0     # mtime, seconds


def suggest_space_to_free(isos: list, needed: int, exclude=(), limit: int = 3) -> list:
    """Suggests ISOs to remove to free `needed` bytes: outdated versions
    first, then the largest, then the oldest on the drive. `exclude`: paths
    that must not be proposed (e.g. the file being replaced). Returns at
    most `limit` candidates, each file once, enough to cover `needed` when
    possible."""
    pool = [i for i in isos if i.path not in set(exclude) and i.size_bytes > 0]
    picked: list = []
    seen: set = set()

    def take(item, reason):
        if item.path not in seen and len(picked) < limit:
            seen.add(item.path)
            picked.append(SpaceCandidate(item.path, item.size_bytes, reason))

    for item in sorted((i for i in pool if i.outdated), key=lambda i: -i.size_bytes):
        take(item, "outdated")
    rest = [i for i in pool if i.path not in seen]
    if rest:
        take(max(rest, key=lambda i: i.size_bytes), "largest")
    rest = [i for i in pool if i.path not in seen]
    if rest:
        take(min(rest, key=lambda i: i.added_at or float("inf")), "oldest")
    # still not enough: fill with the next largest
    for item in sorted(pool, key=lambda i: -i.size_bytes):
        if sum(c.size_bytes for c in picked) >= needed or len(picked) >= limit:
            break
        take(item, "largest")
    return picked
