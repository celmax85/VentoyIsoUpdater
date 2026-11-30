"""
Utilities for creating/installing Ventoy onto a blank USB drive.
Linux and Windows compatible.
"""

import os
import re
import json
import time
import shutil
import hashlib
import platform
import subprocess
import tarfile
import zipfile
import tempfile
import requests
from typing import Optional, Callable

from core.logger import logger
# Pure lookup module with no Tk dependency: lets the messages returned to
# the setup wizard follow the UI language like the rest of the app
from core.i18n import t


# ──────────────────────────────────────────────────────────────────────────────
#  Structures
# ──────────────────────────────────────────────────────────────────────────────

class UsbDrive:
    def __init__(self, device: str, name: str, size_bytes: int,
                 label: str = "", mountpoints: list = None, model: str = ""):
        self.device = device          # e.g.: /dev/sdb  or  E:\
        self.name = name              # short name    e.g.: sdb
        self.size_bytes = size_bytes
        self.label = label
        self.mountpoints = mountpoints or []
        self.model = model            # e.g.: "SanDisk Ultra" ("" if unknown)

    @property
    def display(self) -> str:
        from core.ventoy_scanner import format_size
        parts = [self.device]
        if self.label:
            parts.append(f'"{self.label}"')
        parts.append(format_size(self.size_bytes))
        if self.mountpoints:
            parts.append(f"({', '.join(m for m in self.mountpoints if m)})")
        return "  ".join(parts)


# ──────────────────────────────────────────────────────────────────────────────
#  Detecting available USB drives
# ──────────────────────────────────────────────────────────────────────────────

def find_usb_drives(exclude_ventoy: bool = True) -> list[UsbDrive]:
    """Returns removable USB drives (non-Ventoy ones if exclude_ventoy=True)."""
    system = platform.system()
    if system == "Linux":
        return _find_usb_linux(exclude_ventoy)
    elif system == "Windows":
        return _find_usb_windows(exclude_ventoy)
    return []


def _find_usb_linux(exclude_ventoy: bool) -> list[UsbDrive]:
    drives = []
    try:
        result = subprocess.run(
            ["lsblk", "-J", "-b", "-o", "NAME,SIZE,TYPE,HOTPLUG,LABEL,MOUNTPOINTS,VENDOR,MODEL"],
            capture_output=True, text=True, timeout=5
        )
        if result.returncode != 0:
            return drives
        data = json.loads(result.stdout)
        for dev in data.get("blockdevices", []):
            if dev.get("type") != "disk":
                continue
            if not dev.get("hotplug"):
                continue
            device = f"/dev/{dev['name']}"
            size = int(dev.get("size") or 0)
            label = dev.get("label") or ""
            model = " ".join(p.strip() for p in (dev.get("vendor"), dev.get("model")) if p and p.strip())
            # Collects all mount points of the partitions
            # a "superfloppy" stick (no partition table) is mounted itself
            mountpoints = [mp for mp in (dev.get("mountpoints") or []) if mp]
            for child in dev.get("children", []):
                for mp in (child.get("mountpoints") or []):
                    if mp:
                        mountpoints.append(mp)
            if exclude_ventoy:
                from core.ventoy_scanner import _is_ventoy_mount
                if any(_is_ventoy_mount(mp) for mp in mountpoints):
                    continue
            drives.append(UsbDrive(
                device=device,
                name=dev["name"],
                size_bytes=size,
                label=label,
                mountpoints=mountpoints,
                model=model,
            ))
    except Exception:
        pass
    return drives


def _find_usb_windows(exclude_ventoy: bool) -> list[UsbDrive]:
    from core.ventoy_scanner import run_powershell_json
    disks = run_powershell_json(
        "Get-Disk | Where-Object BusType -eq 'USB' | ForEach-Object { "
        "$p = @(Get-Partition -DiskNumber $_.Number -ErrorAction SilentlyContinue); "
        "[pscustomobject]@{ Number = $_.Number; Size = $_.Size; Model = $_.FriendlyName; "
        "Letters = @($p | Where-Object { $_.DriveLetter -match '[A-Z]' } | ForEach-Object { [string]$_.DriveLetter + ':\\' }); "
        "Labels = @($p | Get-Volume -ErrorAction SilentlyContinue | ForEach-Object { $_.FileSystemLabel }) } }"
    )
    drives = []
    for disk in disks or []:
        labels = [l for l in disk.get("Labels") or [] if l]
        letters = disk.get("Letters") or []
        if exclude_ventoy and (
            "VTOYEFI" in (l.upper() for l in labels)
            or any(os.path.isdir(os.path.join(mp, "ventoy")) for mp in letters)
        ):
            continue
        drives.append(UsbDrive(
            device=rf"\\.\PhysicalDrive{disk['Number']}",
            name=str(disk["Number"]),
            size_bytes=int(disk.get("Size") or 0),
            label=disk.get("Model") or "",
            mountpoints=letters,
        ))
    return drives


# ──────────────────────────────────────────────────────────────────────────────
#  Finding an already-installed Ventoy
# ──────────────────────────────────────────────────────────────────────────────

_LINUX_CANDIDATES = [
    "Ventoy2Disk.sh",
    "ventoy2disk.sh",
    "ventoy",
]
_LINUX_PATHS = [
    "/usr/share/ventoy/Ventoy2Disk.sh",
    "/usr/share/ventoy/ventoy2disk.sh",
    "/opt/ventoy/Ventoy2Disk.sh",
    "/opt/ventoy/ventoy2disk.sh",
    "/usr/local/share/ventoy/Ventoy2Disk.sh",
    "/usr/local/share/ventoy/ventoy2disk.sh",
]


def find_ventoy_binary() -> Optional[str]:
    """
    Returns the path to Ventoy2Disk.sh or ventoy, or None if not found.

    The standard install locations (_LINUX_PATHS) are checked first: these
    are fixed absolute paths that the user's environment can't influence.
    Searching $PATH via shutil.which only happens as a fallback, since this
    binary is later executed with root privileges (pkexec/sudo) — a
    malicious executable placed earlier in $PATH must not be able to take
    priority over a known installation.
    """
    if platform.system() != "Linux":
        # No standard install location on Windows: the release is
        # downloaded into the cache dir (find_cached_ventoy)
        return None
    for path in _LINUX_PATHS:
        if os.path.isfile(path):
            return path
    for cmd in _LINUX_CANDIDATES:
        found = shutil.which(cmd)
        if found:
            return found
    return None


def find_ventoy_in_dir(directory: str) -> Optional[str]:
    """Looks for Ventoy2Disk.sh in an extracted directory."""
    # The official Ventoy Linux archive ships "Ventoy2Disk.sh" (mixed case);
    # the lowercase variant is also accepted in case a third-party package
    # renamed it — matching matters on case-sensitive filesystems (ext4, etc.)
    names = (["Ventoy2Disk.exe"] if platform.system() == "Windows"
             else ["Ventoy2Disk.sh", "ventoy2disk.sh"])
    for fname in names:
        candidate = os.path.join(directory, fname)
        if os.path.isfile(candidate):
            return candidate
    # Searches one level deeper, recursively
    for entry in os.scandir(directory):
        if entry.is_dir():
            for fname in names:
                candidate = os.path.join(entry.path, fname)
                if os.path.isfile(candidate):
                    return candidate
    return None


_VENTOY_CACHE_DIR = os.path.join(
    os.path.expanduser("~"), ".local", "share", "ventoyisoupdater", "ventoy"
)


def get_ventoy_cache_dir() -> str:
    """
    Persistent folder for a downloaded Ventoy release, so it survives
    closing and reopening the "Create a Ventoy drive" wizard (it used to be
    a throwaway tempdir, silently forgotten — and re-downloaded — every
    time the wizard was reopened).
    """
    os.makedirs(_VENTOY_CACHE_DIR, exist_ok=True)
    return _VENTOY_CACHE_DIR


def _archive_name(version: str) -> str:
    """Name of the official Ventoy release archive for this OS."""
    if platform.system() == "Linux":
        return f"ventoy-{version}-linux.tar.gz"
    return f"ventoy-{version}-windows.zip"


def _cached_archive_for(extracted_dir: str) -> Optional[tuple[str, str]]:
    """Returns (version, archive_path) for an extracted "ventoy-<version>"
    folder in the cache dir, or None if its release archive isn't cached
    next to it (e.g. a cache left by an older build that deleted it)."""
    m = re.fullmatch(r"ventoy-([\d.]+)", os.path.basename(os.path.normpath(extracted_dir)))
    if not m:
        return None
    version = m.group(1)
    archive_path = os.path.join(_VENTOY_CACHE_DIR, _archive_name(version))
    return (version, archive_path) if os.path.isfile(archive_path) else None


def find_cached_ventoy() -> Optional[str]:
    """Returns the install script from a previously downloaded release
    sitting in the persistent cache dir (most recently extracted first), or
    None if nothing has been downloaded yet. Only releases whose archive is
    still cached count: the script itself is never executed from there,
    see prepare_verified_ventoy()."""
    if not os.path.isdir(_VENTOY_CACHE_DIR):
        return None
    subdirs = [
        os.path.join(_VENTOY_CACHE_DIR, name)
        for name in os.listdir(_VENTOY_CACHE_DIR)
        if os.path.isdir(os.path.join(_VENTOY_CACHE_DIR, name))
    ]
    for directory in sorted(subdirs, key=os.path.getmtime, reverse=True):
        if _cached_archive_for(directory) is None:
            continue
        script = find_ventoy_in_dir(directory)
        if script:
            return script
    return None


def prepare_verified_ventoy(script: str) -> Optional[tuple[str, Optional[str]]]:
    """
    Returns the install script to actually run as root for `script`.

    A script outside the cache dir (a system install under /usr, /opt...)
    is returned unchanged. A cached one is not trusted as-is: the cache
    lives in the user's home, writable by any process running as that
    user, and the script is about to be executed via pkexec. Its release
    archive is re-checked against the official SHA256 published by the
    Ventoy project, then extracted into a fresh private temp dir, and the
    script from that fresh copy is returned.

    Returns (script_to_run, temp_dir_to_remove_afterwards_or_None), or None
    if the archive is missing, the checksum can't be fetched (offline) or
    doesn't match, or extraction fails — fail-closed, like
    download_ventoy().
    """
    cache_root = os.path.realpath(_VENTOY_CACHE_DIR)
    script_real = os.path.realpath(script)
    if not script_real.startswith(cache_root + os.sep):
        return script, None

    rel_parts = os.path.relpath(script_real, cache_root).split(os.sep)
    cached = _cached_archive_for(os.path.join(cache_root, rel_parts[0]))
    if cached is None:
        return None
    version, archive_path = cached

    expected = _fetch_ventoy_checksum(version, os.path.basename(archive_path))
    if expected is None or _sha256_file(archive_path).lower() != expected:
        logger.warning("Cached Ventoy archive failed verification: %s", archive_path)
        return None

    tmp_dir = tempfile.mkdtemp(prefix="ventoy_")
    try:
        if archive_path.endswith(".tar.gz"):
            _safe_extract_tar(archive_path, tmp_dir)
        else:
            _safe_extract_zip(archive_path, tmp_dir)
    except Exception as e:
        logger.warning("Cached Ventoy archive extraction failed: %s", e)
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None
    fresh = find_ventoy_in_dir(tmp_dir)
    if not fresh:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        return None
    return fresh, tmp_dir


# ──────────────────────────────────────────────────────────────────────────────
#  Downloading Ventoy from GitHub
# ──────────────────────────────────────────────────────────────────────────────

def get_ventoy_latest_version() -> Optional[str]:
    """Fetches the latest Ventoy version from GitHub."""
    try:
        resp = requests.get(
            "https://api.github.com/repos/ventoy/Ventoy/releases/latest",
            timeout=12,
            headers={"Accept": "application/vnd.github+json"}
        )
        resp.raise_for_status()
        return resp.json().get("tag_name", "").lstrip("v")
    except Exception:
        return None


def _fetch_ventoy_checksum(version: str, archive_name: str) -> Optional[str]:
    """
    Fetches the official SHA256 checksum published by the Ventoy project for
    this release (the GitHub release's ``sha256.txt`` asset) and returns the
    one matching ``archive_name``. Returns None if the file is unreachable
    or has no entry for this archive.
    """
    url = f"https://github.com/ventoy/Ventoy/releases/download/v{version}/sha256.txt"
    try:
        resp = requests.get(url, timeout=12)
        resp.raise_for_status()
    except Exception:
        return None
    m = re.search(
        r"^([0-9a-fA-F]{64})\s+\*?" + re.escape(archive_name) + r"\s*$",
        resp.text, re.MULTILINE,
    )
    return m.group(1).lower() if m else None


def _sha256_file(path: str) -> str:
    """Computes the SHA256 checksum of a local file, block by block."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _safe_member_target(dest_dir: str, member_name: str) -> Optional[str]:
    """
    Resolves an archive member's destination path and checks that it stays
    strictly contained within dest_dir. Protects against ``../../`` or
    absolute paths (zip slip / tar slip). Returns the resolved path if
    safe, None otherwise.
    """
    dest_root = os.path.realpath(dest_dir)
    target = os.path.realpath(os.path.join(dest_root, member_name))
    if target == dest_root or target.startswith(dest_root + os.sep):
        return target
    return None


def _safe_extract_tar(archive_path: str, dest_dir: str) -> None:
    """Extracts a .tar.gz archive, rejecting any member whose path would
    escape dest_dir, as well as any link (symbolic or hard)."""
    with tarfile.open(archive_path, "r:gz") as tar:
        members = tar.getmembers()
        for member in members:
            if member.issym() or member.islnk():
                raise ValueError(f"Ventoy archive rejected: suspicious link '{member.name}'")
            if _safe_member_target(dest_dir, member.name) is None:
                raise ValueError(f"Ventoy archive rejected: suspicious path '{member.name}'")
        try:
            # filter="data" (Python >= 3.12): also rejects dangerous
            # metadata (device files, setuid permissions, etc.)
            tar.extractall(dest_dir, members=members, filter="data")
        except TypeError:
            # Python < 3.12: the filter parameter doesn't exist yet;
            # the manual validation above remains the effective protection.
            tar.extractall(dest_dir, members=members)


def _safe_extract_zip(archive_path: str, dest_dir: str) -> None:
    """Extracts a .zip archive, rejecting any member whose path would
    escape dest_dir."""
    with zipfile.ZipFile(archive_path) as z:
        for name in z.namelist():
            if _safe_member_target(dest_dir, name) is None:
                raise ValueError(f"Ventoy archive rejected: suspicious path '{name}'")
        z.extractall(dest_dir)


def download_ventoy(
    version: str,
    dest_dir: str,
    on_progress: Optional[Callable] = None,
) -> Optional[str]:
    """
    Downloads and extracts Ventoy into dest_dir.

    The archive is checked against the official SHA256 checksum published
    by the Ventoy project before any extraction, and its members' paths
    are validated to prevent any write outside dest_dir. If the checksum
    can't be fetched or doesn't match, the download is rejected
    (fail-closed: this archive is later executed with root privileges via
    install_ventoy()).

    Returns the path of the extracted folder, or None on error.
    """
    archive_name = _archive_name(version)

    url = (
        f"https://github.com/ventoy/Ventoy/releases/download/"
        f"v{version}/{archive_name}"
    )

    archive_path = os.path.join(dest_dir, archive_name)

    try:
        # timeout=(connect, read): 30s for the connection, 300s max for reading
        resp = requests.get(url, stream=True, timeout=(30, 300))
        resp.raise_for_status()
        total = int(resp.headers.get("content-length", 0))
        done = 0

        with open(archive_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=65536):
                if chunk:
                    f.write(chunk)
                    done += len(chunk)
                    if on_progress and total:
                        on_progress(done, total)

        # Integrity check — mandatory before any extraction/execution
        expected = _fetch_ventoy_checksum(version, archive_name)
        if expected is None:
            os.remove(archive_path)
            return None
        if _sha256_file(archive_path).lower() != expected:
            os.remove(archive_path)
            return None

        # Extraction (member paths validated, protects against tar/zip slip)
        if archive_name.endswith(".tar.gz"):
            _safe_extract_tar(archive_path, dest_dir)
        elif archive_name.endswith(".zip"):
            _safe_extract_zip(archive_path, dest_dir)

        # The archive stays in the cache on purpose: the extracted copy is
        # never executed directly, prepare_verified_ventoy() re-checks this
        # archive against the official checksum right before each install.

        # Looks for the extracted folder
        extracted = os.path.join(dest_dir, f"ventoy-{version}")
        if os.path.isdir(extracted):
            return extracted
        # Fallback: takes the first folder created
        for entry in os.scandir(dest_dir):
            if entry.is_dir() and entry.name.startswith("ventoy"):
                return entry.path
        return dest_dir

    except Exception:
        return None


# ──────────────────────────────────────────────────────────────────────────────
#  Installing Ventoy
# ──────────────────────────────────────────────────────────────────────────────

class InstallOptions:
    """Choices of the "Créer une clé" wizard (Ventoy2Disk options -L, -g,
    -s/-S, -r). The defaults are Ventoy's own."""

    def __init__(self, label: str = "Ventoy", gpt: bool = False,
                 secure_boot: bool = True, reserve_mb: int = 0):
        self.label = clean_label(label)
        self.gpt = bool(gpt)
        self.secure_boot = bool(secure_boot)
        self.reserve_mb = max(0, int(reserve_mb or 0))


_LABEL_MAX = 15   # exFAT volume label limit


def clean_label(text: str) -> str:
    """Drive name usable as an exFAT label: no control characters nor
    \" * / : < > ? \\ |, at most 15 characters, "Ventoy" when empty."""
    out = "".join(c for c in (text or "") if c.isprintable() and c not in '"*/:<>?\\|')
    return out.strip()[:_LABEL_MAX].strip() or "Ventoy"


def install_option_args(options: Optional[InstallOptions], system: Optional[str] = None,
                        update: bool = False) -> list[str]:
    """Command-line options for Ventoy2Disk.sh (Linux) or Ventoy2Disk.exe
    VTOYCLI (Windows). An update keeps the drive's layout and name: only
    Secure Boot applies then."""
    if options is None:
        return []
    system = system or platform.system()
    args: list[str] = []
    if system == "Windows":
        if not update:
            if options.gpt:
                args.append("/GPT")
            if options.reserve_mb:
                args.append(f"/R:{options.reserve_mb}")
        if not options.secure_boot:
            args.append("/NOSB")
        return args
    if not update:
        if options.gpt:
            args.append("-g")
        if options.reserve_mb:
            args += ["-r", str(options.reserve_mb)]
    args.append("-s" if options.secure_boot else "-S")
    if not update:
        args += ["-L", options.label]
    return args


INSTALL_PHASES = ("unmount", "partition", "write", "verify", "done")


def install_phase(line: str) -> Optional[str]:
    """Which wizard step a line of Ventoy2Disk.sh output starts, if any."""
    low = line.lower()
    if "successfully finished" in low:
        return "done"
    if "create partitions" in low or "format partition" in low:
        return "partition"
    if "writing data to disk" in low:
        return "write"
    if "sync data" in low or "esp partition processing" in low:
        return "verify"
    return None


def _mounted_partitions_linux(device: str) -> list[str]:
    """Lists every currently mounted block device belonging to `device`
    (its partitions, or the whole disk itself for a "superfloppy"-style USB
    stick formatted with no partition table)."""
    try:
        result = subprocess.run(
            ["lsblk", "-J", "-b", "-o", "NAME,MOUNTPOINT"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode != 0:
            return []
        data = json.loads(result.stdout)
    except Exception:
        return []

    dev_name = os.path.basename(device)
    mounted = []

    def collect(node):
        if node.get("mountpoint"):
            mounted.append(f"/dev/{node['name']}")
        for child in node.get("children", []) or []:
            collect(child)

    for node in data.get("blockdevices", []):
        if node.get("name") == dev_name:
            collect(node)
    return mounted


def _unmount_device_linux(device: str) -> list[str]:
    """
    Unmounts every currently mounted partition of `device` before handing
    it to Ventoy2Disk.sh, which otherwise refuses to run ("is already
    mounted, please umount it first!"). Desktops that auto-mount removable
    media (GNOME/udisks2, KDE's Plasma equivalent...) can also silently
    remount it again right after a plain `umount` — a couple of retries
    gives that a chance to settle before we give up.

    Returns whatever is still mounted after all attempts (empty list if
    everything was successfully unmounted).
    """
    use_udisksctl = shutil.which("udisksctl") is not None
    for _attempt in range(3):
        still_mounted = _mounted_partitions_linux(device)
        if not still_mounted:
            return []
        for part in still_mounted:
            try:
                if use_udisksctl:
                    subprocess.run(["udisksctl", "unmount", "-b", part],
                                    capture_output=True, timeout=10)
                else:
                    subprocess.run(["umount", part], capture_output=True, timeout=10)
            except Exception:
                pass
        time.sleep(0.4)
    return _mounted_partitions_linux(device)


_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _strip_ansi(text: str) -> str:
    """Ventoy2Disk.sh colors its messages with ANSI escape codes, which a
    plain Tk label shows as raw "[33m...[0m" garbage."""
    return _ANSI_ESCAPE.sub("", text)


def install_ventoy(
    device: str,
    ventoy_script: str,
    overwrite: bool = False,
    force: bool = False,
    on_output: Optional[Callable[[str], None]] = None,
    options: Optional[InstallOptions] = None,
    on_line: Optional[Callable[[str], None]] = None,
) -> tuple[bool, str]:
    """
    Installs Ventoy onto the device.
    Uses pkexec if available (GUI sudo), otherwise returns a sudo command.

    `force=True` uses Ventoy2Disk.sh's "-I" mode, which (re)installs
    regardless of whether the device already has Ventoy on it — needed
    since a plain "-i" install refuses outright ("already contains a
    Ventoy ...") the moment the disk isn't blank, and there's otherwise no
    way to redo an install from this app.

    `options` adds the wizard's choices (name, GPT, Secure Boot, reserved
    space). `on_line` receives the script's output line by line while it
    runs (Linux), instead of all at once at the end.

    Returns (success: bool, message: str).
    """
    system = platform.system()
    flag = "-I" if force else ("-u" if overwrite else "-i")
    extra = install_option_args(options, system, update=(flag == "-u"))

    if system == "Linux":
        # Makes the script executable
        try:
            os.chmod(ventoy_script, 0o755)
        except Exception:
            pass

        # Ventoy2Disk.sh refuses to run at all on a mounted device/partition
        # ("is already mounted, please umount it first!") — the target USB
        # drive is normally still mounted at this point (the app just
        # scanned it), so unmount it first instead of making the user do it
        # manually from a terminal.
        still_mounted = _unmount_device_linux(device)
        if still_mounted:
            return False, t(
                "Impossible de démonter {devices} (occupé).\n"
                "Fermez tout gestionnaire de fichiers ou toute fenêtre qui a "
                "la clé USB ouverte, puis réessayez.",
                devices=", ".join(still_mounted),
            )

        # Picks the elevation tool
        if on_line:
            on_line("umount %s … ok" % device)
        if shutil.which("pkexec"):
            cmd = ["pkexec", ventoy_script, flag, *extra, device]
        elif shutil.which("sudo"):
            cmd = ["sudo", ventoy_script, flag, *extra, device]
        else:
            return False, t(
                "Impossible d'obtenir les droits root.\n"
                "Exécutez manuellement :\n"
                "  sudo {script} {flag} {device}",
                script=ventoy_script, flag=flag, device=device,
            )

        try:
            # Ventoy2Disk.sh itself has no non-interactive flag: it always
            # asks "Continue? (y/n)" on stdin before wiping the disk (twice,
            # for a plain -i install). Without an answer piped in, the read
            # either blocks until this call times out, or — if stdin is
            # already closed (e.g. launched from a desktop file) — hits EOF
            # immediately, silently reads it as "no" and exits 0, which we'd
            # then wrongly report as a successful install that touched
            # nothing on disk. The confirmation is already shown to the user
            # beforehand in _confirm_install(), so answering "y" here is safe.
            if on_line:
                return _run_streaming(cmd, on_line, on_output)
            result = subprocess.run(
                cmd, input="y\ny\n", capture_output=True, text=True, timeout=180
            )
            output = _strip_ansi(result.stdout + result.stderr)
            if on_output:
                on_output(output)
            return result.returncode == 0, output
        except subprocess.TimeoutExpired:
            return False, t("Délai d'attente dépassé.")
        except Exception as e:
            return False, str(e)

    elif system == "Windows":
        # Ventoy2Disk.exe's CLI mode (https://www.ventoy.net/en/doc_windows_cli.html
        # says "/PhyDisk:", but ventoy_cli.c actually parses "/PhyDrive:"):
        # it reports through cli_log.txt / cli_done.txt ("0" = success)
        # next to the exe rather than stdout/exit code. It also needs admin
        # rights: Start-Process -Verb RunAs raises the UAC prompt, the
        # Windows counterpart of pkexec.
        m = re.search(r"PhysicalDrive(\d+)$", device)
        if not m:
            return False, f"{t('Disque invalide : ')}{device}"
        exe_dir = os.path.dirname(os.path.abspath(ventoy_script))
        done_file = os.path.join(exe_dir, "cli_done.txt")
        log_file = os.path.join(exe_dir, "cli_log.txt")
        for stale in (done_file, log_file):
            try:
                os.remove(stale)
            except OSError:
                pass

        def ps_quote(s: str) -> str:
            return "'" + s.replace("'", "''") + "'"

        cmd_flag = "/U" if overwrite and not force else "/I"
        script = (
            f"$p = Start-Process -FilePath {ps_quote(ventoy_script)} "
            f"-ArgumentList 'VTOYCLI','{cmd_flag}','/PhyDrive:{m.group(1)}'"
            + "".join(f",'{a}'" for a in extra) + " "
            f"-WorkingDirectory {ps_quote(exe_dir)} -Verb RunAs -Wait -PassThru; "
            f"exit $p.ExitCode"
        )
        import base64
        try:
            result = subprocess.run(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-EncodedCommand",
                 base64.b64encode(script.encode("utf-16-le")).decode()],
                capture_output=True, text=True, timeout=300,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired:
            return False, t("Délai d'attente dépassé.")
        except Exception as e:
            return False, str(e)

        output = ""
        try:
            with open(log_file, encoding="utf-8", errors="replace") as f:
                output = f.read()
        except OSError:
            output = result.stdout + result.stderr
        try:
            with open(done_file, encoding="utf-8", errors="replace") as f:
                success = f.read().strip() == "0"
        except OSError:
            # No cli_done.txt: never ran (UAC prompt declined, etc.)
            success = False
        if not success and "ErrCode:5" in output:
            # Access denied on raw disk writes despite admin rights: almost
            # always Defender's Controlled Folder Access (ransomware protection)
            output += t(
                "\n\n⚠  Écriture sur le disque refusée par Windows (ErrCode 5).\n"
                "Cause la plus fréquente : « Dispositif d'accès contrôlé aux dossiers » "
                "de Windows Defender.\nSécurité Windows → Protection contre les virus → "
                "Gérer la protection contre les ransomwares → Autoriser une application, "
                "puis ajoutez :\n"
            ) + f"  {ventoy_script}\n"
        return success, output

    return False, t("Système non supporté.")


def _run_streaming(cmd: list, on_line: Callable[[str], None],
                   on_output: Optional[Callable[[str], None]] = None,
                   timeout: float = 600) -> tuple[bool, str]:
    """Runs Ventoy2Disk.sh answering its two "Continue? (y/n)" questions
    (the wizard asked the user already), passing each output line to
    `on_line` as it comes."""
    deadline = time.monotonic() + timeout
    lines: list[str] = []
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, bufsize=1)
    except Exception as e:
        return False, str(e)
    try:
        proc.stdin.write("y\ny\n")
        proc.stdin.close()
    except OSError:
        pass
    for raw in proc.stdout:
        line = _strip_ansi(raw.rstrip("\n"))
        lines.append(line)
        on_line(line)
        if time.monotonic() > deadline:
            proc.kill()
            break
    try:
        code = proc.wait(timeout=max(1.0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        proc.kill()
        return False, t("Délai d'attente dépassé.")
    output = "\n".join(lines)
    if on_output:
        on_output(output)
    return code == 0, output


def mount_first_partition_linux(device: str) -> Optional[str]:
    """After an install the new Ventoy partition is not always mounted by
    the desktop: mounts the first partition of `device` through udisks (no
    root needed). Returns its mount point, or None."""
    if platform.system() != "Linux" or not shutil.which("udisksctl"):
        return None
    try:
        out = subprocess.run(["lsblk", "-J", "-o", "NAME,TYPE,MOUNTPOINT", device],
                             capture_output=True, text=True, timeout=5)
        parts = [c for d in json.loads(out.stdout).get("blockdevices", [])
                 for c in (d.get("children") or []) if c.get("type") == "part"]
    except Exception:
        return None
    if not parts:
        return None
    first = parts[0]
    if first.get("mountpoint"):
        return first["mountpoint"]
    try:
        res = subprocess.run(["udisksctl", "mount", "-b", "/dev/" + first["name"]],
                             capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    m = re.search(r" at (.+?)\.?\s*$", res.stdout.strip())
    return m.group(1) if res.returncode == 0 and m else None
